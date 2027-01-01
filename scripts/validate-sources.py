#!/usr/bin/env python3
"""Plate-free HTTPS probes; never interpret HTTP status as fee-query success."""
import argparse, concurrent.futures, json, re, urllib.request, urllib.error, urllib.parse
from pathlib import Path
REG=Path(__file__).resolve().parents[1]/"references"/"parking-sources.json"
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
    p=argparse.ArgumentParser(); p.add_argument("--only",nargs="+"); p.add_argument("--api-docs",action="store_true",help="also probe HTTPS documentation without any plate"); args=p.parse_args()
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
