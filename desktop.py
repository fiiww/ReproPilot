"""Local interactive runner. Only dispatches the three packaged adapters."""
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from agent import ROOT, experiment
from tasks import parse_task
from export_case import export

MODES={"正常":"normal","重复占用":"bug","首次响应丢失":"timeout","回查失败":"unknown","按钮改名（订单或课程）":"renamed"}


def run():
    app=tk.Tk()
    app.title("ReproPilot  /  回归实验室")
    app.geometry("770x550")
    box=ttk.Frame(app,padding=24)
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
        for button in (start,view,save):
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
    app.mainloop()
    pool.shutdown(wait=False)


if __name__=="__main__":
    run()
