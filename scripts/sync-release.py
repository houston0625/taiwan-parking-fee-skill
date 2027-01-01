#!/usr/bin/env python3
"""Install immutable, checksum-verified published Skill ZIPs; never run downloaded code."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from datetime import datetime, timezone
import urllib.request
import unittest
import zipfile

REPO = "houston0625/taiwan-parking-fee-skill"
NAME = "taiwan-parking-fee-check"
FILES = {"SKILL.md", "agents/openai.yaml", "assets/icon.svg", "references/api-specification.md",
         "references/parking-sources.json", "scripts/query-parking-fees.py", "scripts/validate-sources.py", "LICENSE"}
MARKER = ".github-release.json"
MAX = 5_000_000

def digest(data):
    return hashlib.sha256(data).hexdigest()

def version(tag):
    if not re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", tag):
        raise ValueError("Invalid version tag")
    return tuple(map(int, tag[1:].split(".")))

def fetch(url, limit=MAX):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent":"TaiwanParkingSkillSync/1.0",
            "Accept":"application/vnd.github+json" if "api.github.com" in url else "application/octet-stream"}), timeout=30) as r:
        data = r.read(limit+1)
    if len(data) > limit:
        raise ValueError("Download exceeds limit")
    return data

def select_release(items, tag=None, stable_only=False):
    available = []
    for item in items:
        try: key = version(item["tag_name"])
        except (KeyError, ValueError): continue
        if item.get("draft") or (stable_only and item.get("prerelease")) or (tag and item["tag_name"] != tag):
            continue
        available.append((key,item))
    if not available:
        raise ValueError("No matching published release")
    return max(available,key=lambda x:x[0])[1]

def unpack(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        expected = {f"{NAME}/{f}" for f in FILES}
        if len(names) != len(expected) or set(names) != expected:
            raise ValueError("Unexpected archive paths or duplicate entries")
        if sum(i.file_size for i in infos) > MAX:
            raise ValueError("Archive expands beyond limit")
        result = {}
        for i in infos:
            if i.is_dir() or (i.external_attr >> 16) & 0o170000 not in (0, 0o100000):
                raise ValueError("Archive contains non-regular file")
            result[str(PurePosixPath(i.filename).relative_to(NAME))] = z.read(i)
    if b"\nname: taiwan-parking-fee-check\n" not in result["SKILL.md"]:
        raise ValueError("Wrong Skill name")
    return result

def manifest(files):
    return {name:digest(data) for name,data in files.items()}

def current_manifest(target):
    result = {}
    for path in target.rglob("*"):
        if path.is_symlink(): raise ValueError("Local Skill contains symlink")
        if path.is_file() and path != target / MARKER:
            result[path.relative_to(target).as_posix()] = digest(path.read_bytes())
    return result

def install(target, state, tag, sha, files, replace_existing=False):
    if target.is_symlink(): raise ValueError("Refusing symlink destination")
    if target.exists():
        if not target.is_dir(): raise ValueError("Destination is not a directory")
        marker = target / MARKER
        if marker.is_symlink(): raise ValueError("Refusing symlink marker")
        old = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else None
        if old and old.get("repository") == REPO:
            if version(tag) < version(old["tag"]): raise ValueError("Refusing version downgrade")
            if current_manifest(target) != old["files"]: raise ValueError("Local changes detected; inspect manually")
            if tag == old["tag"]:
                if old["archive_sha256"] != sha: raise ValueError("Published version checksum changed")
                return "already installed"
        elif not replace_existing:
            raise ValueError("Unmanaged installation exists; inspect it and use --replace-existing once to back up and adopt")
    target.parent.mkdir(parents=True,exist_ok=True)
    state.mkdir(parents=True,exist_ok=True)
    backup = None
    with tempfile.TemporaryDirectory(prefix=".parking-stage-",dir=target.parent) as tmp:
        stage = Path(tmp) / NAME
        stage.mkdir()
        for name,data in files.items():
            dst = stage / name
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_bytes(data)
        (stage / MARKER).write_text(encoding="utf-8",data=json.dumps({"repository":REPO,"tag":tag,"archive_sha256":sha,"files":manifest(files)},indent=2))
        if target.exists():
            folder = state / "backups" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            folder.mkdir(parents=True)
            backup = folder / NAME
            shutil.move(str(target),str(backup))
        try:
            stage.rename(target)
        except Exception:
            if backup and not target.exists(): shutil.move(str(backup),str(target))
            raise
    return f"installed {tag}" + (f"; backup: {backup}" if backup else "")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--target",choices=("codex","claude","both"),default="both")
    p.add_argument("--version",help="specific published tag, e.g. v0.2.0")
    p.add_argument("--stable-only",action="store_true",help="exclude prereleases; default includes previews")
    p.add_argument("--replace-existing",action="store_true",help="one-time adoption of unmanaged local copy with backup")
    p.add_argument("--self-test",action="store_true")
    args = p.parse_args()
    if args.self_test:
        unittest.main(argv=["sync-release"],exit=True)
    home = Path.home()
    state = home / ".parking-skill-sync"
    state.mkdir(exist_ok=True)
    lock = state / "lock"
    try: lock.mkdir()
    except FileExistsError: raise SystemExit("Sync already running or stale lock; inspect before removal")
    try:
        base = f"https://api.github.com/repos/{REPO}/releases"
        if args.version:
            version(args.version)
            items = [json.loads(fetch(f"{base}/tags/{args.version}"))]
        else:
            items = json.loads(fetch(f"{base}?per_page=100"))
        release = select_release(items,args.version,args.stable_only)
        tag = release["tag_name"]
        filename = f"{NAME}-{tag}.zip"
        assets = {asset["name"]:asset for asset in release["assets"]}
        def asset(name):
            expected = f"https://github.com/{REPO}/releases/download/{tag}/{name}"
            if assets[name]["browser_download_url"] != expected: raise ValueError("Unexpected asset URL")
            return fetch(expected)
        checksum = asset(filename+".sha256").decode("ascii").strip().split()
        if len(checksum)!=2 or checksum[1]!=filename or not re.fullmatch(r"[a-f0-9]{64}",checksum[0]):
            raise ValueError("Invalid checksum file")
        data = asset(filename)
        if digest(data)!=checksum[0]: raise ValueError("SHA-256 mismatch")
        files = unpack(data)
        if version(tag) >= (0,4,0):
            markers = re.findall(rb"(?m)^<!-- skill-version: (v[0-9]+\.[0-9]+\.[0-9]+) -->$", files["SKILL.md"])
            if markers != [tag.encode("ascii")]: raise ValueError("Archive version marker mismatch")
        targets = {"codex":home/".agents"/"skills"/NAME,"claude":home/".claude"/"skills"/NAME}
        for target in targets if args.target=="both" else [args.target]:
            print(f"{target}: {install(targets[target],state,tag,checksum[0],files,args.replace_existing)}")
    finally:
        lock.rmdir()

class SyncTests(unittest.TestCase):
    def test_select(self):
        self.assertEqual(select_release([{"tag_name":"v0.9.0"},{"tag_name":"v0.10.0"},{"tag_name":"v1.0.0","draft":True}])["tag_name"],"v0.10.0")
    def test_archive(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            for f in FILES: z.writestr(f"{NAME}/{f}",b"---\nname: taiwan-parking-fee-check\n---\n" if f=="SKILL.md" else b"x")
        self.assertEqual(set(unpack(b.getvalue())),FILES)
        with zipfile.ZipFile(b,"a") as z: z.writestr("../bad",b"x")
        with self.assertRaises(ValueError): unpack(b.getvalue())
    def test_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"skills"/NAME; state=Path(tmp)/"state"
            self.assertIn("installed",install(target,state,"v0.1.0","hash",{"SKILL.md":b"a"}))
            self.assertEqual(install(target,state,"v0.1.0","hash",{"SKILL.md":b"a"}),"already installed")
            self.assertIn("backup",install(target,state,"v0.2.0","hash2",{"SKILL.md":b"b"}))
            (target/"SKILL.md").write_text("local")
            with self.assertRaises(ValueError): install(target,state,"v0.3.0","hash3",{"SKILL.md":b"c"})

if __name__ == "__main__": main()
