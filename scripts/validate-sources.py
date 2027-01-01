#!/usr/bin/env python3
"""Plate-free HTTPS probes; never interpret HTTP status as fee-query success."""
import argparse, concurrent.futures, json, re, urllib.request, urllib.error, urllib.parse
from pathlib import Path
REG=Path(__file__).resolve().parents[1]/"references"/"parking-sources.json"
# Published releases are the only version authority. No account token or plate.
REPO="houston0625/taiwan-parking-fee-skill"
RELEASES=f"https://github.com/{REPO}/releases"
API=f"https://api.github.com/repos/{REPO}/releases"
MAX_META=5_000_000
TAG_RE=re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
def tag_tuple(tag):
    m=TAG_RE.fullmatch(tag) if isinstance(tag,str) else None
    if not m: raise ValueError("invalid version")
    return tuple(map(int,m.groups()))
def installed_version():
    markers=re.findall(r"(?m)^<!-- skill-version: (v[^\s]+) -->$", (REG.parents[0].parent/"SKILL.md").read_text())
    if len(markers)!=1: raise ValueError("missing or duplicate install version")
    tag_tuple(markers[0])
    return markers[0]
def latest_release(items):
    if not isinstance(items,list): raise ValueError("invalid release list")
    candidates=[]
    for item in items:
        if not isinstance(item,dict) or type(item.get("draft")) is not bool or type(item.get("prerelease")) is not bool:
            raise ValueError("invalid release metadata")
        if item["draft"]: continue
        tag=item.get("tag_name")
        if not isinstance(tag,str) or not TAG_RE.fullmatch(tag): continue
        if not item.get("published_at"): raise ValueError("publication time missing")
        candidates.append((tag_tuple(tag),item))
    if not candidates: raise ValueError("no published semantic version")
    return max(candidates,key=lambda x:x[0])[1]
def release_metadata():
    # Reject redirects and do not transmit private data/auth credentials.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**k): return None
    opener=urllib.request.build_opener(NoRedirect)
    items=[]
    for page in range(1,11):
        req=urllib.request.Request(f"{API}?per_page=100&page={page}",headers={
            "User-Agent":"TaiwanParkingSkillVersion/1.0","Accept":"application/vnd.github+json",
            "Cache-Control":"no-cache"})
        with opener.open(req,timeout=12) as res:
            data=res.read(MAX_META+1)
        if len(data)>MAX_META: raise ValueError("metadata too large")
        batch=json.loads(data)
        if not isinstance(batch,list) or len(batch)>100: raise ValueError("invalid metadata page")
        items.extend(batch)
        if len(batch)<100: return items
    raise ValueError("release history exceeds pagination limit")
def compare_version(installed,items):
    release=latest_release(items)
    latest=release["tag_name"]
    result={"installed_version":installed,"latest_version":latest,
            "release_url":f"{RELEASES}/tag/{latest}","prerelease":release["prerelease"]}
    filename=f"taiwan-parking-fee-check-{latest}.zip"
    if not isinstance(release.get("assets"),list):
        return {**result,"status":"unverified","reason":"missing_release_assets"}
    for name in (filename,filename+".sha256"):
        expected=f"{RELEASES}/download/{latest}/{name}"
        matches=[a for a in release["assets"] if isinstance(a,dict) and a.get("name")==name]
        if len(matches)!=1 or matches[0].get("browser_download_url")!=expected or matches[0].get("state")!="uploaded" or not isinstance(matches[0].get("size"),int) or matches[0]["size"]<=0:
            return {**result,"status":"unverified","reason":"missing_or_invalid_release_asset"}
    local=tag_tuple(installed)
    remote=tag_tuple(latest)
    if local>remote: return {**result,"status":"unverified","reason":"installed_version_newer_than_published"}
    return {**result,"status":"current" if local==remote else "update_required"}
def check_version():
    installed=None
    try:
        installed=installed_version()
        result=compare_version(installed,release_metadata())
    except Exception as exc:
        result={"installed_version":installed,"latest_version":None,"release_url":RELEASES,
                "status":"unverified","reason":type(exc).__name__}
    from datetime import datetime, timezone, timedelta
    result["checked_at"]=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    return result
