#!/usr/bin/env python3
"""Plate-free HTTPS probes; never interpret HTTP status as fee-query success."""
import argparse, concurrent.futures, datetime, json, re, socket, ssl, urllib.request, urllib.error, urllib.parse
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
    markers=re.findall(r"(?m)^<!-- skill-version: (v[^\s]+) -->$", (REG.parents[0].parent/"SKILL.md").read_text(encoding="utf-8"))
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

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None
def source_opener():
    """No redirects. Full chain and hostname verification stay on; only the RFC 5280 strict flag
    (default since Python 3.13) is cleared, because Taiwan government CA chains lack a Subject Key
    Identifier and would otherwise fail on every .gov.tw host."""
    ctx=ssl.create_default_context()
    ctx.verify_flags&=~getattr(ssl,"VERIFY_X509_STRICT",0)
    return urllib.request.build_opener(NoRedirect,urllib.request.HTTPSHandler(context=ctx))
# ---- Plate host allowlist -------------------------------------------------
# Hard-coded on purpose: the registry cannot widen these by itself. CI asserts
# the registry's informative copies match.
GOV_SUFFIXES=(".gov.tw",".gov.taipei")
EVIDENCE_HOSTS=("tdx.transportdata.tw",)
ALLOWED=("allowed_government","allowed_contractor")
COOLING_DAYS=21  # a newly listed contractor host receives no plate until this many days after it was added
RDAP={".tw":"https://ccrdap.twnic.tw/tw/domain/",".com":"https://rdap.verisign.com/com/v1/domain/"}
def today(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
def registrable_domain(host):
    """Domain whose registration can be watched, or None for shared cloud hosts."""
    labels=host.split(".")
    if host.endswith(".amazonaws.com"): return None
    if re.search(r"\.(com|org|net|idv)\.tw$",host) and len(labels)>=3: return ".".join(labels[-3:])
    if host.endswith((".tw",".com")) and len(labels)>=2: return ".".join(labels[-2:])
    return None
def canonical(url):
    """https://host/path with no port, query or fragment; None if the path could hide another destination."""
    scheme,host=url_host(url)
    if host is None: return None
    p=urllib.parse.urlsplit(url)
    if p.port is not None or re.search(r"(^|/)\.{1,2}(/|$)|//|%2e|%2f|%5c|%00|;",p.path,re.I): return None
    return f"{scheme}://{host}{p.path or '/'}"
def is_gov(host): return any(host.endswith(s) and len(host)>len(s) for s in GOV_SUFFIXES)
def url_host(url):
    """Hostname of a strictly formed URL, else None. Rejects userinfo, backslashes, whitespace and control characters."""
    if not isinstance(url,str) or re.search(r"[\\\s\x00-\x1f\x7f@]",url): return None,None
    try: p=urllib.parse.urlsplit(url); host=(p.hostname or "").lower().rstrip("."); p.port
    except ValueError: return None,None
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+",host): return None,None
    return p.scheme,host
def plate_urls(source):
    """Every registry URL that could receive a plate: (kind,url)."""
    out=[("web",source["web"])]+[("web_alternative",u) for u in source.get("web_alternatives",[])]
    if source.get("api_template"): out.append(("api",source["api_template"]))
    return out
def registered_hosts(reg):
    return {url_host(u)[1] for s in reg["sources"] for _,u in plate_urls(s)}-{None}
def plate_host_status(url,reg,on=None):
    """Decide whether a plate may be sent to this URL. Only ALLOWED statuses permit it."""
    scheme,host=url_host(url)
    if host is None: return "invalid_url"
    if scheme!="https": return "blocked_plain_http"
    policy=reg["plate_host_policy"]
    if host in policy["quarantined_hosts"]: return "quarantined"
    if host not in registered_hosts(reg): return "not_in_registry"
    if is_gov(host): return "allowed_government"
    entry=policy["contractor_hosts"].get(host)
    if entry is None: return "not_allowlisted"
    # Contractor hosts are locked to exact URL prefixes, not the whole host.
    target=canonical(url)
    if target is None or not any(target.startswith(prefix) for prefix in entry.get("allowed_prefixes",[])): return "path_not_allowlisted"
    try: active=datetime.date.fromisoformat(entry["active_from"])
    except (KeyError,TypeError,ValueError): return "cooling_off"
    return "allowed_contractor" if (on or today())>=active else "cooling_off"
def allowlist_report(reg):
    rows=[]
    for s in reg["sources"]:
        allowed=[];refused=[]
        for kind,u in plate_urls(s):
            st=plate_host_status(u,reg)
            (allowed if st in ALLOWED else refused).append({"kind":kind,"url":u,"status":st})
        rows.append({"id":s["id"],"county":s["county"],"scope":s["scope"],"plate_allowed":allowed,"plate_refused":refused})
    return rows
def check_host(value,reg):
    url=value if "://" in value else "https://"+value
    st=plate_host_status(url,reg)
    result={"host":url_host(url)[1],"status":st,"plate_allowed":st in ALLOWED}
    entry=reg["plate_host_policy"]["contractor_hosts"].get(result["host"])
    if entry: result.update(allowed_prefixes=entry.get("allowed_prefixes",[]),active_from=entry.get("active_from"))
    return result
def observe_identity(host):
    """Plate-free signals that change when a host or its domain changes hands."""
    ctx=ssl.create_default_context(); ctx.verify_flags&=~getattr(ssl,"VERIFY_X509_STRICT",0)
    with ctx.wrap_socket(socket.create_connection((host,443),timeout=15),server_hostname=host) as s: cert=s.getpeercert()
    seen={"tls_issuer":dict(x[0] for x in cert["issuer"]).get("organizationName")}
    domain=registrable_domain(host)
    if domain:
        base=next(v for k,v in RDAP.items() if domain.endswith(k))
        req=urllib.request.Request(base+domain,headers={"User-Agent":"ParkingSourceVerification/1.0","Accept":"application/rdap+json"})
        with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as res: data=json.loads(res.read(1_000_000))
        seen["registered"]=next(e["eventDate"][:10] for e in data["events"] if e.get("eventAction")=="registration")
        seen["nameservers"]=sorted(n["ldhName"].lower().rstrip(".") for n in data.get("nameservers",[]))
    return seen
def identity_probe(item):
    host,entry=item
    row={"id":"identity:"+host,"classification":"unverified"}
    try: seen=observe_identity(host)
    except Exception as e: return {**row,"classification":"network_or_tls_error","error_type":type(e).__name__}
    changed=sorted(k for k in set(seen)|set(entry.get("identity",{})) if seen.get(k)!=entry.get("identity",{}).get(k))
    return {**row,"classification":"identity_changed" if changed else "identity_unchanged","changed":changed}
def evidence_probe(item):
    """Plate-free: does the government/TDX evidence page still name the contractor host?"""
    host,entry=item; url=entry["evidence"]
    row={"id":"evidence:"+host,"url":url,"classification":"unverified"}
    scheme,ev=url_host(url)
    if scheme!="https" or ev is None or not (is_gov(ev) or ev in EVIDENCE_HOSTS): return {**row,"classification":"evidence_not_government"}
    if entry.get("evidence_check")=="browser_only": return {**row,"classification":"evidence_requires_browser"}
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"ParkingSourceVerification/1.0","Accept":"text/html,application/json"})
        with source_opener().open(req,timeout=20) as res:
            page=res.read(2_000_000).decode("utf-8",errors="replace").lower()
        return {**row,"http":res.status,"classification":"evidence_lists_host" if host in page else "evidence_host_not_found"}
    except urllib.error.HTTPError as e:
        return {**row,"http":e.code,"classification":"redirect_needs_verification" if 300<=e.code<400 else "http_error_or_access_restriction"}
    except Exception as e: return {**row,"classification":"network_or_tls_error","error_type":type(e).__name__}
