"""Local ONNX semantic memory sidecar (`PATHS.cache_dir / "memory_vec"`).

ADR-013 COMPLIANCE
    `memory/long_term.json` remains the sole authoritative source of truth.
    This module maintains a purely rebuildable vector cache (`vectors.npy` +
    `index_meta.json` mapping entry_id -> SHA-256 content hash + row index).
    Deleting or corrupting the cache triggers an automatic rebuild on next use.

LAZY IMPORTS & GRACEFUL FALLBACK
    `onnxruntime` and `numpy` are imported lazily inside methods so startup
    stays fast and tests without ONNX weights installed fall back silently to
    BM25/lexical recall with zero errors.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Callable

from core.runtime_paths import PATHS

_MODEL_FILENAMES = (
    "model_quantized.onnx",
    "model_int8.onnx",
    "model.onnx",
)
_DEFAULT_MAX_LEN = 128
_MIN_COSINE = 0.25


def content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _simple_wordpiece_tokenize(
    texts: list[str], vocab: dict[str, int], max_len: int = _DEFAULT_MAX_LEN
) -> tuple[list[list[int]], list[list[int]]]:
    """Minimal WordPiece/subword tokenizer backed by a vocab.txt file."""
    cls_id = vocab.get("[CLS]", vocab.get("<s>", 101))
    sep_id = vocab.get("[SEP]", vocab.get("</s>", 102))
    unk_id = vocab.get("[UNK]", vocab.get("<unk>", 100))
    pad_id = vocab.get("[PAD]", vocab.get("<pad>", 0))

    all_ids: list[list[int]] = []
    all_masks: list[list[int]] = []

    for text in texts:
        tokens = re.findall(r"[^\W_]+|[^\s\w]", (text or "").lower())
        ids = [cls_id]
        for tok in tokens:
            if tok in vocab:
                ids.append(vocab[tok])
            else:
                # Greedy WordPiece split
                start = 0
                sub_ids: list[int] = []
                while start < len(tok):
                    end = len(tok)
                    matched = None
                    while end > start:
                        piece = tok[start:end]
                        if start > 0:
                            piece = "##" + piece
                        if piece in vocab:
                            matched = vocab[piece]
                            break
                        end -= 1
                    if matched is None:
                        sub_ids = [unk_id]
                        break
                    sub_ids.append(matched)
                    start = end
                ids.extend(sub_ids)
            if len(ids) >= max_len - 1:
                break
        ids = ids[: max_len - 1] + [sep_id]
        mask = [1] * len(ids)
        all_ids.append(ids)
        all_masks.append(mask)

    width = max((len(x) for x in all_ids), default=1)
    for ids, mask in zip(all_ids, all_masks):
        pad = width - len(ids)
        if pad > 0:
            ids.extend([pad_id] * pad)
            mask.extend([0] * pad)
    return all_ids, all_masks


class _OnnxEmbedder:
    """Lazy CPU ONNX sentence embedder (mean pooling + L2 normalization)."""

    def __init__(self, model_dir: Path) -> None:
        self._model_dir = Path(model_dir)
        self._session: Any = None
        self._tokenizer: Any = None
        self._vocab: dict[str, int] | None = None
        self._checked = False
        self._available = False
        self._lock = threading.Lock()

    def _find_model_file(self) -> Path | None:
        if not self._model_dir.is_dir():
            return None
        for name in _MODEL_FILENAMES:
            cand = self._model_dir / name
            if cand.is_file():
                return cand
        return None

    def is_available(self) -> bool:
        if self._checked:
            return self._available
        with self._lock:
            if self._checked:
                return self._available
            self._checked = True
            model_file = self._find_model_file()
            if model_file is None:
                self._available = False
                return False
            try:
                import onnxruntime as ort  # noqa: F401
                import numpy as np  # noqa: F401
            except ImportError:
                self._available = False
                return False
            tok_json = self._model_dir / "tokenizer.json"
            vocab_txt = self._model_dir / "vocab.txt"
            if not tok_json.is_file() and not vocab_txt.is_file():
                self._available = False
                return False
            self._available = True
            return True

    def _ensure_loaded(self) -> bool:
        if not self.is_available():
            return False
        if self._session is not None:
            return True
        with self._lock:
            if self._session is not None:
                return True
            model_file = self._find_model_file()
            if model_file is None:
                self._available = False
                return False
            try:
                import onnxruntime as ort

                opts = ort.SessionOptions()
                opts.inter_op_num_threads = 1
                opts.intra_op_num_threads = 2
                self._session = ort.InferenceSession(
                    str(model_file),
                    sess_options=opts,
                    providers=["CPUExecutionProvider"],
                )
                tok_json = self._model_dir / "tokenizer.json"
                if tok_json.is_file():
                    try:
                        from tokenizers import Tokenizer

                        tok = Tokenizer.from_file(str(tok_json))
                        tok.enable_truncation(max_length=_DEFAULT_MAX_LEN)
                        tok.enable_padding(length=None)
                        self._tokenizer = tok
                    except ImportError:
                        self._tokenizer = None
                if self._tokenizer is None:
                    vocab_txt = self._model_dir / "vocab.txt"
                    if vocab_txt.is_file():
                        self._vocab = {
                            line.strip(): idx
                            for idx, line in enumerate(
                                vocab_txt.read_text(encoding="utf-8").splitlines()
                            )
                            if line.strip()
                        }
                    else:
                        self._available = False
                        return False
                return True
            except Exception:
                self._available = False
                self._session = None
                return False

    def embed(self, texts: list[str]):
        import numpy as np

        if not texts or not self._ensure_loaded():
            return None
        if self._tokenizer is not None:
            encoded = self._tokenizer.encode_batch(texts)
            input_ids = np.array([e.ids for e in encoded], dtype=np.int64)
            attention_mask = np.array(
                [e.attention_mask for e in encoded], dtype=np.int64
            )
        else:
            assert self._vocab is not None
            ids, masks = _simple_wordpiece_tokenize(texts, self._vocab)
            input_ids = np.array(ids, dtype=np.int64)
            attention_mask = np.array(masks, dtype=np.int64)

        input_names = {inp.name for inp in self._session.get_inputs()}
        feeds: dict[str, Any] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in input_names:
            feeds["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

        outputs = self._session.run(None, feeds)
        token_embeddings = outputs[0]  # (batch, seq_len, hidden)
        mask_expanded = attention_mask[:, :, None].astype(np.float32)
        summed = (token_embeddings * mask_expanded).sum(axis=1)
        counts = np.clip(mask_expanded.sum(axis=1), a_min=1e-9, a_max=None)
        pooled = summed / counts
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        norms = np.clip(norms, a_min=1e-9, a_max=None)
        return (pooled / norms).astype(np.float32)


class SemanticMemoryIndex:
    """Rebuildable vector sidecar for `memory/long_term.json`."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        model_dir: Path | None = None,
        embed_fn: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self._cache_dir = Path(cache_dir) if cache_dir is not None else None
        self._model_dir = Path(model_dir) if model_dir is not None else None
        self._embed_fn = embed_fn
        self._onnx: _OnnxEmbedder | None = None
        self._lock = threading.RLock()
        self._meta: dict[str, dict[str, Any]] | None = None
        self._vectors: Any = None
        self._bg_lock = threading.Lock()
        self._bg_pending: dict[str, str] | None = None
        self._bg_running = False

    @property
    def cache_dir(self) -> Path:
        if self._cache_dir is not None:
            return self._cache_dir
        return PATHS.cache_dir / "memory_vec"

    @property
    def model_dir(self) -> Path:
        if self._model_dir is not None:
            return self._model_dir
        return self.cache_dir / "model"

    @property
    def vectors_path(self) -> Path:
        return self.cache_dir / "vectors.npy"

    @property
    def meta_path(self) -> Path:
        return self.cache_dir / "index_meta.json"

    def is_available(self) -> bool:
        if self._embed_fn is not None:
            try:
                import numpy as np  # noqa: F401

                return True
            except ImportError:
                return False
        if self._onnx is None:
            self._onnx = _OnnxEmbedder(self.model_dir)
        return self._onnx.is_available()

    def _embed(self, texts: list[str]):
        import numpy as np

        if self._embed_fn is not None:
            arr = np.asarray(self._embed_fn(texts), dtype=np.float32)
            if arr.ndim == 1:
                arr = arr[None, :]
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            norms = np.clip(norms, a_min=1e-9, a_max=None)
            return (arr / norms).astype(np.float32)
        if self._onnx is None:
            self._onnx = _OnnxEmbedder(self.model_dir)
        return self._onnx.embed(texts)

    def _load_cache(self) -> tuple[dict[str, dict[str, Any]], Any]:
        """Load cached meta + vectors; return empty state if missing or corrupted."""
        import numpy as np

        if self._meta is not None and self._vectors is not None:
            return self._meta, self._vectors
        try:
            if not self.meta_path.is_file() or not self.vectors_path.is_file():
                self._meta, self._vectors = {}, None
                return self._meta, self._vectors
            raw_meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
            if not isinstance(raw_meta, dict):
                raise ValueError("meta is not a dict")
            vecs = np.load(self.vectors_path, allow_pickle=False)
            if vecs.ndim != 2:
                raise ValueError("vectors array is not 2D")
            # Validate all row indices are within bounds
            for entry_id, info in raw_meta.items():
                if not isinstance(info, dict):
                    raise ValueError("bad meta entry")
                row = info.get("row")
                if not isinstance(row, int) or not (0 <= row < vecs.shape[0]):
                    raise ValueError("row index out of bounds")
            self._meta = raw_meta
            self._vectors = vecs.astype(np.float32, copy=False)
            return self._meta, self._vectors
        except Exception:
            # Corrupted or incomplete sidecar -> discard cleanly so sync rebuilds it
            self._meta, self._vectors = {}, None
            return self._meta, self._vectors

    def _save_cache(self, meta: dict[str, dict[str, Any]], vectors) -> None:
        import numpy as np

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        vec_tmp = self.cache_dir / "vectors.tmp.npy"
        meta_tmp = self.cache_dir / "index_meta.json.tmp"
        if vectors is None or len(meta) == 0:
            self.vectors_path.unlink(missing_ok=True)
            self.meta_path.unlink(missing_ok=True)
            self._meta, self._vectors = {}, None
            return
        with vec_tmp.open("wb") as fh:
            np.save(fh, vectors.astype(np.float32, copy=False))
        os.replace(vec_tmp, self.vectors_path)
        meta_tmp.write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        os.replace(meta_tmp, self.meta_path)
        self._meta = meta
        self._vectors = vectors

    def invalidate_memory_cache(self) -> None:
        """Drop in-memory cache (forces reload from disk on next call)."""
        with self._lock:
            self._meta = None
            self._vectors = None

    def sync(self, entries: dict[str, str]) -> int:
        """Incrementally sync vector sidecar against `entries` ({id: text}).

        Only new or content-hash-changed entries are embedded. Returns the
        number of newly embedded entries (0 if already up to date or unavailable).
        """
        if not self.is_available():
            return 0
        import numpy as np

        with self._lock:
            old_meta, old_vecs = self._load_cache()
            if not entries:
                if old_meta or self.vectors_path.exists() or self.meta_path.exists():
                    self._save_cache({}, None)
                return 0

            reused_ids: list[str] = []
            reused_rows: list[int] = []
            to_embed_ids: list[str] = []
            to_embed_texts: list[str] = []
            hashes: dict[str, str] = {}

            for eid, text in entries.items():
                h = content_hash(text)
                hashes[eid] = h
                prev = old_meta.get(eid)
                if (
                    old_vecs is not None
                    and isinstance(prev, dict)
                    and prev.get("hash") == h
                    and isinstance(prev.get("row"), int)
                    and 0 <= prev["row"] < old_vecs.shape[0]
                ):
                    reused_ids.append(eid)
                    reused_rows.append(prev["row"])
                else:
                    to_embed_ids.append(eid)
                    to_embed_texts.append(text)

            # Fast path: nothing added, changed, or deleted
            if not to_embed_ids and len(reused_ids) == len(old_meta):
                return 0

            new_vecs = None
            if to_embed_texts:
                new_vecs = self._embed(to_embed_texts)
                if new_vecs is None:
                    return 0

            blocks = []
            ordered_ids: list[str] = []
            if reused_rows and old_vecs is not None:
                blocks.append(old_vecs[reused_rows])
                ordered_ids.extend(reused_ids)
            if new_vecs is not None and len(to_embed_ids) == new_vecs.shape[0]:
                blocks.append(new_vecs)
                ordered_ids.extend(to_embed_ids)

            if not blocks:
                self._save_cache({}, None)
                return 0

            combined = np.vstack(blocks).astype(np.float32, copy=False)
            new_meta = {
                eid: {"hash": hashes[eid], "row": idx}
                for idx, eid in enumerate(ordered_ids)
            }
            self._save_cache(new_meta, combined)
            return len(to_embed_ids)

    def sync_async(self, entries: dict[str, str]) -> None:
        """Coalesced background indexing so save_memory stays non-blocking."""
        if not self.is_available():
            return
        with self._bg_lock:
            self._bg_pending = dict(entries)
            if self._bg_running:
                return
            self._bg_running = True

        def _worker() -> None:
            while True:
                with self._bg_lock:
                    batch = self._bg_pending
                    self._bg_pending = None
                    if batch is None:
                        self._bg_running = False
                        return
                try:
                    self.sync(batch)
                except Exception:
                    pass

        threading.Thread(
            target=_worker, name="memory-semantic-sync", daemon=True
        ).start()

    def search(
        self,
        query: str,
        entries: dict[str, str],
        *,
        top_k: int = 20,
        min_score: float = _MIN_COSINE,
    ) -> list[tuple[str, float]]:
        """Return [(entry_id, cosine_similarity), ...] sorted descending.

        Returns [] silently if ONNX weights or runtime are unavailable.
        """
        if not (query or "").strip() or not entries or not self.is_available():
            return []
        try:
            self.sync(entries)
            with self._lock:
                meta, vecs = self._load_cache()
                if not meta or vecs is None or vecs.shape[0] == 0:
                    return []
                q_vec = self._embed([query])
                if q_vec is None or q_vec.shape[0] == 0:
                    return []
                scores = (vecs @ q_vec[0]).tolist()
                id_by_row = {info["row"]: eid for eid, info in meta.items()}
            ranked = [
                (id_by_row[row], float(score))
                for row, score in enumerate(scores)
                if row in id_by_row and float(score) >= min_score
            ]
            ranked.sort(key=lambda pair: pair[1], reverse=True)
            return ranked[: max(1, int(top_k))]
        except Exception:
            return []


INDEX = SemanticMemoryIndex()


def is_available() -> bool:
    return INDEX.is_available()


def sync_async(entries: dict[str, str]) -> None:
    INDEX.sync_async(entries)


def search(
    query: str,
    entries: dict[str, str],
    *,
    top_k: int = 20,
    min_score: float = _MIN_COSINE,
) -> list[tuple[str, float]]:
    return INDEX.search(query, entries, top_k=top_k, min_score=min_score)
