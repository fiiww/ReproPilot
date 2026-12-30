"""Desktop investigation page. No remote calls on open or when replaying examples."""
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
from tkinter import messagebox
import investigation as inv


def build(parent,pool):
    paper,ink,green="#f7f5ee","#153e39","#116953"
    body=tk.Frame(parent,bg=paper,padx=22,pady=12)
    body.pack(fill="both",expand=True)
    def row():
        w=tk.Frame(body,bg=paper)
        w.pack(fill="x",pady=4)
        return w
    def label(w,text,size=10):
        item=tk.Label(w,text=text,bg=paper,fg=ink,font=("Microsoft YaHei",size),anchor="w")
        item.pack(side="left")
        return item
    widgets=[]
    def button(w,text,cmd):
        item=tk.Button(w,text=text,command=cmd,relief="flat",fg="white",bg=green,padx=10,pady=5)
        item.pack(side="left",padx=(0,7))
        widgets.append(item)
        return item

    head=row()
    label(head,"订单调查",17)
    live=tk.BooleanVar(value=False)
    context={}
    last=[]
    def publish(msg):
        out.config(state="normal")
        out.delete("1.0","end")
        out.insert("end",msg)
        out.config(state="disabled")
    def invalidate(*_):
        route.config(state="disabled")
        register.config(state="disabled")
        export.config(state="disabled")
        again.config(state="disabled")
        last.clear()
    def reset(text=""):
        context.clear()
        prompt.set(text)
        invalidate()
        status.config(text="本机教学库 · 只读，不会补单" if live.get() else "历史教学快照 · 不代表当前订单")
        publish("请输入团号、渠道、单号和数量，缺少的内容可以接着补充。\n\n想检查包装盒时可以追问「库存对吗？」。付款、补单和修改库存请交负责人核实。")
    for title,val in [("历史快照",False),("本机教学库",True)]:
        w=tk.Radiobutton(head,text=title,variable=live,value=val,command=reset,bg=paper,fg=ink)
        w.pack(side="right")
        widgets.append(w)
    samples=row()
    label(samples,"试一试　")
    for title,s in zip(["导入没反应","同号不同渠道","包装盒对不上"],inv.EXAMPLES):
        button(samples,title,lambda x=s:reset(x))
    button(samples,"复合反馈",lambda:reset(inv.EXAMPLES[2]+"，导入也没回音"))
    button(samples,"换一笔",reset)
    line=row()
    prompt=tk.StringVar()
    entry=tk.Entry(line,textvariable=prompt,relief="flat",font=("Microsoft YaHei",11))
    entry.pack(side="left",fill="x",expand=True,ipady=8,padx=(0,8))
    widgets.append(entry)
    status=label(row(),"")
    out=ScrolledText(body,height=12,font=("Microsoft YaHei",10),wrap="word",padx=14,pady=10,
                     fg=ink,bg="white",relief="flat",spacing3=3)
    out.pack(fill="both",expand=True)
    footer=row()

    def query(repeat=False,smart=False):
        if entry["state"]=="disabled": return
        previous=last[0] if repeat and last else None
        invalidate()
        if not repeat:
            try:
                if not prompt.get().strip() and all(k in context for k in inv.FIELDS):
                    updated,q=dict(context),None
                else:
                    updated,q=inv.update(context,prompt.get())
            except ValueError as e:
                publish(str(e))
                return
            context.update(updated)
            prompt.set("")
            if q:
                publish("已收到　"+" · ".join(str(context[k]) for k in inv.FIELDS if k in context)+"\n\n"+q)
                entry.focus_set()
                return
        import queue
        import model_client
        ask=None
        if smart:
            if not model_client.configured_key():
                publish("未配置模型，请用普通查询。")
                return
            if not messagebox.askyesno("确认模型辅助调查","只发送核查标记、工具名和已完成步骤，不发送具体订单信息。最多 2 次付费请求，仅在有多条可选路径时调用。失败后由规则接管，不自动重发。"):
                publish("已取消付费调查，补充信息已保留。点击查询可免费调查。")
                return
            ask=model_client.ask
        for item in widgets: item.config(state="disabled")
        progress=queue.Queue()
        publish("正在查询订单和相关证据…")
        job=pool.submit(inv.run,dict(context),live.get(),ask,progress.put)
        def done():
            while not progress.empty():
                status.config(text="正在调查　·　"+progress.get_nowait())
            if not job.done():
                body.after(100,done)
                return
            for item in widgets: item.config(state="normal")
            invalidate()
            status.config(text="本机教学库 · 只读" if live.get() else "教学快照 · 非实时")
            try:
                result=job.result()
            except (inv.loop.EvidenceChanged,LookupError) as e:
                publish(str(e))
                return
            except Exception:
                publish("未能读取完整记录。请检查教学库后重新查询；本次没有使用历史快照代替现场数据。")
                again.config(state="normal")
                return
            last.append(result)
            msg=inv.render(result)
            if previous:
                same=all(result[k]==previous[k] for k in ("evidence","issues","rows","stock"))
                msg=("复查与上次相同" if same else "复查发现变化，请按下方新证据核实")+"\n"+msg
            publish(msg+"\n\n调查过程\n"+inv.explain(result))
            again.config(state="normal")
            route.config(state="normal")
            register.config(state="normal")
            export.config(state="normal")
            entry.focus_set()
        done()

    def write():
        if not last: return
        try: path=inv.save(last[0])
        except OSError:
            messagebox.showerror("未能保存","请检查本机目录是否可写。")
            return
        messagebox.showinfo("已保存至本机，未发送",str(path))
    button(line,"查询 / 补充",query)
    button(line,"模型调查（计费）",lambda:query(smart=True))
    again=button(footer,"重新核查",lambda:query(True))
    export=button(footer,"保存交接说明和证据",write)
    def assist():
        from model_client import configured_key
        if not configured_key():
            publish("没有配置模型密钥。可直接点击查询，离线解析不收费。")
            return
        text=prompt.get().strip()
        if not text or not messagebox.askyesno("确认一次付费请求","仅将以下输入发送至 DeepSeek 生成待确认草稿，按量计费。请先脱敏。不会发送数据库结果。\n\n"+text):
            return
        invalidate()
        for item in widgets: item.config(state="disabled")
        job=pool.submit(inv.propose,text)
        def finish():
            if not job.done():
                body.after(100,finish)
                return
            for item in widgets: item.config(state="normal")
            invalidate()
            try:
                draft,tokens=job.result()
                prompt.set(draft)
                publish(f"模型草稿 · {tokens} tokens。请对照原话核实团号、单号、渠道、件数与是否查库存。确认后点击查询。\n原话　{text}")
            except Exception:
                publish("没有获得有效草稿，可能已计费，不会自动重试。请按示例输入。")
        finish()
    button(footer,"模型整理输入（计费）",assist)
    label(footer,"普通查询免费",9)
    def review(create=False):
        import review_queue
        from queue_ui import open_queue
        try:
            key=review_queue.create(last[0],live.get()) if create and last else None
            open_queue(body,pool,key)
        except ValueError as exc:
            messagebox.showwarning("未登记",str(exc))
    def choose():
        from model_client import configured_key
        if not configured_key():
            messagebox.showinfo("未配置模型","未发起调用，可继续本机审核。")
            return
        if not last or not messagebox.askyesno("确认一次付费请求","向 DeepSeek 发送匹配数、差异数、余量疑点标记、是否跨渠道、数量和团号是否相符、库存核查标记和可选动作。不发送原文、单号或具体件数。可能追加一次只读库存查询。"):
            return
        for item in widgets: item.config(state="disabled")
        task=pool.submit(inv.followup,last[0],live.get())
        def finish():
            if not task.done():
                body.after(100,finish)
                return
            for item in widgets: item.config(state="normal")
            route.config(state="disabled")
            try:
                result=task.result()
            except Exception:
                publish("未获得有效追加结论，可能已计费，不自动重试。以下仍为原证据。\n"+inv.render(last[0]))
                return
            context.update(result["case"])
            last[:]=[result]
            info=result["routing"]
            publish(f"模型建议 · {info['tokens']} tokens · {info['note']}\n"+inv.render(result))
        finish()
    queuebar=row()
    route=button(queuebar,"模型选择下一步（计费）",choose)
    register=button(queuebar,"登记补导申请",lambda:review(True))
    button(queuebar,"处理记录与审核",review)
    label(queuebar,"只管理本机申请，不写回订单",9)
    prompt.trace_add("write",invalidate)
    entry.bind("<Return>",lambda _:query())
    reset(inv.EXAMPLES[0])
