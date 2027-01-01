#!/usr/bin/env python3
"""Offline registry checks and reproducible skill ZIP; never query a plate."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import runpy
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "taiwan-parking-fee-check"
FILES = (
    "SKILL.md", "agents/openai.yaml", "assets/icon.svg",
    "references/api-specification.md", "references/parking-sources.json",
    "scripts/query-parking-fees.py", "scripts/validate-sources.py", "LICENSE",
)
COUNTIES = set("臺北市 新北市 桃園市 臺中市 臺南市 高雄市 基隆市 新竹市 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義市 嘉義縣 屏東縣 宜蘭縣 花蓮縣 臺東縣 澎湖縣 金門縣 連江縣".split())

def check_host_policy(reg, base=None, today=None):
    """Every URL that could receive a plate must be government, evidenced contractor, or quarantined."""
    vs = runpy.run_path(str(ROOT / "scripts" / "validate-sources.py"))
    policy = reg["plate_host_policy"]
    # The registry may not widen trust on its own: these must equal the constants compiled into the scripts.
    if policy.get("cooling_days") != vs["COOLING_DAYS"]:
        raise ValueError("cooling_days differs from the hard-coded policy")
    if tuple(policy["government_suffixes"]) != vs["GOV_SUFFIXES"] or tuple(policy["evidence_hosts"]) != vs["EVIDENCE_HOSTS"]:
        raise ValueError("plate_host_policy suffixes/evidence hosts differ from the hard-coded policy")
    contractors, quarantined = policy["contractor_hosts"], policy["quarantined_hosts"]
    if set(contractors) & set(quarantined):
        raise ValueError("Host listed as both contractor and quarantined")
    for host, entry in contractors.items():
        if vs["url_host"]("https://" + host)[1] != host or vs["is_gov"](host):
            raise ValueError(f"Invalid contractor host: {host}")
        scheme, ev = vs["url_host"](entry.get("evidence"))
        if scheme != "https" or not (vs["is_gov"](ev) or ev in vs["EVIDENCE_HOSTS"]):
            raise ValueError(f"Contractor evidence must be an HTTPS government or TDX page: {host}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry.get("verified", "")):
            raise ValueError(f"Contractor host needs a verified date: {host}")
        try:
            added, active = (datetime.date.fromisoformat(entry[k]) for k in ("added", "active_from"))
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Contractor host needs added and active_from dates: {host}")
        if (active - added).days < vs["COOLING_DAYS"]:
            raise ValueError(f"Cooling-off period shorter than {vs['COOLING_DAYS']} days: {host}")
        prefixes = entry.get("allowed_prefixes")
        if not isinstance(prefixes, list) or not prefixes:
            raise ValueError(f"Contractor host needs allowed_prefixes: {host}")
        for prefix in prefixes:
            if not isinstance(prefix, str) or vs["canonical"](prefix) != prefix or not prefix.startswith(f"https://{host}/") or not prefix.endswith("/"):
                raise ValueError(f"Invalid prefix for {host}: {prefix}")
        identity = entry.get("identity")
        if not isinstance(identity, dict) or not identity.get("tls_issuer"):
            raise ValueError(f"Contractor host needs a recorded identity: {host}")
        if vs["registrable_domain"](host) and not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", identity.get("registered", "")) and identity.get("nameservers")):
            raise ValueError(f"Contractor host needs its domain registration recorded: {host}")
        # A pull request cannot backdate a new host or shorten an existing cooling-off period.
        if base is not None:
            old = base.get("plate_host_policy", {}).get("contractor_hosts", {}).get(host)
            now = today or vs["today"]()
            if old is None or "added" not in old:
                if not -7 <= (added - now).days <= 1:
                    raise ValueError(f"New contractor host must be dated within the last 7 days: {host}")
            elif entry["added"] != old["added"] or active < datetime.date.fromisoformat(old["active_from"]):
                raise ValueError(f"Cooling-off dates of an existing host were weakened: {host}")
        if "evidence_check" in entry and (entry["evidence_check"] != "browser_only" or not entry.get("evidence_check_reason")):
            raise ValueError(f"Unsupported evidence_check: {host}")
    for host, entry in quarantined.items():
        if vs["url_host"]("https://" + host)[1] != host or not entry.get("reason") or not entry.get("since"):
            raise ValueError(f"Invalid quarantine entry: {host}")
    used = set()
    used_prefixes = set()
    for row in reg["sources"]:
        for kind, url in vs["plate_urls"](row):
            status = vs["plate_host_status"](url, reg)
            host = vs["url_host"](url)[1]
            used.add(host)
            if host in contractors:
                # Prefixes must be exactly what the registry URLs need: the API path up to the plate, or the form's directory.
                target = vs["canonical"](url.split("{CarID}")[0] if kind == "api" else url) or ""
                used_prefixes.add((host, target if kind == "api" else target[:target.rfind("/") + 1]))
            if status in vs["ALLOWED"] or status in ("quarantined", "cooling_off"):
                continue
            if status == "blocked_plain_http" and kind == "api" and row.get("api_use") == "blocked_plain_http":
                continue
            raise ValueError(f"Plate URL not permitted ({status}): {row['id']} {kind} {url}")
    declared = {(h, p) for h, e in contractors.items() for p in e["allowed_prefixes"]}
    if declared != used_prefixes:
        raise ValueError(f"allowed_prefixes must match the registry URLs exactly: {sorted(declared ^ used_prefixes)}")
    unused = (set(contractors) | set(quarantined)) - used
    if unused:
        raise ValueError(f"Policy lists hosts no source uses: {sorted(unused)}")

def check(base=None):
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("VERSION must be MAJOR.MINOR.PATCH")
    for filename in FILES:
        if not (ROOT / filename).is_file() or (ROOT / filename).is_symlink():
            raise ValueError(f"Missing file or symlink: {filename}")
    if not re.search(r"(?m)^name: " + re.escape(SKILL_NAME) + r"$", (ROOT / "SKILL.md").read_text(encoding="utf-8")):
        raise ValueError("Unexpected skill name")
    markers = re.findall(r"(?m)^<!-- skill-version: (v[0-9]+\.[0-9]+\.[0-9]+) -->$", (ROOT / "SKILL.md").read_text(encoding="utf-8"))
    if markers != ["v" + version]:
        raise ValueError("SKILL.md skill-version marker must match VERSION exactly")
    reg = json.loads((ROOT / "references/parking-sources.json").read_text(encoding="utf-8"))
    check_host_policy(reg, base)
    rows = reg["sources"]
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
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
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
    (out / f"{archive.name}.sha256").write_text(encoding="utf-8",data=f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n")
    (out / "release-notes.md").write_text(encoding="utf-8",data="## " + notes.strip() + "\n")
    print(archive.name)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    p.add_argument("--base", type=Path, help="registry from the base branch, to verify cooling-off dates")
    p.add_argument("--out", type=Path, default=Path("dist"))
    args = p.parse_args()
    v, notes = check(json.loads(args.base.read_text(encoding="utf-8")) if args.base else None)
    if args.check:
        print("Skill registry and release inputs valid.") 
    else:
        build(args.out, v, notes)
