"""Three synthetic questions. Run explicitly with --paid. Never send live rows."""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp
from time import monotonic

import investigation as inv
import model_client
import review_queue as queue

TEXT="帮忙看下第十九团的，线上店铺那笔 RP9ac80beb，我填的是三件，点完导入就没反应了。"
STOCK="第17团网店单号 RP6f06a4e8 2件，余量不对，帮我调查"


def experiment(send,root):
    calls=[]
    def request(prompt,data):
        if len(calls)>=3: raise RuntimeError("budget")
        record={"step":len(calls)+1,"status":"pending"}
        calls.append(record)
        flush()
        start=monotonic()
        try:
            result,tokens=send(prompt,data)
            record.update(tokens=tokens,status="response")
            return result,tokens
        except Exception as exc:
            record.update(status=type(exc).__name__,code=getattr(exc,"code",None))
            raise
        finally:
            record["seconds"]=round(monotonic()-start,3)
            flush()

    report=dict(model=os.getenv("DEEPSEEK_MODEL","deepseek-flash"),time=datetime.now().isoformat(),calls=calls,
                rule_fields=sorted(inv.extract(TEXT)),results=[])
    def flush():
        (root/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    target=inv.extract(inv.EXAMPLES[0])
    target.pop("receipt",None)  # The archived extraction task scores identity fields only.
    draft,_=inv.propose(TEXT,ask=request)
    case,q=inv.update({},draft)
    correct=case==target and q is None
    report["results"].append(dict(task="extract",passed=correct,fields=sorted(case)))
    flush()
    # Never execute an unverified model draft. Independent fixed scenarios follow.
    for c,expected in [(target,"request_source"),(inv.extract(STOCK),"check_stock")]:
        before=inv.preflight(c)
        after=inv.followup(before,False,request)
        route=after["routing"]["action"]
        path=root/"review.sqlite"
        verified=inv.run(after["case"]) if after.get("preview") else after
        ticket=queue.create(verified,False,path)
        saved=queue.decide(ticket,1,"approve",path=path)
        ok=route==expected and saved["state"]==queue.HOLD
        if expected=="check_stock":
            ok=ok and after["stock"] is not None and any("页面与接口" in s for s in after["issues"])
        report["results"].append(dict(task=expected,selected=route,passed=ok,
                before=before["actions"],after=after["actions"],verdict=saved["state"],issues=after["issues"]))
        flush()
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--paid",action="store_true",required=True,help="authorize up to 3 billed requests on teaching inputs")
    parser.parse_args()
    if not model_client.configured_key(): parser.error("未配置模型")
    base=Path(__file__).parent/"runs"
    base.mkdir(exist_ok=True)
    root=Path(mkdtemp(dir=base,prefix="routing-"))
    print(root,flush=True)
    try:
        data=experiment(model_client.ask,root)
    except Exception as exc:
        print(type(exc).__name__,getattr(exc,"code",None),"stopped; no retry")
        raise SystemExit(2)
    print(json.dumps(data,ensure_ascii=False))
    raise SystemExit(0 if all(r["passed"] for r in data["results"]) else 1)
