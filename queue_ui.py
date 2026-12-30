"""Local queue, accessible even after restarting the desktop app."""
import tkinter as tk
from tkinter import messagebox,simpledialog,ttk
from tkinter.scrolledtext import ScrolledText
import review_queue as queue


def open_queue(parent,pool,selected=None):
    win=tk.Toplevel(parent)
    win.title("运营 · 补导申请")
    win.geometry("815x640")
    win.configure(bg="#f7f5ee")
    current=[]
    rows=[]
    picker=ttk.Combobox(win,state="readonly",font=("Microsoft YaHei",11))
    picker.pack(fill="x",padx=18,pady=12)
    status=tk.StringVar()
    tk.Label(win,textvariable=status,anchor="w",bg="#f7f5ee",fg="#145746").pack(fill="x",padx=18)
    detail=ScrolledText(win,wrap="word",font=("Microsoft YaHei",10),relief="flat",padx=12,pady=8,spacing3=3)
    detail.pack(fill="both",expand=True,padx=18,pady=10)
    footer=tk.Frame(win,bg="#f7f5ee")
    footer.pack(fill="x",padx=18,pady=12)

    def show(*_):
        current.clear()
        detail.config(state="normal")
        detail.delete("1.0","end")
        if rows:
            current.append(rows[picker.current()])
            detail.insert("end",queue.describe(current[0]))
        else:
            detail.insert("end","暂无申请。完成订单调查后，点击「登记补导申请」。")
        detail.config(state="disabled")
        for b in (approve,reject,check):
            b.config(state="normal" if current and current[0]["state"] not in queue.CLOSED else "disabled")
        save.config(state="normal" if current else "disabled")
        if current:
            approve.config(text="确认暂停" if current[0]["report"]["issues"] else "撤销重复申请")

    def refresh(key=None):
        rows[:]=queue.tickets()
        def title(r):
            c=r["report"]["case"]
            return f"#{r['id']}　{'教学库' if r['live'] else '历史演练'}　{r['state']}　{c['batch']}团 / {c['channel']} / {c['ref']} / {c['qty']}件"
        picker["values"]=[title(r) for r in rows]
        if rows: picker.current(next((i for i,r in enumerate(rows) if r["id"]==key),0))
        status.set(f"共 {len(rows)} 笔　待审核 {sum(r['state']==queue.PENDING for r in rows)}　暂停 {sum(r['state']==queue.HOLD for r in rows)}　·　选择上方申请查看")
        show()

    def handle(operation):
        t=current[0]
        note=""
        if operation=="reject":
            note=simpledialog.askstring("驳回本机申请","请记录原单核实结果或驳回原因，业务系统不会被修改。",parent=win)
            if not note or not note.strip(): return
        if operation=="approve" and not messagebox.askyesno("确认处理本机申请",
            f"#{t['id']}　{queue.proposal(t['report'])}？\n会先重查证据；有变化时本次决定作废。不会改动 ArtFlow。",parent=win): return
        for b in footer.winfo_children(): b.config(state="disabled")
        picker.config(state="disabled")
        status.set("核查并保存中…")
        task=pool.submit(queue.decide,t["id"],t["revision"],operation,note)
        def done():
            if not task.done():
                win.after(100,done)
                return
            picker.config(state="readonly")
            reload.config(state="normal")
            refresh(t["id"])
            try: status.set(task.result()["history"][-1]["action"])
            except ValueError as exc: status.set(str(exc))
            except Exception: status.set("无法完成核查，请确认数据源后刷新申请状态。")
        done()

    def button(label,fn):
        b=tk.Button(footer,text=label,command=fn,bg="#116953",fg="white",relief="flat",padx=10,pady=6)
        b.pack(side="left",padx=(0,8))
        return b
    def export():
        folder=queue.export(current[0])
        messagebox.showinfo("已保存至本机",str(folder/"处置交接.txt"),parent=win)
    reload=button("刷新列表",refresh)
    check=button("复查证据",lambda:handle("refresh"))
    approve=button("确认处理",lambda:handle("approve"))
    reject=button("驳回并记录原因",lambda:handle("reject"))
    save=button("保存交接记录",export)
    picker.bind("<<ComboboxSelected>>",show)
    refresh(selected)
