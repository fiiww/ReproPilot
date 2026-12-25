"""Run the ArtFlow lost-response acceptance scenario against local teaching data."""
import hashlib
from incident import BASE,compile_plan
import json
import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path
from tempfile import mkdtemp

ROOT=Path(__file__).resolve().parent
UI=ROOT.parent/"mall/mall-portal/src/main/resources/static/art/studio.html"
def connect():
    sys.path.insert(0,str(ROOT/"runs/dbdeps"))
    import pymysql
    config=ROOT.parent/".runtime/mall-dev.env"
    settings=dict(line.split("=",1) for line in config.read_text(encoding="utf-8-sig").splitlines()
                  if line.startswith(("MYSQL_USER=","MYSQL_PASSWORD=","MYSQL_DATABASE=")))
    return pymysql.connect(host="127.0.0.1",port=13306,user=settings["MYSQL_USER"],
        password=settings["MYSQL_PASSWORD"],database=settings["MYSQL_DATABASE"],
        connect_timeout=5,read_timeout=5,autocommit=True)


def ledger(db,batch,ref):
    with db.cursor() as c:
        c.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        try:
            c.execute("""SELECT l.pool_id,l.reserved,p.held_boxes,p.held_minutes,
                (SELECT COALESCE(SUM(delta),0) FROM flow_log WHERE batch_id=l.batch_id),
                (SELECT COALESCE(SUM(qty),0) FROM studio_booking WHERE active AND batch_id=l.batch_id),
                (SELECT COUNT(*) FROM flow_link WHERE pool_id=l.pool_id)
                FROM flow_link l JOIN flow_pool p ON p.id=l.pool_id WHERE l.batch_id=%s""",(batch,))
            row=c.fetchone()
            if not row: raise ValueError("missing batch")
            c.execute("SELECT id,channel,qty,ref=%s FROM flow_order WHERE batch_id=%s ORDER BY id",(ref,batch))
            return dict(pool=row[0],values=list(map(int,row[1:])),orders=[list(x) for x in c.fetchall()])
        finally:
            db.rollback()


def check(i,ui,db,initial,first_id,plan=None,known_ids=None):
    plan=compile_plan(BASE) if plan is None else plan
    step=plan[i-1] if i else dict(total=0,orders=[])
    n=step["total"]
    expected=[[channel,qty,1] for channel,qty in step["orders"]]
    if (ui["batch"],ui["ref"],db["pool"])!=initial:
        return "测试对象发生变化"
    if i:
        receipt=ui["receipt"]
        if not receipt or receipt["dropped"]!=step["drop"] or receipt["status"]!=step["status"]:
            return "请求未按预期受理或拒绝"
    if [o[1:] for o in db["orders"]]!=expected:
        return "渠道、单号、数量或订单总数不符"
    if i>1 and db["orders"][0][0]!=first_id:
        return "重放后原订单 ID 改变"
    if known_ids is not None:
        for oid,channel,_,_ in db["orders"]:
            if known_ids.get(channel,oid)!=oid:
                return "已存在的渠道订单 ID 改变"
    if db["values"]!=[n,n,n*15,n,n,1]:
        return "本团预占、包装盒、工时、流水、有效预订或共享团数不符"
    if [ui["rows"],ui["boxes"],ui["minutes"]]!=[len(expected),10-n,120-n*15]:
        return "刷新后的页面与数据库不符"
    return ""


