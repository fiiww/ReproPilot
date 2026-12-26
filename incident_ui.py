"""Review and execute a synthetic ArtFlow incident from the desktop."""
import tkinter as tk
from tkinter import messagebox
import webbrowser
from incident import SAMPLE,extract,preview,explore
from live_flow import run
from planner import design


def open_incident(parent,pool):
    win=tk.Toplevel(parent)
    win.title("ReproPilot   /   ArtFlow 故障复现")
    paper,ink,teal="#f6f4ed","#143d38","#116953"
    win.configure(bg=paper)
    win.geometry("860x680")
    def label(text,size=11,**kw):
        item=tk.Label(win,text=text,bg=paper,fg=ink,font=("Microsoft YaHei",size),anchor="w",**kw)
        item.pack(fill="x",padx=28,pady=5)
        return item
    label("REPROPILOT     /     ARTFLOW                                      本地教学环境",10)
    label("从测试目标或故障反馈开始",20)
    label("01   输入目标（如“检查跨渠道同号是否串单”）或反馈。模型会收到文本及恢复时的汇总读数，按量计费。",10)
    text=tk.Text(win,height=4,wrap="char",font=("Microsoft YaHei",12),relief="flat",padx=14,pady=10,fg=ink)
    text.pack(fill="x",padx=28)
    text.insert("1.0",SAMPLE)
    bar=tk.Frame(win,bg=paper)
    bar.pack(fill="x",padx=28,pady=10)
    def button(frame,title,action):
        b=tk.Button(frame,text=title,command=action,bg=teal,fg="white",relief="flat",padx=14,pady=7,
                    font=("Microsoft YaHei",10))
        b.pack(side="left",padx=(0,8))
        return b
    label("02   核对计划   /   每一步都将检查订单、资源流水和共享池",11)
    output=tk.Label(win,text="生成计划后可在这里核对预期。",bg=ink,fg="#edfbef",justify="left",
                    anchor="nw",padx=16,pady=12,height=7,font=("Microsoft YaHei",11))
    output.pack(fill="x",padx=28)
    status=label("仅生成计划不会写入数据库。",10)
    actions=tk.Frame(win,bg=paper)
    actions.pack(fill="x",padx=28,pady=8)
    plan=[]
    reports=[]
    proposal={}
    lost=tk.BooleanVar(value=False)

    def invalidate(*_):
        plan.clear()
        proposal.clear()
        lost.set(False)
        execute.config(state="disabled")
        output.config(text="描述已更新，请重新生成计划。")

    def ready(events,usage):
        plan[:]=events
        output.config(text=preview(plan))
        status.config(text=f"{usage} · 请核对提取结果。执行时会新建教学账号、团和订单。")
        execute.config(state="normal")

    def sample():
        invalidate()
        text.delete("1.0","end")
        text.insert("1.0",SAMPLE)
        ready([["live",3,True],["live",3,False],["live",4,False],["shop",2,False]],"本地样例 · 无 API 调用")

    def wait(job,callback):
        if not job.done():
            win.after(150,wait,job,callback)
            return
        for b in (generate,demo,goal,expand,inject): b.config(state="normal")
        text.config(state="normal")
        try: callback(*job.result())
        except ValueError as exc: status.config(text=str(exc)[:68])
        except Exception as exc: status.config(text="无法完成 · "+type(exc).__name__+"，请检查本地服务与模型配置。")

    def submit(fn,arg,callback,message):
        for b in (execute,generate,demo,goal,expand,inject): b.config(state="disabled")
        text.config(state="disabled")
        status.config(text=message)
        wait(pool.submit(fn,arg),callback)

    def describe():
        invalidate()
        submit(extract,text.get("1.0","end").strip(),lambda e,n:ready(e,f"{n} tokens"),"正在提取事件，尚未写入…")

    def design_goal():
        invalidate()
        approved.set(text.get("1.0","end").strip())
        def receive(result):
            proposal.update(result)
            ready(result["events"],"、".join(result["covered"])+f" · {result['tokens']} tokens")
        submit(lambda g:(design(g),),approved.get(),receive,"正在设计测试路径，尚未写入…")

    def finish(report,folder):
        reports.append(folder/"report.html")
        view.config(state="normal")
        status.config(text=f"验收{report['result']} · "+report.get("reason","请查看报告。再次运行需重新预览。"))

    def extend_plan():
        if not plan:
            status.config(text="请先生成计划或加载样例。")
            return
        more=explore(plan)
        n=len(more)-len(plan)
        if n:
            if proposal: proposal["events"]=more
            ready(more,f"已在原计划后添加 {n} 项边界检查")
        else:
            status.config(text="已覆盖可添加的检查，或达到六步及容量上限。")

    def launch():
        if lost.get() and (not proposal or not plan or plan[0][2]):
            status.config(text="计划外演练需要按目标设计且首步正常的计划。")
            return
        if plan and text.get("1.0","end").strip()==approved.get() and messagebox.askokcancel("运行本地复现","将在本机 ArtFlow 创建三个教学账号、一个新团及测试订单，并保留数据。继续吗？",parent=win):
            context=proposal.copy() or None
            surprise=lost.get()
            submit(lambda events:run(events,proposal=context,lost_first=surprise),list(plan),finish,"正在执行并核对 MySQL，请等待…")

    goal=button(bar,"按目标设计测试",design_goal)
    generate=button(bar,"从反馈提取步骤",describe)
    demo=button(bar,"加载本地样例",sample)
    expand=button(bar,"补充边界检查",extend_plan)
    inject=tk.Checkbutton(actions,text="演练首步意外丢回执",variable=lost,bg=paper,fg=ink)
    inject.pack(side="left",padx=6)
    execute=button(actions,"在教学库执行",launch)
    view=button(actions,"查看最近报告",lambda:webbrowser.open(reports[-1].as_uri()))
    for b in (execute,view): b.config(state="disabled")
    def changed(event):
        if text.edit_modified():
            text.edit_modified(False)
            if plan and text.get("1.0","end").strip()!=approved.get():
                invalidate()
    approved=tk.StringVar(value=SAMPLE)
    text.bind("<<Modified>>",changed)
    def remember():
        approved.set(text.get("1.0","end").strip())
        describe()
    generate.config(command=remember)
    demo.config(command=lambda:(approved.set(SAMPLE),sample()))
    return win
