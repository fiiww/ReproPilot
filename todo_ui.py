"""Independent desktop entry for local task-state checks."""
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from todo import DEFAULT,GOAL,design,run

LABEL={"add":"新增","toggle":"切换完成状态","edit":"改名为 C","filter":"筛选","clear":"清理已完成","reload":"刷新页面"}


def build(tab,pool):
    ink,paper="#153e39","#f6f4ec"
    body=tk.Frame(tab,bg=paper,padx=26,pady=18)
    body.pack(fill="both",expand=True)
    def label(msg,size=11):
        item=tk.Label(body,text=msg,font=("Microsoft YaHei",size),bg=paper,fg=ink,anchor="w",justify="left")
        item.pack(fill="x",pady=4)
        return item
    label("REPROPILOT     /     TODOMVC      ·      本地隔离浏览器",10)
    label("任务消失了，还是被筛选隐藏了？",19)
    label("输入清理、编辑或筛选目标。模型模式会将文本发给 DeepSeek 并计费。")
    goal=tk.Entry(body,font=("Microsoft YaHei",12),relief="flat",fg=ink)
    goal.pack(fill="x",ipady=8,pady=6)
    goal.insert(0,GOAL)
    bar=tk.Frame(body,bg=paper)
    bar.pack(fill="x",pady=6)
    output=tk.Label(body,bg=ink,fg="white",font=("Microsoft YaHei",11),justify="left",anchor="nw",
                    height=9,padx=16,pady=10)
    output.pack(fill="x",pady=8)
    status=label("首次运行下载并校验 TodoMVC。所有更改只发生在临时浏览器中。",10)
    footer=tk.Frame(body,bg=paper)
    footer.pack(fill="x",pady=8)
    plan=[]
    reports=[]

    def btn(frame,title,cmd):
        widget=tk.Button(frame,text=title,command=cmd,relief="flat",bg="#116953",fg="white",padx=12,pady=6)
        widget.pack(side="left",padx=(0,8))
        return widget

    def controls(busy):
        for b in (sample,model,goal):
            b.config(state="disabled" if busy else "normal")
        for b,ok in [(execute,plan),(fault,"clear" in plan),(view,reports)]:
            b.config(state="normal" if ok and not busy else "disabled")

    def show(actions,tokens):
        plan[:]=actions
        steps=[]
        for i,action in enumerate(plan,1):
            op,_,arg=action.partition(":")
            steps.append(f"{i:02}   {LABEL[op]}  {arg}")
        output.config(text="\n".join("　　　".join(steps[i:i+2]) for i in range(0,len(steps),2)))
        status.config(text=f"计划已生成 · {tokens} tokens　执行与复跑不调用模型。")
        controls(False)

    def preset():
        goal.delete(0,"end")
        goal.insert(0,GOAL)
        show(DEFAULT,0)

    def start(planning=False,loss=False):
        if planning:
            plan.clear()
            output.config(text="正在设计测试…")
        controls(True)
        status.config(text="生成计划中…" if planning else "正在逐步核对可见任务和持久化记录…")
        job=pool.submit(design,goal.get()) if planning else pool.submit(run,list(plan),loss)
        def done():
            if not job.done():
                body.after(150,done)
                return
            try:
                if planning: show(*job.result())
                else:
                    report,path=job.result()
                    reports.append(path/"report.html")
                    status.config(text=("故障演练 · " if loss else "")+report["result"]+" · "+report["reason"])
            except Exception as exc:
                status.config(text=str(exc)[:72] if isinstance(exc,ValueError) else "未完成 · "+type(exc).__name__)
            controls(False)
        done()

    sample=btn(bar,"加载清理样例",preset)
    model=btn(bar,"按目标设计测试",lambda:start(True))
    execute=btn(footer,"执行当前计划",start)
    fault=btn(footer,"演练数据丢失",lambda:start(loss=True))
    view=btn(footer,"打开最近报告",lambda:webbrowser.open(reports[-1].as_uri()))
    def invalidate(*args):
        plan.clear()
        output.config(text="目标已改变，请重新设计测试。")
        controls(False)
    value=tk.StringVar(value=GOAL)
    goal.config(textvariable=value)
    body.value=value
    value.trace_add("write",invalidate)
    preset()


if __name__=="__main__":
    root=tk.Tk()
    root.title("ReproPilot · 任务管理回归")
    root.geometry("840x620")
    with ThreadPoolExecutor(max_workers=1) as pool:
        build(root,pool)
        root.mainloop()
