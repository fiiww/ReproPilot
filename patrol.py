"""Current backlog, not orders created today. Unit of work: pool, batch or order."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from order_tools import CHANNELS
import investigation

LEVELS=("立即核查","优先处理","常规待办")
CHANNEL={v:k for k,v in CHANNELS.items()}
SCOPE="当前积压及当日到期事项，按数据源时间。未核验外部支付和物流。"


@dataclass(frozen=True)
class Item:
    level:int
    kind:str
    target:str
    title:str
    evidence:str
    action:str
    ids:tuple
    due:datetime|None=None


def scan(s):
    results=[]
    orders=defaultdict(list)
    counts=Counter((o.channel,o.ref) for o in s.rows)
    for o in s.rows: orders[o.batch].append(o)
    def inconsistent(o):
        net=o.held-o.released
        outstanding=o.state in ("DEPOSIT","BALANCE","PAID","MAKING","READY")
        return (o.active!=net or net<0 or net>o.qty or (outstanding and o.active!=o.qty)
                or (o.state in ("CANCELLED","EXPIRED") and net!=0))
    blocked={o.batch for o in s.rows if inconsistent(o) or counts[o.channel,o.ref]>1}
    for pid,p in s.pools.items():
        links=s.links.get(pid,[])
        expected=sum(b.reserved*b.per for b in links)
        if expected!=p.held or not 0<=p.held<=p.capacity:
            blocked.update(b.id for b in links)
            ids=tuple(o.id for b in links for o in orders[b.id] if o.active or o.held!=o.released)
            results.append(Item(0,"库存",f"共享池 {pid}","包装盒占用不符",
                f"{len(links)} 团合计应占 {expected} 盒，账面占 {p.held} 盒，总量 {p.capacity} 盒。",
                "先核对各团预占和包装用量。关联订单仅供排查，不能据此认定哪笔多扣。",ids))
    for b in s.batches.values():
        group=orders[b.id]
        ids=tuple(o.id for o in group)
        target=f"第 {b.id} 团"
        if b.pool is not None and (b.pool not in s.pools or b.reserved!=b.delta or b.reserved!=b.booked):
            blocked.add(b.id)
            results.append(Item(0,"库存",target,"团级资源记录待核对",
                f"预占 {b.reserved} 件，生效预订 {b.booked} 件，流水净额 {b.delta} 件。"+
                ("未找到对应共享池。" if b.pool not in s.pools else ""),
                "暂停调整资源，核对预订变更记录和共享池归属。",ids))
        if b.state=="OPEN" and b.cutoff<=s.now:
            results.append(Item(1,"履约",target,"已到截团时间",
                f"截止 {b.cutoff:%m-%d %H:%M}，仍开放，当前有效预订 {b.booked} 件。",
                "先核对最后一批付款和取消记录，再由负责人决定是否截团。",
                tuple(o.id for o in group if o.active),b.cutoff))
        paid=tuple(o.id for o in group if o.state=="PAID")
        if b.id in blocked and paid and b.state=="CLOSED":
            results.append(Item(1,"履约",target,"开工前先核对库存",
                f"{len(paid)} 笔已付清订单关联订单或库存疑点。"+"；".join(b.gaps),
                "先排查订单和库存疑点，再确认备料和开工条件。",paid))
        elif b.state=="CLOSED" and paid:
            results.append(Item(1 if b.shortage else 2,"履约",target,
                "待备料，暂不能开工" if b.shortage else "已付清，待安排开工",
                f"{len(paid)} 笔已付清订单待开工。按全团 {b.booked} 件有效预订计算。"+"；".join(b.gaps),
                "核对实物及在途采购，确认到齐后再开工。" if b.shortage else "安排生产前再确认余料和排期。",paid))
    for o in s.rows:
        def add(level,kind,title,evidence,action,due=None):
            results.append(Item(level,kind,f"订单 #{o.id}",title,evidence,action,(o.id,),due))
        if counts[o.channel,o.ref]>1:
            add(0,"订单","同渠道单号存在多条记录",f"同号 {counts[o.channel,o.ref]} 条。","暂停补导，核实渠道原单与归属。")
        # Refund after production need not release consumed material.
        net=o.held-o.released
        if inconsistent(o):
            add(0,"库存","单笔资源占用异常",f"订单 {o.qty} 件，流水净占 {net} 件，生效预订 {o.active} 件。",
                "检查释放流水及履约状态，核实前不要再扣减库存。")
        if o.state in ("DEPOSIT","BALANCE"):
            what="定金" if o.state=="DEPOSIT" else "尾款"
            if o.due is None:
                add(1,"付款",what+"截止时间缺失","订单仍在等待付款。","核实支付期限配置。")
            elif o.due.date()<=s.now.date():
                late=o.due<=s.now
                add(int(not late),"付款",what+("已过截止时间" if late else "今日到期"),
                    f"截止 {o.due:%m-%d %H:%M}，当前仍待付{what}。",
                    "核对渠道到账与超时处理记录，不要直接取消。" if late else "核对最新付款状态后再提醒。",o.due)
        if o.state=="RETURNING":
            add(1,"售后","退货待收件","订单已进入退货流程。","核实退件物流和仓库签收，再确认收件。")
        if o.state=="READY":
            if o.batch in blocked:
                add(1,"履约","发货前核对库存","待发货订单关联订单或库存疑点。","先核实库存和实物，再决定是否发货。")
            else:
                add(2,"履约","已备好，待发货","系统标记为待发货。","核对实物和收货信息后登记运单。")
        if o.state=="SHIPPED" and not o.tracking:
            add(0,"履约","已发货但缺少运单号","发货记录没有有效运单号。","核对承运商记录，避免再次发货。")
    return sorted(results,key=lambda x:(x.level,x.due or datetime.max,x.target,x.title))


def summary(s,items):
    totals=Counter(x.level for x in items)
    linked={i for x in items for i in x.ids}
    return (f"扫描 {len(s.rows)} 单 / {len(s.batches)} 团　·　当前 {len(items)} 项，关联 {len(linked)} 单　·　"+
            "　".join(f"{label} {totals[i]}" for i,label in enumerate(LEVELS)))


def detail(s,oid):
    o=s.by_id[oid]
    if o.channel not in CHANNEL: raise ValueError("渠道未适配，无法单笔复核。")
    r=investigation.investigate(s,dict(batch=o.batch,channel=CHANNEL[o.channel],ref=o.ref,qty=o.qty,stock=True))
    return (f"#{o.id} · 第{o.batch}团 · {CHANNEL[o.channel]} · {o.ref}（以库内件数作核查起点，未对比渠道原单）\n"
            +"\n".join(r["evidence"]+r["issues"])+"\n"+investigation.explain(r))


def filter_items(items,query):
    if not query.strip(): return items
    families={"库存":("库存","资源","盒","占用"),"履约":("履约","发货","开工","物料","备料","截团"),
              "售后":("退货","售后","退件"),"付款":("付款","支付","定金","尾款","到期"),"订单":("重复","同号")}
    wanted={k for k,words in families.items() if any(v in query for v in words)}
    urgent=any(v in query for v in ("紧急","优先","异常","风险"))
    if not wanted and not urgent and not any(v in query for v in ("今天","全部","待办","处理","巡检")):
        raise ValueError("未识别筛选条件，请使用「全部」「异常」「库存」「履约」「付款」「售后」。")
    if "发货" in query and wanted=={"履约"} and "履约" not in query:
        items=[x for x in items if "发货" in x.title]
    return [x for x in items if (not wanted or x.kind in wanted) and (not urgent or x.level<2)]


def save(s,items,query="",base=None):
    from pathlib import Path
    from html import escape
    from tempfile import mkdtemp
    from dataclasses import asdict
    import json
    root=base or Path(__file__).parent/"runs"
    root.mkdir(parents=True,exist_ok=True)
    folder=Path(mkdtemp(prefix="patrol-",dir=root))
    caption=f"{s.label} · {s.now:%Y-%m-%d %H:%M:%S} · 筛选：{query or '全部'}"
    data=dict(scope=caption,summary=summary(s,items),items=[asdict(i) for i in items])
    (folder/"items.json").write_text(json.dumps(data,default=str,ensure_ascii=False,indent=2),encoding="utf8")
    html="""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>运营巡检 · 当班交接</title><style>