def version_self_test():
    def row(tag,draft=False,prerelease=True,assets=True):
        filename=f"taiwan-parking-fee-check-{tag}.zip"
        return {"tag_name":tag,"draft":draft,"prerelease":prerelease,"published_at":"2027-01-01T00:00:00Z",
          "assets":[{"name":n,"state":"uploaded","size":100,"browser_download_url":f"{RELEASES}/download/{tag}/{n}"} for n in (filename,filename+".sha256")] if assets else []}
    records=[row("v0.9.0"),row("v0.10.0"),row("v1.0.0",draft=True)]
    assert compare_version("v0.9.0",records)["status"]=="update_required"
    assert compare_version("v0.10.0",records)["status"]=="current"
    assert compare_version("v2.0.0",records)["status"]=="unverified"
    assert compare_version("v0.9.0",records+[row("v0.11.0",assets=False)])["status"]=="unverified"
    tampered=row("v0.12.0");tampered["assets"][0]["browser_download_url"]="https://invalid.example/other.zip"
    assert compare_version("v0.9.0",[tampered])["status"]=="unverified"
    for invalid in ([],{},[row("v1.0.0",draft=True)]):
        try: latest_release(invalid)
        except ValueError: pass
        else: raise AssertionError("invalid release list accepted")
    # Simulate a network failure; never query a plate.
    try:
        original=globals()["release_metadata"]
        def failed(): raise TimeoutError()
        globals()["release_metadata"]=failed
        assert check_version()["status"]=="unverified"
    finally: globals()["release_metadata"]=original
    print("Offline version tests: PASS")

def probe(s):
    url=s["web"]
    row={"id":s["id"],"url":url,"classification":"unverified"}
    if urllib.parse.urlparse(url).scheme!="https": return {**row,"classification":"non_https"}
    try:
        # Do not automatically visit a different destination; inspect any redirect separately.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*a,**k): return None
        opener=urllib.request.build_opener(NoRedirect)
        req=urllib.request.Request(url,headers={"User-Agent":"ParkingSourceVerification/1.0","Accept":"text/html,application/xhtml+xml"})
        with opener.open(req,timeout=12) as res:
            page=res.read(500000).decode("utf-8",errors="replace")
            hints=bool(re.search(r"車牌|車號|停車費|停車繳費",page))
            fields=bool(re.search(r"<input\b|<form\b",page,re.I))
            return {**row,"http":res.status,"classification":"page_reachable_candidate" if hints and fields else "page_reachable_needs_inspection","query_text_hint":hints,"form_hint":fields}
    except urllib.error.HTTPError as e:
        return {**row,"http":e.code,"classification":"redirect_needs_verification" if 300<=e.code<400 else "http_error_or_access_restriction","redirect":e.headers.get("Location") if 300<=e.code<400 else None}
    except Exception as e: return {**row,"classification":"network_or_tls_error","error_type":type(e).__name__}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--only",nargs="+"); p.add_argument("--api-docs",action="store_true",help="also probe HTTPS documentation without any plate"); p.add_argument("--check-version",action="store_true",help="plate-free release preflight"); p.add_argument("--version-self-test",action="store_true"); args=p.parse_args()
    if args.version_self_test: version_self_test(); return
    if args.check_version:
        result=check_version()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        raise SystemExit(0 if result["status"]=="current" else 10 if result["status"]=="update_required" else 11)
    rows=json.loads(REG.read_text())["sources"]
    if args.only:
        unknown=set(args.only)-{r["id"] for r in rows}
        if unknown:p.error("unknown source IDs")
        rows=[r for r in rows if r["id"] in args.only]
    if args.api_docs:
        rows=rows+[{"id":r["id"]+":api-doc","web":r["api_documentation"]} for r in rows if r.get("api_documentation","").startswith("https:")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex: result=list(ex.map(probe,rows))
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
