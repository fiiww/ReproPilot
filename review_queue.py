"""Local reimport review queue. The only writes are in the local SQLite file."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime

import investigation as inv

DB = Path(__file__).parent / "runs" / "operations.sqlite"
CLOSED = {"已撤销重复申请", "已驳回申请"}
PENDING = "待审核"
HOLD = "暂停待核实"


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def signature(report):
    return encode({k: report[k] for k in ("case","source","rows","issues","evidence","stock")})


def proposal(report):
    return "暂停补导，交负责人核实" if report["issues"] else "撤销本机重复补导申请"


@contextmanager
def connection(path):
    path.parent.mkdir(exist_ok=True, parents=True)
    db=sqlite3.connect(path)
    db.row_factory=sqlite3.Row
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS tickets(
                id INTEGER PRIMARY KEY, identity TEXT UNIQUE, live INTEGER,
                state TEXT, revision INTEGER, report TEXT, history TEXT)""")
            yield db
    finally:
        db.close()


def event(action, note=""):
    return dict(time=datetime.now().isoformat(timespec="seconds"), action=action, note=note)


def create(report,live,path=DB):
    if report.get("preview"): raise ValueError("单步评测不能用于审核")
    from order_tools import Archive,ArtFlow
    if report["source"]!=(ArtFlow if live else Archive).label:
        raise ValueError("来源已改变，请重新调查。")
    c=report["case"]
    identity=encode([bool(live),c["batch"],c["channel"],c["ref"]])
    with connection(path) as db:
        db.execute("""INSERT INTO tickets(identity,live,state,revision,report,history)
            VALUES(?,?,?,1,?,?) ON CONFLICT(identity) DO NOTHING""",
            (identity,int(live),PENDING,encode(report),encode([event("创建本机申请",proposal(report))])))
        row=db.execute("SELECT * FROM tickets WHERE identity=?",(identity,)).fetchone()
        if json.loads(row["report"])["case"]!=c:
            raise ValueError(f"该订单已有申请 #{row['id']}，提报信息不同。请先查看原申请，未覆盖原记录。")
        return row["id"]


def tickets(path=DB, key=None):
    with connection(path) as db:
        rows=db.execute("SELECT * FROM tickets ORDER BY id DESC" if key is None else
                        "SELECT * FROM tickets WHERE id=?",() if key is None else (key,))
        return [dict(dict(r),report=json.loads(r["report"]),history=json.loads(r["history"])) for r in rows]


def decide(key,revision,operation,note="",path=DB,query=inv.run):
    row=tickets(path,key)[0]
    if row["revision"]!=revision or row["state"] in CLOSED:
        raise ValueError("申请已更新或结案，请刷新。")
    if operation not in ("approve","reject","refresh"):
        raise ValueError("未知操作")
    note=note.strip()
    if operation=="reject" and not note:
        raise ValueError("驳回时请记录原因。")
    old=row["report"]
    report=old
    state="已驳回申请"
    action=state
    history=row["history"]
    if operation!="reject":
        report=query(old["case"],bool(row["live"]))
        if report["source"]!=old["source"] or report["case"]!=old["case"]:
            raise ValueError("核查对象改变，停止处理。")
        if old.get("trace",{}).get("calls"):
            history.append(dict(event("此前调查轨迹"),trace=old["trace"]))
        if old.get("routing"):
            history.append(dict(event("此前的模型建议",old["routing"]["note"]),routing=old["routing"]))
        if signature(report)!=signature(old):
            state=PENDING
            action="证据变化，原决定未执行，请重新审核"
            history.append(dict(event("变更前证据"),report=old))
        elif operation=="refresh":
            state=row["state"]
            action="复查一致"
        elif report["issues"]:
            state=HOLD
            action="已暂停，仍需人工核实"
        else:
            state="已撤销重复申请"
            action=state
    history.append(event(action,note[:300]))
    with connection(path) as db:
        updated=db.execute("""UPDATE tickets SET state=?,revision=revision+1,report=?,history=?
                            WHERE id=? AND revision=?""",(state,encode(report),encode(history),key,revision))
        if updated.rowcount!=1:
            raise ValueError("其他窗口已处理，请刷新。")
    saved=tickets(path,key)[0]
    if saved["revision"]!=revision+1 or saved["state"]!=state:
        raise ValueError("状态已再次更新，请刷新。")
    return saved


def describe(ticket):
    r=ticket["report"]
    lines=[f"本机补导申请 #{ticket['id']} · {ticket['state']} · 第 {ticket['revision']} 版"]
    if ticket["state"] not in CLOSED:
        lines.append("建议："+proposal(r))
    lines.extend(["仅处置本机申请，不会在 ArtFlow 补单、退款或修改库存。", "",inv.render(r),"","处理记录"])
    lines.extend(f"{e['time']}　{e['action']}　{e['note']}" for e in ticket["history"])
    return "\n".join(lines)


def export(ticket):
    folder=inv.save(ticket["report"])
    (folder/"申请记录.json").write_text(encode(ticket),encoding="utf8")
    (folder/"处置交接.txt").write_text(describe(ticket),encoding="utf8")
    return folder
