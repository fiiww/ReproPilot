"""Read-only ArtFlow reconciliation. No model or write access required."""
import re
from collections import defaultdict
from datetime import datetime

CHANNELS={"网店":"shop","直播":"live"}
# Final order evidence from ArtFlow teaching runs fz15k78m and su6golii.
HISTORY={(19,"RP9ac80beb"):[(38,"shop",2)],(20,"RPbd4b3c81"):[(39,"shop",2),(40,"live",2)]}
EXAMPLE="""第19团 网店 单号 RP9ac80beb 3件，导入没反应，要再导吗？
第20团 网店 单号 RPbd4b3c81 2件
第20团 直播 单号 RPbd4b3c81 2件"""


def parse(line):
    parts=re.fullmatch(r"(?:第)?([1-9][0-9]{0,8})\s*团\s*(网店|直播间?)?\s*(?:外部)?(?:订单号|单号)?\s*([A-Za-z0-9_-]{1,60})\s+([1-9][0-9]{0,7})\s*件[，,。？? ]*(?:导入没反应[，, ]*)?(?:要再导吗|是否入账|入账了吗)?[？?。 ]*",line.strip())
    if not parts:
        raise ValueError("请按「第19团 网店 单号 RP9ac80beb 2件」填写，每行一笔。")
    batch,channel,ref,qty=parts.groups()
    if not channel:
        raise ValueError(f"{ref} 来自网店还是直播？不同渠道可能共用单号。")
    return int(batch),channel[:2],ref,int(qty)


def fetch(keys):
    from live_flow import connect
    db=connect()
    try:
        with db.cursor() as c:
            c.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            evidence={}
            for batch,ref in keys:
                c.execute("SELECT seller FROM studio_batch WHERE id=%s",(batch,))
                seller=c.fetchone()
                if not seller:
                    continue
                c.execute("""SELECT id,channel,qty,state FROM flow_order
                    WHERE seller=%s AND batch_id=%s AND ref=%s ORDER BY id""",(seller[0],batch,ref))
                evidence[batch,ref]=list(c.fetchall())
            return evidence
    finally:
        try: db.rollback()
        finally: db.close()


def reconcile(text,live=False):
    lines=[s for s in text.splitlines() if s.strip()]
    if not 1<=len(lines)<=30:
        raise ValueError("请一次提交 1 至 30 行。")
    orders=defaultdict(set)
    for i,line in enumerate(lines,1):
        try: batch,channel,ref,qty=parse(line)
        except ValueError as e: raise ValueError(f"第 {i} 行 · {e}") from e
        orders[batch,channel,ref].add(qty)
    keys=sorted({(b,r) for b,_,r in orders})
    data=fetch(keys) if live else HISTORY
    source="本机 ArtFlow 教学库 · 查询于 "+datetime.now().strftime("%Y-%m-%d %H:%M") if live else "教学历史快照 · 非当前订单，仅覆盖第 19、20 团示例单号"
    review=[]
    matched=[]
    for (batch,channel,ref),qtys in orders.items():
        key=f"第{batch}团 · {channel} · {ref}"
        rows=data.get((batch,ref))
        if rows is None:
            review.append(key+("　未找到团号，请核对。" if live else "　样例未覆盖，请使用对应数据源。"))
            continue
        same=[(oid,n) for oid,ch,n,*_ in rows if ch==CHANNELS[channel]]
        ended=any(ch==CHANNELS[channel] and rest and rest[0] in ("EXPIRED","CANCELLED","REFUNDED")
                  for oid,ch,n,*rest in rows)
        other=[str(oid) for oid,ch,n,*_ in rows if ch!=CHANNELS[channel]]
        note="；其他渠道同号记录 #"+"、#".join(other)+"，分开核算" if other else ""
        actual="、".join(f"#{i} 共 {n} 件" for i,n in same)
        claim=" / ".join(map(str,sorted(qtys)))
        if len(qtys)>1:
            msg=f"清单数量互相冲突（{claim} 件），请核对原单"
        elif not same:
            msg="本团该渠道未查到，先核对来源及其他团，不要直接补导"
        elif len(same)>1:
            msg=f"查到多条记录 {actual}，请负责人核对，暂停补导"
        elif ended:
            msg=f"清单 {claim} 件，记录 {actual}，已过期、取消或退款，请在订单调查中核实，暂停补导"
        elif same[0][1] not in qtys:
            msg=f"清单 {claim} 件，记录 {actual}。暂停补导，请负责人确认原单数量"
        else:
            matched.append(key+"　数量相符，"+actual+note)
            continue
        review.append(key+"　"+msg+note)
    summary=f"核对 {len(orders)} 个订单标识　·　数量相符 {len(matched)}　·　待确认 {len(review)}"
    header=source+"\n"+summary+"\n仅核对订单记录和件数，不确认付款、发货或库存。未修改订单。"
    handoff=header+"\n\n请负责人确认\n"+("\n".join(review) if review else "本批没有待确认项。")
    return summary,handoff+"\n\n数量相符的记录\n"+("\n".join(matched) or "暂无"),handoff