def allowlist_self_test():
    reg={"plate_host_policy":{"contractor_hosts":{"ok.example.com.tw":{"allowed_prefixes":["https://ok.example.com.tw/x/"],"active_from":"2027-01-22"},"new.example.com.tw":{"allowed_prefixes":["https://new.example.com.tw/"],"active_from":"2027-03-01"}},"quarantined_hosts":{"bad.example.com.tw":{}}},
         "sources":[{"id":"a","web":"https://park.city.gov.tw/q","web_alternatives":["https://bad.example.com.tw/"],"api_template":"https://ok.example.com.tw/x/{CarID}"},
                    {"id":"b","web":"https://other.example.com.tw/"},{"id":"d","web":"https://new.example.com.tw/q","web_alternatives":["https://ok.example.com.tw/other/"]},{"id":"c","web":"http://plain.city.gov.tw/"}]}
    want={"https://park.city.gov.tw/q":"allowed_government","https://PARK.city.gov.tw./q":"allowed_government",
          "https://ok.example.com.tw/x/{CarID}":"allowed_contractor","https://bad.example.com.tw/":"quarantined",
          "https://other.example.com.tw/":"not_allowlisted","http://plain.city.gov.tw/":"blocked_plain_http",
          "https://unlisted.gov.tw/":"not_in_registry","https://evil.example.com/":"not_in_registry",
          "https://park.city.gov.tw.evil.example.com/":"not_in_registry","https://evilgov.tw/":"not_in_registry",
          "https://park.city.gov.tw@evil.example.com/":"invalid_url","https://evil.example.com\\@park.city.gov.tw/":"invalid_url",
          "https://park.city.gov.tw /q":"invalid_url","https://gov.tw/":"not_in_registry","park.city.gov.tw":"invalid_url","":"invalid_url",None:"invalid_url"}
    want.update({"https://ok.example.com.tw/other/":"path_not_allowlisted","https://ok.example.com.tw/":"path_not_allowlisted",
          "https://ok.example.com.tw/x/../other/":"path_not_allowlisted","https://ok.example.com.tw/x/%2e%2e/other":"path_not_allowlisted",
          "https://ok.example.com.tw/x//evil":"path_not_allowlisted","https://ok.example.com.tw:8443/x/a":"path_not_allowlisted",
          "https://ok.example.com.tw/x/a?b=1":"allowed_contractor","https://new.example.com.tw/q":"cooling_off"})
    day=datetime.date(2027,2,1)
    for url,status in want.items():
        got=plate_host_status(url,reg,day)
        assert got==status,(url,got,status)
    assert plate_host_status("https://ok.example.com.tw/x/{CarID}",reg,datetime.date(2027,1,21))=="cooling_off"
    assert plate_host_status("https://new.example.com.tw/q",reg,datetime.date(2027,3,1))=="allowed_contractor"
    assert check_host("park.city.gov.tw",reg)["plate_allowed"] and not check_host("evil.example.com",reg)["plate_allowed"]
    assert registrable_domain("a.b.example.com.tw")=="example.com.tw" and registrable_domain("x.acme.com")=="acme.com" and registrable_domain("id.execute-api.ap-southeast-1.amazonaws.com") is None
    assert not is_gov("gov.tw") and not is_gov("xgov.tw") and is_gov("a.gov.taipei")
    print("Offline allowlist tests: PASS")

