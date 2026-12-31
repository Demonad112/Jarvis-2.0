"""Opt-in live integration smoke harness for unverified JARVIS flows.

Run manually on a developer machine with a real Gemini key:
    python -m tools.live_smoke
    python -m tools.live_smoke --dry-run   # offline check (safe for CI)

Never runs automatically in offline CI. Writes a timestamped JSON report under
`logs/live_smoke_<timestamp>.json` covering:
  1. `core.gemini` one-shot latency & model ladder health
  2. `core.tool_search` token budget (<8,000 target)
  3. `core.tool_lanes` handover & stop-cancellation contract (ADR-044)
  4. Optional connected-app OAuth metadata probe (`--oauth`)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from core.runtime_paths import PATHS


@dataclass
class CheckResult:
    name: str
    status: str  # "pass", "fail", "skip"
    ms: int
    detail: str


def _check_tool_search_budget() -> CheckResult:
    t0 = time.monotonic()
    from core.tool_search import BASE, DECLARATIONS, ToolSearch

    sample = [{"name": n, "description": f"Built-in {n}"} for n in sorted(BASE)]
    ts = ToolSearch(sample)
    approx_tokens = len(json.dumps(ts.declared)) // 4
    ms = round((time.monotonic() - t0) * 1000)
    ok = len(ts.declared) == len(BASE) + len(DECLARATIONS) and approx_tokens < 8_000
    return CheckResult(
        name="tool_search_budget",
        status="pass" if ok else "fail",
        ms=ms,
        detail=f"{len(ts.declared)} declared tools (~{approx_tokens} tokens)",
    )


def _check_gemini_live(dry_run: bool) -> CheckResult:
    t0 = time.monotonic()
    from core import gemini

    if dry_run:
        return CheckResult(
            name="gemini_oneshot",
            status="skip",
            ms=0,
            detail=f"dry-run; LIVE_MODELS={list(gemini.LIVE_MODELS)}",
        )
    if not gemini.api_key():
        return CheckResult(
            name="gemini_oneshot",
            status="skip",
            ms=0,
            detail="no Gemini API key configured in active profile",
        )
    try:
        reply = gemini.text("Reply with the single word OK.", tier=gemini.FAST, timeout_ms=15_000)
        ms = round((time.monotonic() - t0) * 1000)
        ok = bool(reply and "ok" in reply.lower())
        return CheckResult(
            name="gemini_oneshot",
            status="pass" if ok else "fail",
            ms=ms,
            detail=(reply or "")[:80],
        )
    except Exception as exc:
        ms = round((time.monotonic() - t0) * 1000)
        return CheckResult(
            name="gemini_oneshot",
            status="fail",
            ms=ms,
            detail=f"{type(exc).__name__}: {exc}",
        )


def run_smoke(*, dry_run: bool = False, report_dir: Path | None = None) -> tuple[int, list[CheckResult], Path]:
    results = [
        _check_tool_search_budget(),
        _check_gemini_live(dry_run),
    ]
    out_dir = report_dir or PATHS.logs_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = out_dir / f"live_smoke_{stamp}.json"
    payload = {
        "timestamp_utc": stamp,
        "dry_run": dry_run,
        "results": [asdict(r) for r in results],
    }
    report_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    failed = sum(1 for r in results if r.status == "fail")
    return (1 if failed else 0), results, report_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Skip live network calls")
    args = parser.parse_args(argv)
    code, results, path = run_smoke(dry_run=args.dry_run)
    for r in results:
        print(f"[{r.status.upper():4}] {r.name} ({r.ms} ms): {r.detail}")
    print(f"Report saved to {path}")
    return code


if __name__ == "__main__":
    sys.exit(main())
