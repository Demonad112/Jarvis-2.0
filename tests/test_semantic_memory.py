"""Tests for hybrid BM25 + local ONNX semantic memory (Step 4)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

from memory import memory_manager, semantic_index

ROOT = Path(__file__).resolve().parent.parent


def _concept_embed(texts: list[str]) -> list[list[float]]:
    """Deterministic toy embedder mapping concepts into a 4D vector space."""
    vecs: list[list[float]] = []
    for raw in texts:
        t = raw.lower()
        v = [0.05, 0.05, 0.05, 0.05]
        if any(w in t for w in ("coffee", "espresso", "oat", "flat white", "caffeine", "morning drink")):
            v[0] += 1.0
        if any(w in t for w in ("dog", "beagle", "biscuit", "pet", "canine")):
            v[1] += 1.0
        if any(w in t for w in ("lisbon", "portugal", "city", "home", "live")):
            v[2] += 1.0
        if any(w in t for w in ("tax", "accountant", "okafor", "finance", "irs")):
            v[3] += 1.0
        vecs.append(v)
    return vecs


def test_lazy_import_does_not_load_onnxruntime() -> None:
    """Importing memory.semantic_index must not eagerly import onnxruntime."""
    code = (
        "import sys; import memory.semantic_index; "
        "assert 'onnxruntime' not in sys.modules, 'onnxruntime was eagerly imported'"
    )
    res = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr or res.stdout


def test_absent_weights_fall_back_silently(tmp_path, monkeypatch) -> None:
    idx = semantic_index.SemanticMemoryIndex(cache_dir=tmp_path / "memory_vec")
    assert idx.is_available() is False
    assert idx.search("coffee", {"preferences/drink": "oat flat white"}) == []

    # memory_manager.search_memory still returns BM25/lexical hits cleanly
    mem_path = tmp_path / "long_term.json"
    mem_path.write_text(
        json.dumps(
            {
                "preferences": {
                    "favorite_drink": {
                        "value": "oat flat white, no sugar",
                        "updated": "2026-01-01",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(memory_manager, "MEMORY_PATH", mem_path)
    monkeypatch.setattr(semantic_index, "INDEX", idx)

    out = memory_manager.search_memory("oat flat white", limit=5)
    assert "preferences/favorite drink: oat flat white, no sugar" in out


def test_incremental_sha256_sync_only_embeds_changed_entries(tmp_path) -> None:
    calls: list[list[str]] = []

    def tracking_embed(texts: list[str]):
        calls.append(list(texts))
        return _concept_embed(texts)

    idx = semantic_index.SemanticMemoryIndex(
        cache_dir=tmp_path / "memory_vec",
        embed_fn=tracking_embed,
    )

    entries = {
        "preferences/drink": "preferences drink: oat flat white",
        "relationships/dog": "relationships dog: beagle called Biscuit",
    }
    embedded_1 = idx.sync(entries)
    assert embedded_1 == 2
    assert len(calls) == 1

    # Second sync with identical entries must not re-embed anything
    embedded_2 = idx.sync(entries)
    assert embedded_2 == 0
    assert len(calls) == 1

    # Updating one entry only re-embeds that single entry
    entries["preferences/drink"] = "preferences drink: double espresso"
    embedded_3 = idx.sync(entries)
    assert embedded_3 == 1
    assert len(calls) == 2
    assert calls[-1] == ["preferences drink: double espresso"]


def test_corrupted_or_deleted_cache_rebuilds_cleanly(tmp_path) -> None:
    idx = semantic_index.SemanticMemoryIndex(
        cache_dir=tmp_path / "memory_vec",
        embed_fn=_concept_embed,
    )
    entries = {
        "preferences/drink": "preferences drink: oat flat white",
        "relationships/dog": "relationships dog: beagle called Biscuit",
    }
    hits_before = idx.search("caffeine morning drink", entries, top_k=2)
    assert hits_before and hits_before[0][0] == "preferences/drink"

    # Corrupt both sidecar files and drop in-memory cache
    idx.vectors_path.write_bytes(b"not-a-valid-npy-file")
    idx.meta_path.write_text("{corrupt json", encoding="utf-8")
    idx.invalidate_memory_cache()

    hits_after_corrupt = idx.search("caffeine morning drink", entries, top_k=2)
    assert hits_after_corrupt and hits_after_corrupt[0][0] == "preferences/drink"

    # Delete sidecar files entirely
    idx.vectors_path.unlink(missing_ok=True)
    idx.meta_path.unlink(missing_ok=True)
    idx.invalidate_memory_cache()

    hits_after_delete = idx.search("canine pet", entries, top_k=2)
    assert hits_after_delete and hits_after_delete[0][0] == "relationships/dog"


def test_hybrid_rrf_recall_and_toggle(tmp_path, monkeypatch) -> None:
    mem_path = tmp_path / "long_term.json"
    mem_path.write_text(
        json.dumps(
            {
                "preferences": {
                    "favorite_drink": {
                        "value": "oat flat white, no sugar",
                        "updated": "2025-05-01",
                    }
                },
                "relationships": {
                    "dog": {
                        "value": "beagle called Biscuit",
                        "updated": "2025-05-01",
                    }
                },
                "identity": {
                    "city": {
                        "value": "Lisbon",
                        "updated": "2025-05-01",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    idx = semantic_index.SemanticMemoryIndex(
        cache_dir=tmp_path / "memory_vec",
        embed_fn=_concept_embed,
    )
    monkeypatch.setattr(memory_manager, "MEMORY_PATH", mem_path)
    monkeypatch.setattr(semantic_index, "INDEX", idx)

    # Conceptual query with zero lexical overlap: "caffeine" -> favorite_drink
    monkeypatch.setattr(memory_manager, "_semantic_enabled", lambda: True)
    hybrid_out = memory_manager.search_memory("caffeine", limit=3)
    assert "preferences/favorite drink: oat flat white, no sugar" in hybrid_out

    # Disabling semantic recall falls back strictly to BM25/lexical
    monkeypatch.setattr(memory_manager, "_semantic_enabled", lambda: False)
    lexical_out = memory_manager.search_memory("caffeine", limit=3)
    assert "Nothing stored about 'caffeine'." in lexical_out


def test_memory_modules_remain_qt_free() -> None:
    for rel in ("memory/semantic_index.py", "memory/memory_manager.py", "core/telemetry.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(("PyQt", "PySide")), rel
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(("PyQt", "PySide")), rel