# Central public registry: data only, from the highest published semantic release.
# The registry's schema generation is fixed in this client. No raw main, user URL,
# local fallback, script download, account token, or plate is used.
REGISTRY_ASSET="parking-sources.v1.json"
REGISTRY_MIN_TAG="v0.6.0"
MAX_REGISTRY=1_000_000
COUNTIES=set("臺北市 新北市 桃園市 臺中市 臺南市 高雄市 基隆市 新竹市 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義市 嘉義縣 屏東縣 宜蘭縣 花蓮縣 臺東縣 澎湖縣 金門縣 連江縣".split())
def load_packaged_registry():
    """Maintenance and offline test fixture only. Never authorizes a runtime plate."""
    return json.loads(REG.read_text(encoding="utf-8"))
def unique_object(pairs):
    out={}
    for key,value in pairs:
        if key in out: raise ValueError("duplicate JSON field")
        out[key]=value
    return out
def validate_remote_host_policy(reg):
    """Every URL that could receive a plate must be government, evidenced contractor, or quarantined."""
    policy = reg["plate_host_policy"]
    # The registry may not widen trust on its own: these must equal the constants compiled into the scripts.
    if policy.get("cooling_days") != COOLING_DAYS:
        raise ValueError("cooling_days differs from the hard-coded policy")
    if tuple(policy["government_suffixes"]) != GOV_SUFFIXES or tuple(policy["evidence_hosts"]) != EVIDENCE_HOSTS:
        raise ValueError("plate_host_policy suffixes/evidence hosts differ from the hard-coded policy")
    contractors, quarantined = policy["contractor_hosts"], policy["quarantined_hosts"]
    if set(contractors) & set(quarantined):
        raise ValueError("Host listed as both contractor and quarantined")
    for host, entry in contractors.items():
        if url_host("https://" + host)[1] != host or is_gov(host):
            raise ValueError(f"Invalid contractor host: {host}")
        scheme, ev = url_host(entry.get("evidence"))
        if scheme != "https" or not (is_gov(ev) or ev in EVIDENCE_HOSTS):
            raise ValueError(f"Contractor evidence must be an HTTPS government or TDX page: {host}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry.get("verified", "")):
            raise ValueError(f"Contractor host needs a verified date: {host}")
        try:
            added, active = (datetime.date.fromisoformat(entry[k]) for k in ("added", "active_from"))
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Contractor host needs added and active_from dates: {host}")
        if (active - added).days < COOLING_DAYS:
            raise ValueError(f"Cooling-off period shorter than {COOLING_DAYS} days: {host}")
        prefixes = entry.get("allowed_prefixes")
        if not isinstance(prefixes, list) or not prefixes:
            raise ValueError(f"Contractor host needs allowed_prefixes: {host}")
        for prefix in prefixes:
            if not isinstance(prefix, str) or canonical(prefix) != prefix or not prefix.startswith(f"https://{host}/") or not prefix.endswith("/"):
                raise ValueError(f"Invalid prefix for {host}: {prefix}")
        identity = entry.get("identity")
        if not isinstance(identity, dict) or not identity.get("tls_issuer"):
            raise ValueError(f"Contractor host needs a recorded identity: {host}")
        if registrable_domain(host) and not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", identity.get("registered", "")) and identity.get("nameservers")):
            raise ValueError(f"Contractor host needs its domain registration recorded: {host}")
        if "evidence_check" in entry and (entry["evidence_check"] != "browser_only" or not entry.get("evidence_check_reason")):
            raise ValueError(f"Unsupported evidence_check: {host}")
    for host, entry in quarantined.items():
        if url_host("https://" + host)[1] != host or not entry.get("reason") or not entry.get("since"):
            raise ValueError(f"Invalid quarantine entry: {host}")
    used = set()
    used_prefixes = set()
    for row in reg["sources"]:
        for kind, url in plate_urls(row):
            status = plate_host_status(url, reg)
            host = url_host(url)[1]
            used.add(host)
            if host in contractors:
                # Prefixes must be exactly what the registry URLs need: the API path up to the plate, or the form's directory.
                target = canonical(url.split("{CarID}")[0] if kind == "api" else url) or ""
                used_prefixes.add((host, target if kind == "api" else target[:target.rfind("/") + 1]))
            if status in ALLOWED or status in ("quarantined", "cooling_off"):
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

def validate_remote_registry(reg):
    if not isinstance(reg,dict) or not isinstance(reg.get("sources"),list) or not 22<=len(reg["sources"])<=1000:
        raise ValueError("invalid registry schema")
    rows=reg["sources"]
    if any(not isinstance(r,dict) or not isinstance(r.get("id"),str) or not re.fullmatch(r"[a-z0-9-]{1,80}",r["id"])
           or r.get("scope") not in ("county-baseline","local-candidate") or r.get("county") not in COUNTIES
           or not isinstance(r.get("web"),str) or not r["web"].startswith("https://")
           or not isinstance(r.get("web_alternatives",[]),list) for r in rows):
        raise ValueError("invalid registry source")
    if {r["county"] for r in rows}!=COUNTIES or len({r["id"] for r in rows})!=len(rows):
        raise ValueError("incomplete counties or duplicate source ID")
    for row in rows:
        api=row.get("api_template")
        if api and (not isinstance(api,str) or not (api.startswith("https://") or (api.startswith("http://") and row.get("api_use")=="blocked_plain_http"))
                    or "{CarID}" not in api or "{CarType}" not in api):
            raise ValueError("invalid API template")
    validate_remote_host_policy(reg)
    return reg
def registry_release(items,installed):
    release=latest_release(items)
    tag=release["tag_name"]
    if tag_tuple(tag)<max(tag_tuple(installed),tag_tuple(REGISTRY_MIN_TAG)):
        raise ValueError("published registry version rollback or unsupported old release")
    if not isinstance(release.get("assets"),list):
        raise ValueError("missing registry assets")
    matches=[a for a in release["assets"] if isinstance(a,dict) and a.get("name")==REGISTRY_ASSET]
    expected=f"{RELEASES}/download/{tag}/{REGISTRY_ASSET}"
    if len(matches)!=1 or matches[0].get("browser_download_url")!=expected or matches[0].get("state")!="uploaded":
        raise ValueError("missing or invalid registry asset")
    asset=matches[0]
    digest=asset.get("digest")
    if not isinstance(digest,str) or not re.fullmatch(r"sha256:[a-f0-9]{64}",digest) or type(asset.get("size")) is not int or not 0<asset["size"]<=MAX_REGISTRY:
        raise ValueError("invalid GitHub registry digest or size")
    return tag,asset
def registry_bytes(tag):
    # GitHub Contents API, at the same published tag; compare raw bytes to
    # the independently reported release asset digest. No redirect is followed.
    tag_tuple(tag)
    url=f"https://api.github.com/repos/{REPO}/contents/references/parking-sources.json?ref={tag}"
    req=urllib.request.Request(url,headers={"User-Agent":"TaiwanParkingSkillRegistry/1.0",
        "Accept":"application/vnd.github.raw+json","Cache-Control":"no-cache"})
    with urllib.request.build_opener(NoRedirect).open(req,timeout=12) as res:
        data=res.read(MAX_REGISTRY+1)
    if len(data)>MAX_REGISTRY: raise ValueError("registry too large")
    return data
def verify_registry_bytes(data,asset):
    import hashlib
    if len(data)!=asset["size"] or "sha256:"+hashlib.sha256(data).hexdigest()!=asset["digest"]:
        raise ValueError("registry size or SHA-256 mismatch")
    reg=json.loads(data.decode("utf-8"),object_pairs_hook=unique_object)
    return validate_remote_registry(reg)
def load_published_registry(expected_digest=None):
    tag,asset=registry_release(release_metadata(),installed_version())
    if expected_digest is not None and expected_digest!=asset["digest"]:
        raise ValueError("registry changed after preflight; restart source verification")
    reg=verify_registry_bytes(registry_bytes(tag),asset)
    info={"status":"registry_verified","registry_version":tag,"registry_digest":asset["digest"],
          "registry_source":f"https://github.com/{REPO}/blob/{tag}/references/parking-sources.json",
          "checked_at":datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")}
    return reg,info
def load_registry(expected_digest=None):
    # Fail closed before querying any vehicle. Print only public metadata to
    # stderr so existing stdout formats (source list, host checks) stay intact.
    import sys
    try:
        reg,info=load_published_registry(expected_digest)
    except Exception as e:
        print(json.dumps({"status":"registry_unavailable","reason":type(e).__name__,"release_url":RELEASES},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(13)
    print(json.dumps(info,ensure_ascii=False),file=sys.stderr)
    return reg

def registry_self_test():
    from unittest.mock import patch
    import copy, hashlib
    data=REG.read_bytes()
    def release(tag,raw,draft=False):
        return {"tag_name":tag,"draft":draft,"prerelease":True,"published_at":"2027-01-02T00:00:00Z",
                "assets":[{"name":REGISTRY_ASSET,"state":"uploaded","size":len(raw),
                "digest":"sha256:"+hashlib.sha256(raw).hexdigest(),
                "browser_download_url":f"{RELEASES}/download/{tag}/{REGISTRY_ASSET}"}]}
    def rejected(fn):
        try: fn()
        except (ValueError,RuntimeError,TimeoutError): pass
        else: raise AssertionError("invalid registry accepted")
    base=release("v0.6.0",data)
    original=verify_registry_bytes(data,base["assets"][0])
    assert original==load_packaged_registry()
    changed=copy.deepcopy(original)
    url=changed["sources"][0]["web"]
    assert plate_host_status(url,original)=="allowed_government"
    changed["plate_host_policy"]["quarantined_hosts"][url_host(url)[1]]={"reason":"offline test only","since":"2027-01-02"}
    raw=json.dumps(changed,ensure_ascii=False).encode("utf-8")
    newer=release("v0.6.1",raw)
    records=[base,newer,release("v9.0.0",data,draft=True)]
    with patch.dict(globals(),{"release_metadata":lambda:records,"registry_bytes":lambda tag: raw if tag=="v0.6.1" else data,"installed_version":lambda:"v0.6.0"}):
        reg,info=load_published_registry()
        assert info["registry_version"]=="v0.6.1"
        assert plate_host_status(url,reg)=="quarantined"
        assert plate_host_status(url,load_packaged_registry())=="allowed_government"
        assert load_published_registry(info["registry_digest"])[0]==reg
        rejected(lambda:load_published_registry(base["assets"][0]["digest"]))
    rejected(lambda:registry_release([base],"v0.6.1"))
    rejected(lambda:verify_registry_bytes(data+b" ",base["assets"][0]))
    for field,value in (("digest",None),("state","new"),("browser_download_url","https://example.com/registry")):
        invalid=copy.deepcopy(newer);invalid["assets"][0][field]=value
        rejected(lambda:registry_release([base,invalid],"v0.6.0"))
    invalid=copy.deepcopy(newer);invalid["assets"]=[]
    rejected(lambda:registry_release([base,invalid],"v0.6.0"))
    for corrupt in ({"sources":[]},dict(original,plate_host_policy=dict(original["plate_host_policy"],cooling_days=0))):
        raw_corrupt=json.dumps(corrupt).encode("utf-8")
        rejected(lambda:verify_registry_bytes(raw_corrupt,release("v0.6.1",raw_corrupt)["assets"][0]))
    with patch.dict(globals(),{"release_metadata":lambda: (_ for _ in ()).throw(TimeoutError())}),patch("sys.stderr"):
        try: load_registry()
        except SystemExit as e: assert e.code==13
        else: raise AssertionError("registry outage must fail closed")
    print("Offline published registry tests: PASS")

def probe(s):
    url=s["web"]
    row={"id":s["id"],"url":url,"classification":"unverified"}
    if urllib.parse.urlparse(url).scheme!="https": return {**row,"classification":"non_https"}
    try:
        # Do not automatically visit a different destination; inspect any redirect separately.
        opener=source_opener()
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
    p=argparse.ArgumentParser(); p.add_argument("--only",nargs="+"); p.add_argument("--api-docs",action="store_true",help="also probe HTTPS documentation without any plate"); p.add_argument("--check-version",action="store_true",help="plate-free release preflight"); p.add_argument("--version-self-test",action="store_true"); p.add_argument("--evidence",action="store_true",help="also check that evidence pages still name each contractor host"); p.add_argument("--list-allowed",action="store_true",help="print which registry URLs may receive a plate"); p.add_argument("--check-host",metavar="HOST_OR_URL",help="may a plate be sent to this host? never include a plate"); p.add_argument("--allowlist-self-test",action="store_true"); p.add_argument("--print-identity",action="store_true",help="maintainers: observed identity of each contractor host, to record in the registry"); p.add_argument("--registry-digest",help="expected public SHA-256 from this run's preflight"); p.add_argument("--maintainer-local",action="store_true",help="plate-free maintenance probes against repository checkout only"); p.add_argument("--registry-self-test",action="store_true"); args=p.parse_args()
    if args.maintainer_local and (args.list_allowed or args.check_host is not None or args.check_version or args.registry_digest):
        p.error("local registry cannot authorize plate queries")
    if args.registry_self_test: registry_self_test(); return
    if args.version_self_test: version_self_test(); return
    if args.allowlist_self_test: allowlist_self_test(); return
    if args.print_identity: print(json.dumps({h:observe_identity(h) for h in sorted(load_packaged_registry()["plate_host_policy"]["contractor_hosts"])},ensure_ascii=False,indent=2)); return
    if args.list_allowed: print(json.dumps(allowlist_report(load_registry(args.registry_digest)),ensure_ascii=False,indent=2)); return
    if args.check_host is not None:
        result=check_host(args.check_host,load_registry(args.registry_digest))
        print(json.dumps(result,ensure_ascii=False))
        raise SystemExit(0 if result["plate_allowed"] else 12)
    if args.check_version:
        result=check_version()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        raise SystemExit(0 if result["status"]=="current" else 10 if result["status"]=="update_required" else 11)
    reg=load_packaged_registry() if args.maintainer_local else load_registry(args.registry_digest); rows=reg["sources"]
    if args.only:
        unknown=set(args.only)-{r["id"] for r in rows}
        if unknown:p.error("unknown source IDs")
        rows=[r for r in rows if r["id"] in args.only]
    if args.api_docs:
        rows=rows+[{"id":r["id"]+":api-doc","web":r["api_documentation"]} for r in rows if r.get("api_documentation","").startswith("https:")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        result=list(ex.map(probe,rows))
        if args.evidence and not args.only:
            result+=list(ex.map(evidence_probe,sorted(reg["plate_host_policy"]["contractor_hosts"].items())))
            result+=list(ex.map(identity_probe,sorted(reg["plate_host_policy"]["contractor_hosts"].items())))
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
