"""Bounded evidence collection. No model call while a database snapshot is open."""
from dataclasses import asdict, is_dataclass
from time import monotonic

from order_tools import CHANNELS, tools

LABELS = {"orders":"查询订单", "movement":"核对单笔预占与释放", "booking":"复核单笔有效预订",
          "stock":"核对本团预订、流水和共享包装盒", "receipts":"查导入回执",
          "recheck":"比对第二次页面与接口记录"}
ENDED = {"EXPIRED","REFUNDED","CANCELLED","RETURNED"}
PROMPT = """你是只读订单调查员。只返回 JSON {"action":"本轮允许的工具名"}。
每次只选一步。页面与接口冲突优先 recheck，其次件数争议优先 receipts，
其次余量疑点优先 stock，其次导入回执问题优先 receipts。终止订单先 movement 再 booking。
仅依据给出的脱敏标记，不要提供参数，不得写入。"""


def matched(c, obs):
    return [r for r in obs["orders"] if r[1]==CHANNELS[c["channel"]]]


def options(t,c,obs):
    if "orders" not in obs:
        return {"orders":"先确认商家、渠道及订单归属"}
    rows=matched(c,obs)
    if len(rows)!=1 or rows[0][3]!=c["batch"]:
        return {}
    _,_,qty,_,state=rows[0]
    pending={}
    if hasattr(t,"receipts") and (c.get("receipt") or qty!=c["qty"]):
        pending["receipts"]="查明导入请求是否被受理或拒绝"
    if state in ENDED or c.get("stock") or c.get("balance_question"):
        if hasattr(t,"movement"):
            pending["movement"]="确认这笔订单实际占用的资源"
        pending["stock"]="核对整个共享池，不能仅凭单笔数量推断"
    if "movement" in obs and hasattr(t,"booking"):
        pending["booking"]="将流水净占用与独立的有效预订相互核对"
    s=obs.get("stock")
    if s and s.page is not None and s.page!=s.api and hasattr(t,"recheck"):
        pending["recheck"]="页面和接口不一致，核对复测记录"
        if hasattr(t,"receipts"):
            pending.setdefault("receipts","核对页面差异前是否存在重复请求")
    if "receipts" in obs and any(lost for _,_,lost in obs["receipts"]):
        pending["stock"]="曾丢失回执，追加核查资源占用"
    return {k:v for k,v in pending.items() if k not in obs}


def observe(t,c,obs,name):
    batch=c["batch"]
    if name=="orders": return t.orders(batch,c["ref"])
    if name=="stock": return t.stock(batch)
    if name=="recheck": return t.recheck(batch)
    if name=="receipts": return t.receipts(batch,c["channel"])
    oid=matched(c,obs)[0][0]
    if name=="booking": return t.booking(batch,oid)
    if name=="movement": return t.movement(batch,oid)
    raise ValueError("未授权工具")


def signals(c,obs,allowed):
    row=matched(c,obs)[0]
    stock=obs.get("stock")
    flags=dict(allowed=list(allowed),completed=list(obs),quantity_conflict=row[2]!=c["qty"],
                ended=row[4] in ENDED,receipt_question=bool(c.get("receipt")),
                balance_question=bool(c.get("stock") or c.get("balance_question")),
                lost=any(x[2] for x in obs.get("receipts",[])),
                display_conflict=bool(stock and stock.page is not None and stock.api!=stock.page))


    if "movement" in obs:
        held,released=obs["movement"]
        flags["net_held"]=held>released
    return flags


class NeedDecision(Exception):
    pass


class EvidenceChanged(ValueError):
    pass


def collect(t,c,obs,steps,advisor,notify):
    """Continue from read-only observations revalidated in the current snapshot."""
    while True:
        allowed=options(t,c,obs)
        if not allowed: return
        if len(steps)>=len(LABELS):
            raise ValueError("调查超过工具上限，停止并转人工")
        name=next(iter(allowed))
        origin="forced" if len(allowed)==1 else "rule"
        if len(allowed)>1 and advisor:
            info=signals(c,obs,allowed)
            if not advisor.get("answer") and not advisor["blocked"] and len(advisor["calls"])<2:
                raise NeedDecision(info)
            answer=advisor.pop("answer",None)
            if answer and answer in allowed:
                name,origin=answer,"model"
            else:
                origin="fallback"
        if notify: notify(LABELS[name])
        started=monotonic()
        obs[name]=observe(t,c,obs,name)
        steps.append(dict(tool=name,allowed=list(allowed),reason=allowed[name],origin=origin,
                          seconds=round(monotonic()-started,4)))


def gather(c,live=False,ask=None,notify=None,open_tools=tools):
    obs,steps,calls={},[],[]
    advisor={"calls":calls,"blocked":False} if ask else None
    verified=0
    while True:
        try:
            with open_tools(live) as t:
                if obs and live:
                    # Do not combine old SQL results with a fresh snapshot after model latency.
                    again={}
                    for name,old in obs.items():
                        again[name]=observe(t,c,again,name)
                        verified+=1
                        if again[name]!=old:
                            raise EvidenceChanged("调查期间订单或库存发生变化，已停止，请重新核查。")
                collect(t,c,obs,steps,advisor,notify)
                return t.label,obs,steps,calls,verified
        except NeedDecision as pending:
            info=pending.args[0]
        if notify: notify("模型选择下一项只读核查")
        call=dict(inputs=info,status="unknown",tokens=None)
        calls.append(call)
        started=monotonic()
        try:
            reply,cost=ask(PROMPT,info)
            call["tokens"]=cost
            if type(reply)!=dict or set(reply)!={"action"} or reply["action"] not in info["allowed"]:
                call["status"]="invalid"
                advisor["blocked"]=True
            else:
                advisor["answer"]=reply["action"]
                call.update(status="ok",action=reply["action"])
        except Exception:
            advisor["blocked"]=True
        call["seconds"]=round(monotonic()-started,3)


def trace(obs,steps,calls,verified):
    return dict(steps=steps,calls=calls,revalidated=verified,
                observations={k:asdict(v) if is_dataclass(v) else v for k,v in obs.items()})
