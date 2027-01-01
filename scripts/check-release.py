#!/usr/bin/env python3
"""Offline registry checks and reproducible skill ZIP; never query a plate."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "taiwan-parking-fee-check"
FILES = (
    "SKILL.md", "agents/openai.yaml", "assets/icon.svg",
    "references/api-specification.md", "references/parking-sources.json",
    "scripts/query-parking-fees.py", "scripts/validate-sources.py", "LICENSE",
)
COUNTIES = set("臺北市 新北市 桃園市 臺中市 臺南市 高雄市 基隆市 新竹市 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義市 嘉義縣 屏東縣 宜蘭縣 花蓮縣 臺東縣 澎湖縣 金門縣 連江縣".split())

def check():
    version = (ROOT / "VERSION").read_text().strip()
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("VERSION must be MAJOR.MINOR.PATCH")
    for filename in FILES:
        if not (ROOT / filename).is_file() or (ROOT / filename).is_symlink():
            raise ValueError(f"Missing file or symlink: {filename}")
    if not re.search(r"(?m)^name: " + re.escape(SKILL_NAME) + r"$", (ROOT / "SKILL.md").read_text()):
        raise ValueError("Unexpected skill name")
    markers = re.findall(r"(?m)^<!-- skill-version: (v[0-9]+\.[0-9]+\.[0-9]+) -->$", (ROOT / "SKILL.md").read_text())
    if markers != ["v" + version]:
        raise ValueError("SKILL.md skill-version marker must match VERSION exactly")
    rows = json.loads((ROOT / "references/parking-sources.json").read_text())["sources"]
    if set(row["county"] for row in rows) != COUNTIES:
        raise ValueError("Registry must cover all 22 counties")
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate source ID")
    for row in rows:
        if not row["web"].startswith("https://"):
            raise ValueError(f"Non-HTTPS web source: {row['id']}")
        api = row.get("api_template")
        if api:
            if not (api.startswith("https://") or (api.startswith("http://") and row.get("api_use") == "blocked_plain_http")):
                raise ValueError(f"Unsafe API source: {row['id']}")
            if "{CarID}" not in api or "{CarType}" not in api:
                raise ValueError(f"API template missing parameters: {row['id']}")
    changelog = (ROOT / "CHANGELOG.md").read_text()
    parts = re.split(r"(?m)^## ", changelog)
    notes = next((part for part in parts[1:] if re.match(re.escape(version) + r"\b", part)), None)
    if notes is None:
        raise ValueError("Missing matching CHANGELOG.md version section")
    return version, notes

def build(out, version, notes):
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"{SKILL_NAME}-v{version}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for filename in FILES:
            info = zipfile.ZipInfo(f"{SKILL_NAME}/{filename}", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, (ROOT / filename).read_bytes())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {f"{SKILL_NAME}/{name}" for name in FILES}
    (out / f"{archive.name}.sha256").write_text(f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n")
    (out / "release-notes.md").write_text("## " + notes.strip() + "\n")
    print(archive.name)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    p.add_argument("--out", type=Path, default=Path("dist"))
    args = p.parse_args()
    v, notes = check()
    if args.check:
        print("Skill registry and release inputs valid.") 
    else:
        build(args.out, v, notes)