def build(tab,pool):
    import tkinter as tk
    from tkinter.scrolledtext import ScrolledText
    ink="#123f37"
    paper="#f7f5ee"
    body=tk.Frame(tab,bg=paper,padx=24,pady=14)
    body.pack(fill="both",expand=True)
    def label(value,size):
        w=tk.Label(body,text=value,bg=paper,fg=ink,font=("Microsoft YaHei",size),anchor="w")
        w.pack(fill="x",pady=3)
        return w
    label("订单核对　/　导入没反应，还要再导吗？",17)
    label("粘贴订单清单，每行写团号、渠道、外部单号和件数。只查记录，不会补单。",10)
    entry=ScrolledText(body,height=4,font=("Microsoft YaHei",11),relief="flat",padx=8,pady=6)
    entry.pack(fill="x")
    bar=tk.Frame(body,bg=paper)
    bar.pack(fill="x",pady=8)
    status=label("请选择数据来源",12)
    output=ScrolledText(body,height=10,wrap="word",relief="flat",padx=12,pady=10,
                        fg=ink,font=("Microsoft YaHei",10),spacing3=5,state="disabled")
    output.pack(fill="both",expand=True)
    handoff=[]
    def show(title,details="",memo=""):
        status.config(text=title)
        output.config(state="normal")
        output.delete("1.0","end")
        output.insert("1.0",details)
        output.config(state="disabled")
        handoff[:]=[memo]
        copy.config(state="normal" if memo else "disabled")
    def copy_note():
        body.clipboard_clear()
        body.clipboard_append(handoff[0])
        status.config(text="交接摘要已复制，尚未发送")
    def run(live):
        show("正在核对…")
        for w in buttons+[entry]: w.config(state="disabled")
        job=pool.submit(reconcile,entry.get("1.0","end"),live)
        def finish():
            if not job.done():
                body.after(100,finish)
                return
            for w in buttons+[entry]: w.config(state="normal")
            try: show(*job.result())
            except ValueError as e: show("请补充订单信息",str(e))
            except Exception: show("核对未完成","无法获取记录，请检查本机教学库连接。没有补单，也没有切换数据源。")
        finish()
    def example():
        entry.delete("1.0","end")
        entry.insert("1.0",EXAMPLE)
        show("当前为历史样例，请点击「核对历史样例」")
    def button(title,fn):
        w=tk.Button(bar,text=title,command=fn,bg=ink,fg="white",relief="flat",padx=10,pady=6)
        w.pack(side="left",padx=(0,8))
        return w
    buttons=[button("恢复样例",example),button("核对历史样例",lambda:run(False)),button("只读查询本机教学库",lambda:run(True))]
    copy=button("复制负责人摘要",copy_note)
    def changed(event):
        if entry.edit_modified():
            entry.edit_modified(False)
            show("清单已更新，请选择数据来源重新核对")
    entry.bind("<<Modified>>",changed)
    example()
