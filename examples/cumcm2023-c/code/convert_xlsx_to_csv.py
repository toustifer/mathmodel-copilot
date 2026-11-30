from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]


def write_rows(path: Path, headers: list[str], rows: Iterable[tuple]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def convert_standard(source: Path, target: Path) -> int:
    wb = load_workbook(source, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    iterator = ws.iter_rows(values_only=True)
    headers = [str(x) if x is not None else "" for x in next(iterator)]
    count = write_rows(target, headers, iterator)
    wb.close()
    return count


def convert_attachment4(source: Path, target: Path) -> int:
    """Flatten the two heterogeneous sheets while preserving their source sheet."""
    wb = load_workbook(source, read_only=True, data_only=True)

    def rows():
        for ws in wb.worksheets:
            iterator = ws.iter_rows(values_only=True)
            next(iterator)  # skip each sheet's header; the normalized header is below
            for row in iterator:
                values = list(row) + [None] * 3
                if ws.max_column == 3 and ws.title.startswith("平均损耗率"):
                    yield (ws.title, values[0], values[1], values[2], None, None, None)
                else:
                    yield (ws.title, None, None, None, values[0], values[1], values[2])

    headers = [
        "工作表",
        "小分类编码",
        "小分类名称",
        "平均损耗率(%)_小分类编码_不同值",
        "单品编码",
        "单品名称",
        "损耗率(%)",
    ]
    count = write_rows(target, headers, rows())
    wb.close()
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Stream-convert the four source xlsx attachments to CSV.")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    data_dir = args.data_dir

    jobs = [
        ("附件1.xlsx", "附件1.csv", convert_standard),
        ("附件2.xlsx", "附件2.csv", convert_standard),
        ("附件3.xlsx", "附件3.csv", convert_standard),
        ("附件4.xlsx", "附件4.csv", convert_attachment4),
    ]
    for source_name, target_name, converter in jobs:
        source = data_dir / source_name
        target = data_dir / target_name
        count = converter(source, target)
        print(f"{source_name} -> {target_name}: {count} data rows")


if __name__ == "__main__":
    main()
