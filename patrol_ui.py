"""Shift handover for operators. Refresh reads a whole new snapshot."""
import tkinter as tk
from tkinter import ttk,messagebox
from tkinter.scrolledtext import ScrolledText
import webbrowser
import patrol
import patrol_data


def build(parent,pool):
    paper,ink="#f7f5ee","#153e39"
    body=tk.Frame(parent,bg=paper,padx=18,pady=10)
    body.pack(fill="both",expand=True)
    def bar():
        row=tk.Frame(body,bg=paper)
        row.pack(fill="x",pady=3)
        return row
    def button(row,title,fn):
        w=tk.Button(row,text=title,bg="#116953",fg="white",relief="flat",padx=9,pady=4,command=fn)
        w.pack(side="left",padx=(0,7))
        return w
    def label(row,text,size=10):
        w=tk.Label(row,text=text,font=("Microsoft YaHei",size),bg=paper,fg=ink,anchor="w")
        w.pack(side="left")
        return w
    head=bar()
    label(head,"今天先处理什么？",16)
    source=label(bar(),"")
    choose=bar()
    seed=tk.StringVar()
    query=tk.StringVar(value="全部")
    button_demo=button(choose,"演示巡检",lambda:start(False))
    label(choose,"本机团号 ")
    number=tk.Entry(choose,textvariable=seed,width=8)
    number.pack(side="left",padx=(0,6))
    real=button(choose,"查该商家全部团",lambda:start(True))
    filters=ttk.Combobox(choose,textvariable=query,width=15,values=["全部","优先处理","付款","履约","库存","售后","同号"])
    filters.pack(side="left",padx=(0,7))
    apply=button(choose,"筛选",lambda:show())
    export=button(choose,"导出交接",lambda:save())
    totals=tk.Label(body,bg=ink,fg="white",anchor="w",font=("Microsoft YaHei",10),padx=10,pady=7)
    totals.pack(fill="x",pady=5)
    listing=bar()
    table=ttk.Treeview(listing,show="headings",columns=("level","kind","scope","action","count"),height=8,selectmode="browse")
    for key,title,width in zip(table["columns"],["优先级","领域","对象","待处理事项","关联单"],[95,65,135,280,60]):
        table.heading(key,text=title)
        table.column(key,width=width,minwidth=40)
    table.tag_configure("0",foreground="#a33916")
    table.tag_configure("1",foreground="#855211")
    scroll=ttk.Scrollbar(listing,orient="vertical",command=table.yview)
    table.config(yscrollcommand=scroll.set)
    scroll.pack(side="right",fill="y")
    table.pack(side="left",fill="both",expand=True)
    nav=bar()
    label(nav,"同一快照　")
    selected=ttk.Combobox(nav,state="readonly",width=20)
    selected.pack(side="left",padx=(0,6))
    inspect=button(nav,"调查关联单",lambda:inspect_order())
    back=button(nav,"事项依据",lambda:select())
    out=ScrolledText(body,height=9,relief="flat",font=("Microsoft YaHei",10),wrap="word",padx=10,pady=7,spacing3=3)
    out.pack(fill="both",expand=True)
    snap=None
    items=[]
    visible=[]
    applied=""

    def tell(msg):
        out.configure(state="normal")
        out.delete("1.0","end")
        out.insert("end",msg)
        out.configure(state="disabled")

    def clear():
        table.delete(*table.get_children())
        selected.set("")
        selected["values"]=()
        for w in (inspect,export,back): w.config(state="disabled")
        tell("")

    def select(*_):
        if not table.selection() or not visible: return
        x=visible[int(table.selection()[0])]
        selected.set("")
        selected["values"]=[f"订单 #{oid}" for oid in x.ids]
        if x.ids: selected.current(0)
        inspect.config(state="normal" if x.ids else "disabled")
        back.config(state="normal")
        tell(f"{x.target}　·　{x.title}\n{x.evidence}\n\n建议　{x.action}\n\n{patrol.SCOPE}")

    def inspect_order():
        if not table.selection() or selected.current()<0: return
        x=visible[int(table.selection()[0])]
        try: tell(patrol.detail(snap,x.ids[selected.current()]))
        except ValueError as exc: tell(str(exc))

    def show(*_):
        nonlocal visible,applied
        if not snap:return
        clear()
        visible=[]
        applied=query.get().strip()
        try: visible=patrol.filter_items(items,applied)
        except ValueError as e:
            totals.config(text="请检查筛选条件")
            tell(str(e))
            return
        totals.config(text=patrol.summary(snap,visible))
        for i,x in enumerate(visible):
            table.insert("","end",iid=str(i),values=(patrol.LEVELS[x.level],x.kind,x.target,x.title,len(x.ids)),tags=(str(x.level),))
        if visible:
            table.selection_set("0")
            select()
        else: tell("当前范围内没有匹配事项，请检查筛选条件。")
        export.config(state="normal")

    def save():
        if query.get().strip()!=applied:
            messagebox.showinfo("筛选尚未生效","请先点击筛选，再导出。")
            return
        try: path=patrol.save(snap,visible,applied)
        except OSError:
            messagebox.showerror("保存失败","请检查 runs 目录写入权限。")
            return
        if messagebox.askyesno("已保存至本机，未发送",f"{path}\n打开内部交接报告？"):
            webbrowser.open(path.as_uri())

    def start(live):
        nonlocal snap
        snap=None
        clear()
        totals.config(text="正在读取快照…")
        source.config(text="本机教学库 · 只读" if live else "合成演示")
        controls=(button_demo,real,apply,filters,number)
        for w in controls: w.config(state="disabled")
        def finish():
            nonlocal snap,items
            if not job.done():
                body.after(90,finish)
                return
            for w in controls: w.config(state="normal")
            try:
                snap=job.result()
                items=patrol.scan(snap)
            except Exception as exc:
                snap=None
                totals.config(text="本次未能完成巡检")
                tell(str(exc) if isinstance(exc,LookupError) else "请检查输入团号和本机教学库，未使用其他数据替代。")
                return
            source.config(text=f"{snap.label}　·　{snap.now:%Y-%m-%d %H:%M:%S} 数据源时间　·　处理前请重新巡检")
            show()
        value=seed.get().strip()
        job=pool.submit(patrol_data.load,int(value) if value.isascii() and value.isdigit() and len(value)<=19 else 0) if live else pool.submit(patrol_data.demo)
        finish()

    table.bind("<<TreeviewSelect>>",select)
    filters.bind("<<ComboboxSelected>>",show)
    filters.bind("<Return>",show)
    def invalidate(*_):
        nonlocal snap
        snap=None
        clear()
        totals.config(text="团号已改变，请重新巡检。")
        source.config(text="选择数据来源")
    seed.trace_add("write",invalidate)
    start(False)
