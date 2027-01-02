#!/usr/bin/env python3
"""Explicitly selected, verified registry endpoints only; no persistent results."""
import argparse, getpass, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
REG=Path(__file__).resolve().parents[1]/"references"/"parking-sources.json"
VS=None
def vs():
    """Shared allowlist, TLS and version helpers live in validate-sources.py."""
    global VS
    if VS is None:
        import runpy;VS=runpy.run_path(str(Path(__file__).with_name("validate-sources.py")))
    return VS
def same_plate(a,b):return a.replace("-","")==b.replace("-","")
def norm(p):return p.strip().upper().replace("－","-")
def amount(v):return type(v) in (int,float) and 0<=v<1e12 and v==int(v)
def interpret(obj,plate,vehicle):
    if not isinstance(obj,dict) or obj.get("Status")!="SUCCESS" or "Result" not in obj:return {"status":"failed_or_unknown_response"}
    res=obj["Result"]
    if res is None:return {"status":"no_unpaid_reported","count":0,"amount":0}
    if not isinstance(res,dict) or not isinstance(res.get("CarID"),str) or not same_plate(norm(res["CarID"]),plate) or res.get("CarType")!=vehicle:return {"status":"response_mismatch"}
    bills=res.get("Bills"); reminders=res.get("Reminders"); total=res.get("TotalAmount"); count=res.get("TotalCount")
    if not isinstance(bills,list) or not isinstance(reminders,list) or not amount(total) or type(count)!=int or count!=len(bills)+len(reminders):
        return {"status":"partial_or_schema_error"}
    entries=[]; ids=set(); nested_ids=set(); bill_ids=set()
    for kind,items,no,due in [("bill",bills,"BillNo","PayLimitDate"),("reminder",reminders,"ReminderNo","ReminderLimitDate")]:
        for item in items:
            if not isinstance(item,dict) or not isinstance(item.get(no),str) or not item[no].strip() or not amount(item.get("PayAmount")):
                return {"status":"partial_or_schema_error"}
            k=(kind,item[no],item.get("ParkingDate") if kind=="bill" else None)
            if k in ids:return {"status":"duplicate_requires_review"}
            ids.add(k)
            if kind=="bill":bill_ids.add((item[no],item.get("ParkingDate")))
            else:
                children=item.get("Bills")
                if not isinstance(children,list):return {"status":"partial_or_schema_error"}
                for child in children:
                    if not isinstance(child,dict) or not isinstance(child.get("BillNo"),str):return {"status":"partial_or_schema_error"}
                    childkey=(child["BillNo"],child.get("ParkingDate"))
                    if childkey in nested_ids:return {"status":"duplicate_requires_review"}
                    nested_ids.add(childkey)
            entries.append({"type":kind,"id":item[no],"parking_date":item.get("ParkingDate"),"due":item.get(due),"amount":int(item["PayAmount"]),"bill_status":item.get("BillStatus"),"extra_charge":item.get("ExtraCharge"),"is_prosecuted":item.get("IsProsecuted")})
    if bill_ids & nested_ids or sum(e["amount"] for e in entries)!=total:return {"status":"totals_or_overlap_requires_review"}
    return {"status":"unpaid_reported" if count else "no_unpaid_reported","amount":int(total),"count":count,"entries":entries,"update_time":res.get("UpdateTime"),"authority":res.get("AuthorityCode")}
def query(s,plate,vehicle,reg):
    template=s["api_template"]
    # Hard gate: the plate goes only to an allowlisted registry host. No override flag exists.
    gate=vs()["plate_host_status"](template,reg)
    if gate not in vs()["ALLOWED"]:return {"status":"host_refused","host_policy":gate}
    url=template.replace("{CarID}",urllib.parse.quote(plate,safe="")).replace("{CarType}",vehicle)
    if urllib.parse.urlparse(url).scheme!="https":return {"status":"unverified_protocol"}
    req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"ParkingFeeCheck/1.0"})
    try:
        with vs()["source_opener"]().open(req,timeout=5) as response:
            data=response.read(2_000_001)
            if len(data)>2_000_000:return {"status":"unexpected_response_size"}
            return interpret(json.loads(data),plate,vehicle)
    except urllib.error.HTTPError as e:return {"status":"http_error","http":e.code,"retry_after":e.headers.get("Retry-After")}
    except Exception as e:return {"status":"network_or_schema_error","error_type":type(e).__name__}