body{margin:3vh auto;padding:16px;max-width:940px;background:#f6f4ec;color:#163f37;font:16px/1.7 system-ui}
header,article{padding:20px 26px;border-radius:12px;background:white;margin:12px 0;break-inside:avoid}
header{background:#123e36;color:white}h1{font-size:24px}h2{font-size:18px;margin:5px 0}
small,footer{opacity:.85}b{margin-right:10px}.p0{border-left:6px solid #be5533}.p1{border-left:6px solid #d49a37}
.p2{border-left:6px solid #5f9680}summary{cursor:pointer}pre{white-space:pre-wrap;font:14px/1.7 system-ui}
@media print{body,header{background:white;color:black}details{display:none}}</style>"""
    html+=f"<header>REPROPILOT　/　当班交接<h1>{escape(summary(s,items))}</h1>{escape(caption)}</header>"
    html+=f"<p>{SCOPE} 关联单按编号去重，不能据此推算损失。</p>"
    if not items: html+="<article>本次范围内无匹配事项。请检查筛选条件。</article>"
    for x in items:
        html+=f"""<article class="p{x.level}"><small>{LEVELS[x.level]}　·　{x.kind}　·　{escape(x.target)}</small>
<h2>{escape(x.title)}</h2>{escape(x.evidence)}<p><b>建议</b>{escape(x.action)}</p>"""
        for oid in x.ids:
            try: facts=detail(s,oid)
            except ValueError: facts="该渠道请人工核对"
            html+=f"<details><summary>查看关联订单 #{oid}</summary><pre>{escape(facts)}</pre></details>"
        html+="</article>"
    html+='<footer>仅供内部交接，处理前请重新巡检。未修改任何业务记录。　<a href="items.json">事项数据</a></footer></html>'
    report=folder/"运营交接.html"
    report.write_text(html,encoding="utf8")
    return report


if __name__=="__main__":
    from patrol_data import demo
    snapshot=demo()
    findings=scan(snapshot)
    print(summary(snapshot,findings))
    print(save(snapshot,findings))
