"""Local interactive runner. Only dispatches the three packaged adapters."""
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from agent import ROOT, experiment
from tasks import parse_task
from export_case import export
from booking_run import investigate, TITLES

MODES={"正常":"normal","重复占用":"bug","首次响应丢失":"timeout","回查失败":"unknown","按钮改名（订单或课程）":"renamed"}


def run():
    app=tk.Tk()
    app.title("ReproPilot  /  订单核对与故障调查")
    app.geometry("850x695")
    from todo_ui import build
    tabs=ttk.Notebook(app)
    tabs.pack(fill="both",expand=True)
    shift=ttk.Frame(tabs)
    tabs.add(shift,text="  运营 · 当班巡检  ")
    single=ttk.Frame(tabs)
    tabs.add(single,text="  运营 · 订单调查  ")
    ops=ttk.Frame(tabs)
    tabs.add(ops,text="  运营 · 批量核对  ")
    tasks=ttk.Frame(tabs)
    previous=ttk.Frame(tabs)
    tabs.add(tasks,text="  任务管理 · TodoMVC  ")
    tabs.add(previous,text="  交易与预约 · ArtFlow  ")
    box=ttk.Frame(previous,padding=24)
    box.pack(fill="both",expand=True)
    ttk.Label(box,text="重复提交验证",font=("Microsoft YaHei",20,"bold")).pack(anchor="w")
    ttk.Label(box,text="仅操作隔离页面。启用模型后，任务和状态将发送至 DeepSeek 并消耗 API 额度。").pack(anchor="w",pady=10)
    task=ttk.Combobox(box,values=["同一订单连续提交两次","同一课程报名三次","ArtFlow 导入同一订单两次"])
    task.current(0)
    task.pack(fill="x",pady=6)
    bar=ttk.Frame(box)
    bar.pack(fill="x",pady=8)
    mode=ttk.Combobox(bar,values=list(MODES),state="readonly",width=28)
    mode.current(1)
    mode.pack(side="left")
    model=tk.BooleanVar(value=False)
    ttk.Checkbutton(bar,text="DeepSeek 决策",variable=model).pack(side="left",padx=12)
    booking=ttk.LabelFrame(box,text="预约改版实验 · 先测故障版，再原路复测修复版",padding=8)
    booking.pack(fill="x",pady=6)
    layout=ttk.Combobox(booking,values=list(TITLES.values()),state="readonly",width=16)
    layout.current(2)
    layout.pack(side="left")
    def open_comparison():
        path=ROOT/"runs/scout.html"
        if path.exists():
            webbrowser.open(path.as_uri())
        else:
            messagebox.showinfo("尚无评测","运行 python scout_eval.py 生成报告。该命令会调用 DeepSeek。")
    ttk.Button(booking,text="查看策略对比",command=open_comparison).pack(side="right")
    def run_booking():
        start.config(state="disabled")
        scout.config(state="disabled")
        view.config(state="disabled")
        save.config(state="disabled")
        log.delete("1.0","end")
        log.insert("end","正在验证预约页面…")
        job=pool.submit(investigate,list(TITLES)[layout.current()],model.get())
        def done():
            if not job.done():
                app.after(150,done)
                return
            start.config(state="normal")
            scout.config(state="normal")
            log.delete("1.0","end")
            try:
                result,folder=job.result()
            except Exception as exc:
                log.insert("end",str(exc))
                return
            current.append(folder)
            view.config(state="normal")
            log.insert("end",result+"\n"+str(folder/"issue.md")+"\n")
            log.insert("end",(folder/"issue.md").read_text(encoding="utf8"))
        done()
    scout=ttk.Button(booking,text="验证预约改版",command=run_booking)
    scout.pack(side="left",padx=8)
    log=tk.Text(box,height=10,background="#102f38",foreground="#ebfff5",font=("Microsoft YaHei",11),padx=15,pady=12)
    log.pack(fill="both",expand=True,pady=10)
    log.insert("end","选择场景或输入一句任务。默认注入重复占用故障。\n观察记录数和资源占用是否同时保持不变。")
    pool=ThreadPoolExecutor(max_workers=1)
    footer=ttk.Frame(box)
    footer.pack(fill="x")
    current=[]

    def poll(future):
        if not future.done():
            app.after(150,poll,future)
            return
        start.config(state="normal")
        scout.config(state="normal")
        log.delete("1.0","end")
        try:
            report,folder=future.result()
        except Exception as exc:
            log.insert("end",str(exc))
            return
        current.append(folder)
        log.insert("end",f"{report['result']}   /   {report['stop']}   /   {report['seconds']} 秒   /   {sum(report['tokens'])} tokens\n")
        for i,step in enumerate(report['steps'],1):
            state=step['state']
            summary="响应未知" if state is None else f"记录 {state[0]}　占用 {state[1]}"
            log.insert("end",f"{i}　{step['action']}　{summary}\n")
        log.insert("end",folder.name)
        view.config(state="normal")
        save.config(state="normal" if report['stop']=="finished" else "disabled")

    def launch():
        try:
            target,n=parse_task(task.get())
        except ValueError as exc:
            messagebox.showwarning("任务范围",str(exc))
            return
        for button in (start,view,save,scout):
            button.config(state="disabled")
        log.delete("1.0","end")
        log.insert("end",f"运行中　{target}　计划提交 {n} 次")
        poll(pool.submit(experiment,MODES[mode.get()],offline=False,model=model.get(),
                         goal=task.get(),target=target,repeats=n))

    def save_case():
        try:
            messagebox.showinfo("回归脚本",str(export(current[-1]/"trace.json")))
        except ValueError as exc:
            messagebox.showwarning("无法导出",str(exc))

    start=ttk.Button(bar,text="运行验证",command=launch)
    start.pack(side="right")
    view=ttk.Button(footer,text="打开截图及轨迹",state="disabled",command=lambda:webbrowser.open(current[-1].as_uri()))
    save=ttk.Button(footer,text="导出回归脚本",state="disabled",command=save_case)
    view.pack(side="left")
    save.pack(side="left",padx=8)
    for name,title in [("evidence","固定策略报告"),("evidence-model","模型报告")]:
        path=ROOT/"runs"/(name+".html")
        if path.exists():
            ttk.Button(footer,text=title,command=lambda p=path:webbrowser.open(p.as_uri())).pack(side="right")
    def reconcile():
        from lookup import lookup
        win=tk.Toplevel(app)
        win.title("ArtFlow · 本地只读核对")
        frame=ttk.Frame(win,padding=20)
        frame.pack()
        ttk.Label(frame,text="只查本机教学库，不重发订单，不调用模型。").pack(anchor="w")
        inputs=[]
        for label in ("团号","渠道","外部单号","件数"):
            ttk.Label(frame,text=label).pack(anchor="w",pady=3)
            field=ttk.Combobox(frame,values=["网店","直播间"],state="readonly") if label=="渠道" else ttk.Entry(frame)
            if label=="渠道": field.current(0)
            field.pack(fill="x")
            inputs.append(field)
        answer=tk.StringVar()
        def show(job):
            if not job.done():
                win.after(100,show,job)
                return
            button.config(state="normal")
            try: answer.set(job.result())
            except ValueError as exc: answer.set(str(exc))
            except Exception: answer.set("无法核对，请检查本地 MySQL、配置和 PyMySQL。")
        def query():
            batch,channel,ref,qty=[field.get().strip() for field in inputs]
            if not batch.isdecimal() or not qty.isdecimal() or max(len(batch),len(qty))>18:
                answer.set("团号和件数需为正整数")
                return
            button.config(state="disabled")
            answer.set("核对中…")
            show(pool.submit(lookup,int(batch),"shop" if channel=="网店" else "live",ref,int(qty)))
        button=ttk.Button(frame,text="核对订单",command=query)
        button.pack(pady=12)
        ttk.Label(frame,textvariable=answer,wraplength=410).pack()
    from incident_ui import open_incident
    tools=ttk.Frame(box)
    tools.pack(fill="x",pady=8)
    ttk.Button(tools,text="ArtFlow · 只读核对已有订单",command=reconcile).pack(side="left")
    ttk.Button(tools,text="ArtFlow · 从反馈复现故障",command=lambda:open_incident(app,pool)).pack(side="left",padx=8)
    import patrol_ui
    patrol_ui.build(shift,pool)
    import investigation_ui
    investigation_ui.build(single,pool)
    import operations
    operations.build(ops,pool)
    build(tasks,pool)
    app.mainloop()
    pool.shutdown(wait=False)


if __name__=="__main__":
    run()