def self_test():
    p="TEST-0000"; v="C"
    assert interpret({"Status":"SUCCESS","Result":None},p,v)["status"]=="no_unpaid_reported"
    for x in [None,{},{"Status":"ERROR","Result":None},{"Status":"SUCCESS"}]:assert interpret(x,p,v)["status"]!="no_unpaid_reported"
    bill={"BillNo":"X","ParkingDate":"2027-01-01","PayAmount":40}
    result={"CarID":p,"CarType":v,"TotalAmount":40,"TotalCount":1,"Bills":[bill],"Reminders":[]}
    response={"Status":"SUCCESS","Result":result}
    assert interpret(response,p,v)["amount"]==40
    result["TotalAmount"]=0
    assert interpret(response,p,v)["status"]=="totals_or_overlap_requires_review"
    result.update(TotalAmount=90,TotalCount=2,Reminders=[{"ReminderNo":"R","PayAmount":50,"Bills":[bill]}])
    assert interpret(response,p,v)["status"]=="totals_or_overlap_requires_review"
    result.update(TotalAmount=50,TotalCount=1,Bills=[])
    assert interpret(response,p,v)["amount"]==50
    assert interpret(response,"OTHER-000",v)["status"]=="response_mismatch"
    assert interpret(response,"TEST0000",v)["amount"]==50
    # The host gate must refuse before any request is built, whatever the registry says about api_use.
    from unittest.mock import patch
    reg={"plate_host_policy":{"contractor_hosts":{},"quarantined_hosts":{"q.example.com.tw":{}}},"sources":[
        {"id":"q","web":"https://p.city.gov.tw/","api_template":"https://q.example.com.tw/{CarID}/{CarType}"},
        {"id":"n","web":"https://p.city.gov.tw/","api_template":"https://n.example.com.tw/{CarID}/{CarType}"},
        {"id":"h","web":"https://p.city.gov.tw/","api_template":"http://api.city.gov.tw/{CarID}/{CarType}"}]}
    with patch.object(urllib.request,"build_opener",side_effect=AssertionError("network reached")):
        for s,want in zip(reg["sources"],["quarantined","not_allowlisted","blocked_plain_http"]):
            got=query(s,p,v,reg)
            assert got=={"status":"host_refused","host_policy":want},got
    real=json.loads(REG.read_text(encoding="utf-8"))
    for s in real["sources"]:
        if s.get("api_template") and vs()["plate_host_status"](s["api_template"],real) not in vs()["ALLOWED"]:
            with patch.object(urllib.request,"build_opener",side_effect=AssertionError("network reached")):
                assert query(s,p,v,real)["status"]=="host_refused"
    # A registry failure must stop before reading a private plate or sending a request.
    def unavailable(*args): raise SystemExit(13)
    with patch.dict(vs(),{"load_registry":unavailable}), patch.object(sys,"argv",["query","--sources","tpe"]), patch.object(sys.stdin,"isatty",side_effect=AssertionError("plate read")), patch.object(getpass,"getpass",side_effect=AssertionError("plate read")):
        try: main()
        except SystemExit as e: assert e.code==13
        else: raise AssertionError("registry failure did not stop query")
    print("Offline parser and host gate tests: PASS")
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--sources",nargs="+");p.add_argument("--vehicle",choices=["C","M","O"],default="C");p.add_argument("--self-test",action="store_true");p.add_argument("--registry-digest",help="expected public SHA-256 from this run\u0027s preflight");args=p.parse_args()
    if args.self_test:self_test();return
    if not args.sources:p.error("select only endpoints verified in this run")
    reg=vs()["load_registry"](args.registry_digest)
    registry={s["id"]:s for s in reg["sources"] if s.get("api_format")=="TDX-V1" and s.get("api_use")!="blocked_plain_http"}
    if set(args.sources)-registry.keys():p.error("unknown or unsupported API source")
    refused={i:vs()["plate_host_status"](registry[i]["api_template"],reg) for i in args.sources}
    refused={i:st for i,st in refused.items() if st not in vs()["ALLOWED"]}
    if refused:
        print(json.dumps({"status":"host_refused","sources":refused},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(12)
    # Version check is a notice, not a gate: a skill version update is a notice only; central registry verification is separate.
    notice=vs()["check_version"]()
    if notice["status"]!="current":print(json.dumps({"status":"version_notice","version_check":notice},ensure_ascii=False),file=sys.stderr)
    plate=norm(getpass.getpass("Authorized plate: ") if sys.stdin.isatty() else sys.stdin.readline())
    if not re.fullmatch(r"[A-Z0-9\u3400-\u9fff-]{2,16}",plate):p.error("invalid plate format")
    for i,id in enumerate(dict.fromkeys(args.sources)):
        if i:time.sleep(1.1)
        result=query(registry[id],plate,args.vehicle,reg)
        print(json.dumps({"id":id,**result},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
