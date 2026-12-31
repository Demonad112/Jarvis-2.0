"""Offline verification of the opt-in live smoke harness (tools/live_smoke.py)."""

import json

from tools.live_smoke import run_smoke


def test_live_smoke_dry_run_writes_report_without_network(tmp_path):
    code, results, report_path = run_smoke(dry_run=True, report_dir=tmp_path)
    assert code == 0
    assert report_path.is_file()
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["dry_run"] is True
    by_name = {r["name"]: r for r in data["results"]}
    assert by_name["tool_search_budget"]["status"] == "pass"
    assert by_name["gemini_oneshot"]["status"] == "skip"
