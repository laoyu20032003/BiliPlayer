#!/usr/bin/env python3
"""BiliPlayer 播放库配置校验器（参考实现）。

结构校验用 JSON Schema 2020-12；语义校验负责节点 ID 全局唯一、树深、
节点总量、包内资源存在性。BiliManager 保存前校验与 BiliPlayer 的
开发期校验都以本脚本的规则和错误码为准。

用法：
    py -3.12 shared/tools/validate_config.py shared/fixtures/valid/full-tree.json
    py -3.12 shared/tools/validate_config.py --cases
    py -3.12 shared/tools/validate_config.py config.json --bundle-root build/bundle

依赖：jsonschema >= 4.20
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:  # pragma: no cover
    sys.stderr.write(
        "缺少依赖 jsonschema。请执行：py -3.12 -m pip install 'jsonschema>=4.20'\n"
    )
    raise SystemExit(2)

# Windows 控制台默认 GBK，显式切到 UTF-8 以免中文乱码。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover
        pass

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "shared" / "schema" / "bilicfg-1.0.schema.json"
FIXTURES_DIR = REPO_ROOT / "shared" / "fixtures"
CASES_PATH = FIXTURES_DIR / "cases.json"

# 两端必须一致，见 shared/docs/config-protocol.md。
E_SCHEMA = "E_SCHEMA"
E_DUP_NODE_ID = "E_DUP_NODE_ID"
E_TOO_DEEP = "E_TOO_DEEP"
E_TOO_MANY_NODES = "E_TOO_MANY_NODES"
E_MISSING_ASSET = "E_MISSING_ASSET"
E_BAD_LINK = "E_BAD_LINK"

MAX_DEPTH = 6
MAX_NODES = 6000


@dataclass(frozen=True)
class Issue:
    code: str
    pointer: str
    message: str

    def render(self) -> str:
        return f"[{self.code}] {self.pointer}: {self.message}"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_schema(path: Path = SCHEMA_PATH) -> dict:
    schema = load_json(path)
    Draft202012Validator.check_schema(schema)
    return schema


def schema_issues(config: Any, schema: dict) -> list[Issue]:
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    issues: list[Issue] = []
    for error in sorted(validator.iter_errors(config), key=lambda e: list(e.absolute_path)):
        issues.append(Issue(E_SCHEMA, error.json_path, error.message))
    return issues


def _walk_strings(node: Any, pointer: str = "") -> Iterable[tuple[str, str]]:
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{pointer}/{key}"
            if isinstance(value, str):
                yield child, value
            else:
                yield from _walk_strings(value, child)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            child = f"{pointer}/{index}"
            if isinstance(value, str):
                yield child, value
            else:
                yield from _walk_strings(value, child)


def semantic_issues(config: Any, bundle_root: Path | None = None) -> list[Issue]:
    if not isinstance(config, dict):
        return []

    library = config.get("library")
    if not isinstance(library, dict):
        return []
    root = library.get("root")
    if not isinstance(root, dict):
        return []

    issues: list[Issue] = []
    seen_ids: dict[str, str] = {}
    node_count = 0
    node_overflow_reported = False
    depth_overflow_reported = False
    links: list[tuple[str, str, str]] = []  # (pointer, node_id, target_id)

    def check_id(node: dict, pointer: str) -> None:
        node_id = node.get("id")
        if not isinstance(node_id, str):
            return
        if node_id in seen_ids:
            issues.append(
                Issue(
                    E_DUP_NODE_ID,
                    f"{pointer}/id",
                    f"节点 id 重复：{node_id}（首次出现于 {seen_ids[node_id]}）",
                )
            )
        else:
            seen_ids[node_id] = pointer

    def count_node(pointer: str) -> None:
        nonlocal node_count, node_overflow_reported
        node_count += 1
        if node_count > MAX_NODES and not node_overflow_reported:
            node_overflow_reported = True
            issues.append(
                Issue(E_TOO_MANY_NODES, pointer, f"节点总数超过上限 {MAX_NODES}")
            )

    def walk_album(album: dict, depth: int, pointer: str) -> None:
        nonlocal depth_overflow_reported
        count_node(pointer)
        check_id(album, pointer)
        if depth > MAX_DEPTH and not depth_overflow_reported:
            depth_overflow_reported = True
            issues.append(
                Issue(
                    E_TOO_DEEP,
                    f"{pointer}",
                    f"目录层级超过上限 {MAX_DEPTH}（当前 {depth}）",
                )
            )
        link = album.get("link")
        if isinstance(link, dict) and link.get("target"):
            links.append(
                (f"{pointer}/link/target", str(album.get("id") or ""), str(link["target"]))
            )
        for index, child in enumerate(album.get("albums") or []):
            if isinstance(child, dict):
                walk_album(child, depth + 1, f"{pointer}/albums/{index}")
        for index, item in enumerate(album.get("items") or []):
            if isinstance(item, dict):
                count_node(f"{pointer}/items/{index}")
                check_id(item, f"{pointer}/items/{index}")

    walk_album(root, 1, "/library/root")

    for pointer, node_id, target_id in links:
        if target_id == node_id:
            issues.append(Issue(E_BAD_LINK, pointer, "连接不能指向自身"))
        elif target_id not in seen_ids:
            issues.append(Issue(E_BAD_LINK, pointer, f"连接目标不存在：{target_id}"))

    if bundle_root is not None:
        issues.extend(_asset_issues(config, bundle_root))

    return issues


def _asset_issues(config: Any, bundle_root: Path) -> list[Issue]:
    root = bundle_root.resolve()
    issues: list[Issue] = []
    for pointer, value in _walk_strings(config):
        if not value.startswith("asset://"):
            continue
        relative = value[len("asset://") :]
        target = (root / relative).resolve()
        if root not in target.parents and target != root:
            issues.append(Issue(E_MISSING_ASSET, pointer, f"资源路径越界：{value}"))
        elif not target.is_file():
            issues.append(Issue(E_MISSING_ASSET, pointer, f"包内资源不存在：{value}"))
    return issues


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def validate_file(
    config_path: Path, schema: dict, bundle_root: Path | None = None
) -> tuple[Any, list[Issue]]:
    config = load_json(config_path)
    issues = schema_issues(config, schema)
    if not issues:
        issues = semantic_issues(config, bundle_root)
    return config, issues


def run_single(args: argparse.Namespace) -> int:
    if not args.config:
        sys.stderr.write("缺少配置文件路径，或使用 --cases 运行契约用例。\n")
        return 2
    config_path = Path(args.config)
    schema = load_schema(Path(args.schema))
    config, issues = validate_file(
        config_path, schema, args.bundle_root and Path(args.bundle_root)
    )

    if args.json:
        print(
            json.dumps(
                {
                    "file": str(config_path),
                    "valid": not issues,
                    "issues": [
                        {"code": i.code, "pointer": i.pointer, "message": i.message}
                        for i in issues
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for issue in issues:
            print(issue.render())
        if issues:
            print(f"\n[FAIL] {config_path} 校验失败，共 {len(issues)} 个问题。")
        else:
            print(f"[OK] {config_path} 校验通过。")

    return 0 if not issues else 1


def run_cases(args: argparse.Namespace) -> int:
    cases_file = Path(args.cases) if isinstance(args.cases, str) else CASES_PATH
    payload = load_json(cases_file)
    schema = load_schema(Path(args.schema))
    base = cases_file.parent

    failures = 0
    cases = payload.get("cases", [])
    for case in cases:
        path = base / case["path"]
        expect_valid = bool(case["valid"])
        _config, issues = validate_file(path, schema)
        actual_valid = not issues
        codes = {issue.code for issue in issues}
        ok = actual_valid == expect_valid
        expected_rule = case.get("rule")
        if ok and not expect_valid and expected_rule:
            ok = expected_rule in codes
        if ok:
            label = "valid" if actual_valid else expected_rule or "invalid"
            print(f"[OK] {case['path']} -> {label}")
        else:
            failures += 1
            print(f"[FAIL] {case['path']} 预期 valid={expect_valid} rule={expected_rule}，实际：")
            for issue in issues:
                print(f"    {issue.render()}")

    print()
    if failures:
        print(f"[FAIL] 契约用例失败 {failures}/{len(cases)}")
        return 1
    print(f"[OK] 契约用例全部通过（{len(cases)}/{len(cases)}）")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 BiliPlayer 播放库配置")
    parser.add_argument("config", nargs="?", help="配置文件路径")
    parser.add_argument("--schema", default=str(SCHEMA_PATH), help="JSON Schema 路径")
    parser.add_argument(
        "--cases",
        nargs="?",
        const=str(CASES_PATH),
        default=None,
        help="运行契约用例集（默认 shared/fixtures/cases.json）",
    )
    parser.add_argument("--bundle-root", default=None, help="配置包解包目录，用于校验 asset:// 资源")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    if args.cases is not None:
        return run_cases(args)
    return run_single(args)


if __name__ == "__main__":
    raise SystemExit(main())
