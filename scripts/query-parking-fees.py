#!/usr/bin/env python3
"""Explicitly selected, verified registry endpoints only; no persistent results."""
import argparse, getpass, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
REG=Path(__file__).resolve().parents[1]/"references"/"parking-sources.json"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
def norm(p):return p.strip().upper().replace("－","-")
def amount(v):return type(v) in (int,float) and 0<=v<1e12 and v==int(v)
def interpret(obj,plate,vehicle):
    if not isinstance(obj,dict) or obj.get("Status")!="SUCCESS" or "Result" not in obj:return {"status":"failed_or_unknown_response"}
    res=obj["Result"]
    if res is None:return {"status":"no_unpaid_reported","count":0,"amount":0}
    if not isinstance(res,dict) or not isinstance(res.get("CarID"),str) or norm(res["CarID"])!=plate or res.get("CarType")!=vehicle:return {"status":"response_mismatch"}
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
def query(s,plate,vehicle):
    template=s["api_template"]
    url=template.replace("{CarID}",urllib.parse.quote(plate,safe="")).replace("{CarType}",vehicle)
    if urllib.parse.urlparse(url).scheme!="https":return {"status":"unverified_protocol"}
    req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"ParkingFeeCheck/1.0"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=2) as response:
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
    # Direct CLI must stop before reading stdin when the version is not confirmed.
    import io, runpy
    from unittest.mock import patch
    source=next(s["id"] for s in json.loads(REG.read_text())["sources"] if s.get("api_format")=="TDX-V1" and s.get("api_use")!="blocked_plain_http")
    for status,code in [("update_required",10),("unverified",11)]:
        with patch.object(sys,"argv",["query-parking-fees.py","--sources",source]), patch.object(runpy,"run_path",return_value={"check_version":lambda:{"status":status}}), patch.object(sys,"stderr",io.StringIO()), patch.object(sys,"stdin") as stdin, patch.object(getpass,"getpass",side_effect=AssertionError("plate prompt reached")):
            stdin.isatty.side_effect=AssertionError("plate input reached")
            try: main()
            except SystemExit as exc: assert exc.code==code
            else: raise AssertionError("version gate did not block")
    print("Offline parser and mandatory version gate tests: PASS")
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--sources",nargs="+");p.add_argument("--vehicle",choices=["C","M","O"],default="C");p.add_argument("--self-test",action="store_true");args=p.parse_args()
    if args.self_test:self_test();return
    if not args.sources:p.error("select only endpoints verified in this run")
    registry={s["id"]:s for s in json.loads(REG.read_text())["sources"] if s.get("api_format")=="TDX-V1" and s.get("api_use")!="blocked_plain_http"}
    if set(args.sources)-registry.keys():p.error("unknown or unsupported API source")
    # Defense in depth: even direct CLI use checks the published version before reading a plate.
    import runpy
    result=runpy.run_path(str(Path(__file__).with_name("validate-sources.py")))["check_version"]()
    if result["status"]!="current":
        print(json.dumps({"status":"version_preflight_blocked","version_check":result},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(10 if result["status"]=="update_required" else 11)
    plate=norm(getpass.getpass("Authorized plate: ") if sys.stdin.isatty() else sys.stdin.readline())
    if not re.fullmatch(r"[A-Z0-9\u3400-\u9fff-]{2,16}",plate):p.error("invalid plate format")
    for i,id in enumerate(dict.fromkeys(args.sources)):
        if i:time.sleep(1.1)
        result=query(registry[id],plate,args.vehicle)
        print(json.dumps({"id":id,**result},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
