#!/usr/bin/env python3
"""数学建模证据链工具：登记结果、检查论文、渲染终稿。

只依赖 Python 标准库。用法见 `python evidence.py --help`。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

LEDGER_NAME = "evidence.json"
WORKSPACE_DIRS = ["problem", "data", "code", "results", "figures", "paper"]
PLACEHOLDER = re.compile(r"\{\{ev:([A-Za-z0-9_.\-]+)\}\}")
FIGURE_REF = re.compile(r"figures/[A-Za-z0-9_.\-/]+\.[A-Za-z0-9]+")
PAPER_SUFFIXES = {".md", ".tex"}

DECISIONS_TEMPLATE = """# 决策记录

每个关键判断由队员做出并记在这里：选了什么、放弃了什么、为什么。

| 时间 | 阶段 | 决定 | 放弃的方案 | 理由 | 决定人 |
|---|---|---|---|---|---|
"""


class EvidenceError(Exception):
    """用户可修正的错误。"""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_workspace(start: Path) -> Path:
    current = start.resolve()
    for candidate in [current, *current.parents]:
        if (candidate / LEDGER_NAME).is_file():
            return candidate
    raise EvidenceError(
        f"找不到 {LEDGER_NAME}。请先运行 `evidence.py init <目录>`，"
        "或用 --workspace 指定工作区。"
    )


def load_ledger(workspace: Path) -> dict:
    with (workspace / LEDGER_NAME).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_ledger(workspace: Path, ledger: dict) -> None:
    text = json.dumps(ledger, ensure_ascii=False, indent=2, sort_keys=True)
    (workspace / LEDGER_NAME).write_text(text + "\n", encoding="utf-8")


def relative_to_workspace(workspace: Path, raw: str) -> str:
    path = Path(raw)
    if not path.is_absolute():
        path = workspace / path
    path = path.resolve()
    try:
        return path.relative_to(workspace).as_posix()
    except ValueError as exc:
        raise EvidenceError(f"路径必须在工作区内：{raw}") from exc


def fingerprint(workspace: Path, raw: str, label: str) -> dict:
    rel = relative_to_workspace(workspace, raw)
    full = workspace / rel
    if not full.is_file():
        raise EvidenceError(f"{label}不存在：{rel}")
    return {"path": rel, "sha256": sha256_of(full)}


def cmd_init(args: argparse.Namespace) -> int:
    workspace = Path(args.directory).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    for name in WORKSPACE_DIRS:
        (workspace / name).mkdir(exist_ok=True)
    ledger_path = workspace / LEDGER_NAME
    if ledger_path.exists():
        print(f"已存在 {ledger_path}，未覆盖。")
    else:
        save_ledger(workspace, {"version": 1, "records": {}})
    decisions = workspace / "decisions.md"
    if not decisions.exists():
        decisions.write_text(DECISIONS_TEMPLATE, encoding="utf-8")
    print(f"工作区已就绪：{workspace}")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    workspace = resolve_workspace(args)
    if sum(option is not None for option in (args.value, args.file, args.from_json)) != 1:
        raise EvidenceError("--value、--file、--from 必须且只能给一个。")
    if (args.field is None) != (args.from_json is None):
        raise EvidenceError("--from 和 --field 必须一起使用。")
    if args.format and args.from_json is None:
        raise EvidenceError("--format 只能和 --from 一起使用。")
    if not PLACEHOLDER.fullmatch("{{ev:" + args.key + "}}"):
        raise EvidenceError("键名只能用字母、数字、点、下划线和连字符。")

    record = {
        "source": fingerprint(workspace, args.source, "来源脚本"),
        "inputs": [fingerprint(workspace, item, "输入数据") for item in args.input],
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if args.from_json is not None:
        derived = fingerprint(workspace, args.from_json, "结果文件")
        record["kind"] = "value"
        record["value"] = read_field(workspace / derived["path"], args.field, args.format)
        record["derived_from"] = {**derived, "field": args.field}
    elif args.value is not None:
        record["kind"] = "value"
        record["value"] = args.value
    else:
        record["kind"] = "file"
        record["artifact"] = fingerprint(workspace, args.file, "产物文件")
    if args.unit:
        record["unit"] = args.unit
    if args.note:
        record["note"] = args.note

    ledger = load_ledger(workspace)
    replaced = args.key in ledger["records"]
    ledger["records"][args.key] = record
    save_ledger(workspace, ledger)
    shown = record["value"] if record["kind"] == "value" else record["artifact"]["path"]
    print(f"{'已更新' if replaced else '已登记'} {args.key} = {shown}")
    return 0


def read_field(path: Path, field: str, spec: str | None) -> str:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise EvidenceError(f"结果文件不是有效的 JSON：{path.name}") from exc
    for part in field.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        else:
            raise EvidenceError(f"结果文件中找不到字段 {field}")
    if isinstance(value, (dict, list)) or value is None or isinstance(value, bool):
        raise EvidenceError(f"字段 {field} 不是数值或文本")
    if spec:
        try:
            return format(value, spec)
        except (ValueError, TypeError) as exc:
            raise EvidenceError(f"格式 {spec} 不适用于字段 {field}") from exc
    return str(value)


def cmd_decide(args: argparse.Namespace) -> int:
    workspace = resolve_workspace(args)
    path = workspace / "decisions.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    header = DECISIONS_TEMPLATE[DECISIONS_TEMPLATE.index("| 时间") :]
    if "| 时间 | 阶段 | 决定 |" not in text:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else DECISIONS_TEMPLATE[: -len(header)]) + header

    def cell(value: str) -> str:
        return " ".join(value.split()).replace("|", "／")

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    row = [stamp, args.stage, args.decision, args.rejected or "—", args.reason, args.by]
    path.write_text(text.rstrip("\n") + "\n| " + " | ".join(cell(item) for item in row) + " |\n", encoding="utf-8")
    print(f"已记录决策：{cell(args.decision)}")
    return 0


def stale_reasons(workspace: Path, record: dict) -> list[str]:
    reasons = []
    tracked = [("来源脚本", record["source"])]
    tracked += [("输入数据", item) for item in record.get("inputs", [])]
    if record.get("derived_from"):
        tracked.append(("结果文件", record["derived_from"]))
    if record["kind"] == "file":
        tracked.append(("产物文件", record["artifact"]))
    for label, item in tracked:
        full = workspace / item["path"]
        if not full.is_file():
            reasons.append(f"{label}已不存在：{item['path']}")
        elif sha256_of(full) != item["sha256"]:
            reasons.append(f"{label}在登记后被修改：{item['path']}")
    return reasons


def paper_files(workspace: Path, raw_paths: list[str]) -> list[Path]:
    if raw_paths:
        files = [workspace / relative_to_workspace(workspace, raw) for raw in raw_paths]
    else:
        paper_dir = workspace / "paper"
        files = sorted(
            path
            for path in paper_dir.glob("*")
            if path.is_file() and path.suffix in PAPER_SUFFIXES
        )
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        raise EvidenceError("论文文件不存在：" + "、".join(missing))
    if not files:
        raise EvidenceError("paper/ 下没有 .md 或 .tex 文件。")
    return files


def run_check(workspace: Path, files: list[Path]) -> tuple[list[str], list[str]]:
    """返回 (错误, 提示)。"""
    records = load_ledger(workspace)["records"]
    artifacts = {
        record["artifact"]["path"]: key
        for key, record in records.items()
        if record["kind"] == "file"
    }
    errors: list[str] = []
    used: set[str] = set()

    for path in files:
        name = path.relative_to(workspace).as_posix()
        text = path.read_text(encoding="utf-8")
        for key in sorted(set(PLACEHOLDER.findall(text))):
            if key not in records:
                errors.append(f"{name}：引用了未登记的结果 {key}")
            elif records[key]["kind"] != "value":
                errors.append(f"{name}：{key} 是文件产物，不能当数值引用")
            else:
                used.add(key)
        for figure in sorted(set(FIGURE_REF.findall(text))):
            if figure not in artifacts:
                errors.append(f"{name}：图 {figure} 没有登记来源")
            else:
                used.add(artifacts[figure])

    for key in sorted(used):
        for reason in stale_reasons(workspace, records[key]):
            errors.append(f"{key}：{reason}，需要重跑并重新登记")

    notes = [f"{key} 已登记但论文未引用" for key in sorted(set(records) - used)]
    return errors, notes


def cmd_check(args: argparse.Namespace) -> int:
    workspace = resolve_workspace(args)
    files = paper_files(workspace, args.paper)
    errors, notes = run_check(workspace, files)
    for note in notes:
        print(f"提示：{note}")
    for error in errors:
        print(f"错误：{error}")
    if errors:
        print(f"检查未通过：{len(errors)} 个错误。")
        return 1
    print(f"检查通过：{len(files)} 个论文文件中的结果都能追到代码和数据。")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    workspace = resolve_workspace(args)
    files = paper_files(workspace, args.paper)
    errors, _ = run_check(workspace, files)
    if errors:
        for error in errors:
            print(f"错误：{error}")
        print("检查未通过，未生成终稿。")
        return 1

    records = load_ledger(workspace)["records"]
    out_dir = workspace / "paper" / "build"
    out_dir.mkdir(parents=True, exist_ok=True)
    for path in files:
        text = path.read_text(encoding="utf-8")
        rendered = PLACEHOLDER.sub(lambda match: records[match.group(1)]["value"], text)
        target = out_dir / path.name
        target.write_text(rendered, encoding="utf-8")
        print(f"已生成 {target.relative_to(workspace).as_posix()}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    workspace = resolve_workspace(args)
    records = load_ledger(workspace)["records"]
    if not records:
        print("还没有登记任何结果。")
        return 0
    stale_count = 0
    for key in sorted(records):
        record = records[key]
        shown = record["value"] if record["kind"] == "value" else record["artifact"]["path"]
        unit = f" {record['unit']}" if record.get("unit") else ""
        reasons = stale_reasons(workspace, record)
        state = "过期" if reasons else "有效"
        stale_count += bool(reasons)
        print(f"[{state}] {key} = {shown}{unit}  <- {record['source']['path']}")
        for reason in reasons:
            print(f"        {reason}")
    print(f"共 {len(records)} 条，过期 {stale_count} 条。")
    return 0


def resolve_workspace(args: argparse.Namespace) -> Path:
    if args.workspace:
        workspace = Path(args.workspace).resolve()
        if not (workspace / LEDGER_NAME).is_file():
            raise EvidenceError(f"{workspace} 不是工作区（缺少 {LEDGER_NAME}）。")
        return workspace
    return find_workspace(Path.cwd())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="数学建模证据链工具")
    parser.add_argument("--workspace", help="工作区目录，默认从当前目录向上查找")
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--workspace", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="创建工作区")
    init.add_argument("directory")
    init.set_defaults(handler=cmd_init)

    record = commands.add_parser("record", parents=[shared], help="登记一个结果或图表")
    record.add_argument("key", help="如 q1.rmse、q2.fig_fit")
    record.add_argument("--from", dest="from_json", help="脚本输出的 JSON 结果文件，数值从中读取")
    record.add_argument("--field", help="--from 文件中的字段，嵌套用点分隔，如 q1.rmse")
    record.add_argument("--format", help="数值格式，如 .3f、.1%%、,.2f")
    record.add_argument("--value", help="直接给出数值；脚本没有输出 JSON 时才用")
    record.add_argument("--file", help="图表等产物文件")
    record.add_argument("--source", required=True, help="产生该结果的脚本")
    record.add_argument("--input", action="append", default=[], help="用到的数据文件，可重复")
    record.add_argument("--unit", help="单位")
    record.add_argument("--note", help="备注")
    record.set_defaults(handler=cmd_record)

    decide = commands.add_parser("decide", parents=[shared], help="向 decisions.md 追加一条决策")
    decide.add_argument("--stage", required=True, help="阶段，如 审题、选模型")
    decide.add_argument("--decision", required=True, help="决定了什么")
    decide.add_argument("--rejected", help="放弃的方案")
    decide.add_argument("--reason", required=True, help="理由")
    decide.add_argument("--by", required=True, help="做决定的队员")
    decide.set_defaults(handler=cmd_decide)

    check = commands.add_parser("check", parents=[shared], help="检查论文中的结果能否追到代码和数据")
    check.add_argument("paper", nargs="*", help="论文文件，默认 paper/ 下的 .md 和 .tex")
    check.set_defaults(handler=cmd_check)

    render = commands.add_parser("render", parents=[shared], help="检查通过后把占位符替换为数值")
    render.add_argument("paper", nargs="*", help="论文文件，默认 paper/ 下的 .md 和 .tex")
    render.set_defaults(handler=cmd_render)

    status = commands.add_parser("status", parents=[shared], help="列出已登记的结果及是否过期")
    status.set_defaults(handler=cmd_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except EvidenceError as error:
        print(f"错误：{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
