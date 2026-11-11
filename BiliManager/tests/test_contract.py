from __future__ import annotations

import json
from pathlib import Path

import validate_config

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "shared" / "fixtures"


def test_shared_contract_cases() -> None:
    payload = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))
    schema = validate_config.load_schema()
    assert payload["cases"], "契约用例不能为空"

    for case in payload["cases"]:
        path = FIXTURES / case["path"]
        config = validate_config.load_json(path)
        issues = validate_config.schema_issues(config, schema)
        if not issues:
            issues = validate_config.semantic_issues(config)
        assert bool(not issues) is bool(case["valid"]), f"{case['path']} valid 判定不一致：{issues}"
        if case["valid"]:
            continue
        expected = case.get("rule")
        codes = {issue.code for issue in issues}
        assert expected in codes, f"{case['path']} 期望 {expected}，实际 {sorted(codes)}"