def run(events=None, *, demo_fault=False, proposal=None, lost_first=False):
    from diagnose import differences,diagnosis
    events=[list(e) for e in BASE] if events is None else events
    plan=compile_plan(events)
    if proposal is not None:
        from planner import validate,recover
        if events!=proposal["events"]: raise ValueError("计划已改变")
        validate(proposal["goal"],events)
    if lost_first and (proposal is None or demo_fault or events[0][2]):
        raise ValueError("计划外丢回执需使用首步正常的目标计划")
    known_ids={}
    digest=hashlib.sha256(UI.read_bytes()).hexdigest()
    root=ROOT/"runs"
    root.mkdir(exist_ok=True)
    folder=Path(mkdtemp(dir=root,prefix="artflow-live-"))
    env={k:os.environ[k] for k in ("PATH","SystemRoot","SystemDrive","ProgramData","TEMP","TMP","USERPROFILE","LOCALAPPDATA",
         "REPRO_BROWSER","REPRO_PW","PLAYWRIGHT_BROWSERS_PATH") if k in os.environ}
    if (root/"browsers").exists(): env.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(root/"browsers"))
    if not (ROOT/"node_modules/playwright").exists():
        pw=next(ROOT.parent.glob("outputs/opensource_selection_*/sources/interview-guide/frontend/node_modules/.pnpm/node_modules/playwright"),None)
        if pw: env.setdefault("REPRO_PW",str(pw))
    steps=[]
    report=dict(injected=demo_fault,events=events,page=digest,steps=steps,result="无法判定")
    if proposal is not None:
        report["planner"]=dict(covered=validate(proposal["goal"],events),tokens=int(proposal["tokens"]),
                              lost_first=lost_first,tools=[])
    db=proc=None
    try:
        db=connect()
        with db.cursor() as c:
            for table in ("flow_order","flow_log","flow_pool","flow_link","studio_booking"):
                c.execute("SELECT 1 FROM "+table+" LIMIT 0")
        proc=subprocess.Popen(["node",str(ROOT/"live_flow.cjs"),digest,json.dumps(events),"display" if demo_fault else "lost" if lost_first else "none"],cwd=folder,env=env,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf8")
        inbox=queue.Queue()
        def read():
            for line in proc.stdout: inbox.put(line)
            inbox.put(None)
        threading.Thread(target=read,daemon=True).start()
        first_id=None
        for i,name in enumerate(["创建空团"]+[e["name"] for e in plan]):
            if i: print("next",file=proc.stdin,flush=True)
            line=inbox.get(timeout=55)
            if not line: raise RuntimeError("browser stopped")
            ui=json.loads(line)
            if not re.fullmatch(r"RP[0-9a-f]{8}",ui["ref"]): raise ValueError("unexpected ref")
            snapshot=ledger(db,ui["batch"],ui["ref"])
            if not i: initial=(ui["batch"],ui["ref"],snapshot["pool"])
            effective=plan
            unexpected=bool(i and proposal and ui.get("receipt",{}).get("dropped") and not plan[i-1]["drop"])
            if unexpected:
                effective=list(plan)
                effective[i-1]=dict(plan[i-1],drop=True)
            reason=check(i,ui,snapshot,initial,first_id,effective,known_ids)
            target=plan[i-1] if i else dict(total=0,orders=[])
            diff=differences(ui,snapshot,target)
            reason=reason or ("读取结果偏离预期" if diff else "")
            steps.append(dict(name=name,ui=ui,db=snapshot,reason=reason,diff=diff))
            print(i,name,ui,snapshot,reason,flush=True)
            if reason:
                report.update(result="核对失败",reason=reason,failed_at=i)
                report["diagnosis"]=diagnosis(diff,None)
                print("recheck",file=proc.stdin,flush=True)
                again=json.loads(inbox.get(timeout=30))
                db2=ledger(db,ui["batch"],ui["ref"])
                if (again["batch"],again["ref"],db2["pool"])==initial:
                    second=differences(again,db2,target)
                    report["recheck"]=dict(ui=again,db=db2,diff=second)
                    report["diagnosis"]=diagnosis(diff,second)
                break
            if unexpected:
                audit=report["planner"]
                audit["interrupted_at"]=i
                def read_db():
                    fresh=ledger(db,ui["batch"],ui["ref"])
                    audit["ledger"]=fresh
                    return fresh==snapshot
                def read_page():
                    print("probe",file=proc.stdin,flush=True)
                    fresh=json.loads(inbox.get(timeout=30))
                    audit["refresh"]=fresh
                    return fresh==ui
                resumed=recover(dict(step=i,channel=events[i-1][0],qty=events[i-1][1],
                                     rows=ui["rows"],remaining=ui["view"]),
                                dict(ledger=read_db,refresh=read_page),audit["tools"])
                audit["resumed"]=resumed
                if not resumed:
                    report["reason"]="回执丢失后证据不足，已停止"
                    break
            known_ids.update({o[1]:o[0] for o in snapshot["orders"]})
            if i==1: first_id=snapshot["orders"][0][0]
        else:
            report["result"]="通过"
    except Exception as exc:
        report["error"]=type(exc).__name__
        report.setdefault("reason",report["error"])
    finally:
        if proc:
            try:
                proc.stdin.close()
                proc.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()
            proc.stdout.close()
        if db: db.close()
        (folder/"plan.json").write_text(json.dumps(events),encoding="utf8")
        (folder/"trace.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    from live_report import render
    render(folder)
    print(report["result"],report.get("reason",""),folder)
    return report,folder


if __name__=="__main__":
    r,_=run()
    raise SystemExit({"通过":0,"核对失败":1,"无法判定":2}[r["result"]])
