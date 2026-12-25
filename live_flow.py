"""Run the ArtFlow lost-response acceptance scenario against local teaching data."""
import hashlib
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
NAMES=["创建空团","网店导入两件，丢弃回执","确认入账后测试同号重放","同号改为三件，应拒绝","直播间同号一件，应独立受理"]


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


def check(i,ui,db,initial,first_id):
    n=[0,2,2,2,3][i]
    expected=[] if not i else [["shop",2,1]]
    if i==4: expected.append(["live",1,1])
    if (ui["batch"],ui["ref"],db["pool"])!=initial:
        return "测试对象发生变化"
    if i:
        receipt=ui["receipt"]
        if not receipt or receipt["dropped"]!=(i==1) or receipt["status"]!=(409 if i==3 else 200):
            return "请求未按预期受理或拒绝"
    if [o[1:] for o in db["orders"]]!=expected:
        return "渠道、单号、数量或订单总数不符"
    if i>1 and db["orders"][0][0]!=first_id:
        return "重放后原订单 ID 改变"
    if db["values"]!=[n,n,n*15,n,n,1]:
        return "本团预占、包装盒、工时、流水、有效预订或共享团数不符"
    if [ui["rows"],ui["boxes"],ui["minutes"]]!=[len(expected),10-n,120-n*15]:
        return "刷新后的页面与数据库不符"
    return ""


def run():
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
    report=dict(page=digest,steps=steps,result="无法判定")
    db=proc=None
    try:
        db=connect()
        with db.cursor() as c:
            for table in ("flow_order","flow_log","flow_pool","flow_link","studio_booking"):
                c.execute("SELECT 1 FROM "+table+" LIMIT 0")
        proc=subprocess.Popen(["node",str(ROOT/"live_flow.cjs"),digest],cwd=folder,env=env,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf8")
        inbox=queue.Queue()
        def read():
            for line in proc.stdout: inbox.put(line)
            inbox.put(None)
        threading.Thread(target=read,daemon=True).start()
        first_id=None
        for i,name in enumerate(NAMES):
            if i: print("next",file=proc.stdin,flush=True)
            line=inbox.get(timeout=55)
            if not line: raise RuntimeError("browser stopped")
            ui=json.loads(line)
            if not re.fullmatch(r"RP[0-9a-f]{8}",ui["ref"]): raise ValueError("unexpected ref")
            snapshot=ledger(db,ui["batch"],ui["ref"])
            if not i: initial=(ui["batch"],ui["ref"],snapshot["pool"])
            reason=check(i,ui,snapshot,initial,first_id)
            steps.append(dict(name=name,ui=ui,db=snapshot,reason=reason))
            print(i,name,ui,snapshot,reason,flush=True)
            if reason:
                report.update(result="核对失败",reason=reason)
                break
            if i==1: first_id=snapshot["orders"][0][0]
        else:
            report["result"]="通过"
    except Exception as exc:
        report["reason"]=type(exc).__name__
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
        (folder/"trace.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    from live_report import render
    render(folder)
    print(report["result"],report.get("reason",""),folder)
    return report,folder


if __name__=="__main__":
    r,_=run()
    raise SystemExit({"通过":0,"核对失败":1,"无法判定":2}[r["result"]])
