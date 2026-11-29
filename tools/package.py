#!/usr/bin/env python3
"""把技能打成 TokenRand 桌面端可安装的包，并生成技能清单。

输出目录的结构与官网下载目录一致：
    <输出>/skills.json
    <输出>/skills/<id>/<版本>/<id>-<版本>.zip

同样的输入总是得到字节相同的压缩包。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_PATH = "/downloads/tokenrand-desktop/"
SKIP_DIRS = {"__pycache__"}
SKIP_SUFFIXES = {".pyc"}
FIXED_TIME = (2020, 1, 1, 0, 0, 0)
MAX_PACKAGE = 8 << 20


def skill_files(skill_dir: Path) -> list[Path]:
    files = []
    for path in sorted(skill_dir.rglob("*")):
        relative = path.relative_to(skill_dir)
        if not path.is_file() or path.suffix in SKIP_SUFFIXES:
            continue
        if any(part in SKIP_DIRS or part.startswith(".") for part in relative.parts):
            continue
        files.append(path)
    return files


def build_zip(skill_dir: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in skill_files(skill_dir):
            info = zipfile.ZipInfo(path.relative_to(skill_dir).as_posix(), FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(ROOT / "dist"), help="输出目录")
    parser.add_argument("--origin", default="https://tokenrand.top", help="下载站点")
    args = parser.parse_args(argv)

    meta = json.loads((ROOT / "store.json").read_text(encoding="utf-8"))
    skill_id, version = meta["id"], meta["version"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", skill_id):
        raise SystemExit("store.json 的 id 只能用小写字母、数字和连字符")
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
        raise SystemExit("store.json 的 version 须为 x.y.z")
    if not meta["name"].strip() or len(meta["name"]) > 60 or len(meta["description"]) > 300:
        raise SystemExit("store.json 的 name 须为 1 到 60 字，description 不超过 300 字")

    skill_dir = ROOT / "skills" / skill_id
    if not (skill_dir / "SKILL.md").is_file():
        raise SystemExit(f"找不到 {skill_dir / 'SKILL.md'}")

    output = Path(args.output).resolve()
    relative = f"skills/{skill_id}/{version}/{skill_id}-{version}.zip"
    package = output / relative
    build_zip(skill_dir, package)
    raw = package.read_bytes()
    if len(raw) > MAX_PACKAGE:
        raise SystemExit("技能包超过 8 MB")

    entry = {
        "id": skill_id,
        "name": meta["name"],
        "description": meta["description"],
        "version": version,
        "url": args.origin.rstrip("/") + BASE_PATH + relative,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size": len(raw),
    }
    manifest_path = output / "skills.json"
    manifest = {"schemaVersion": 1, "skills": []}
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["skills"] = [item for item in manifest["skills"] if item["id"] != skill_id] + [entry]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"{relative}  {entry['size']} bytes  sha256 {entry['sha256']}")
    print(f"清单：{manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
