from html import escape
import json
from incident import BASE,compile_plan
from pathlib import Path


def render(folder):
    data=json.loads((folder/"trace.json").read_text(encoding="utf8"))
    rows=[]
    plan=compile_plan(data.get("events",BASE))
    for i,s in enumerate(data["steps"]):
        ui=s["ui"]
        db=s["db"]
        receipt=ui.get("receipt",{})
        http=str(receipt.get("status","—"))+(" · 丢弃回执" if receipt.get("dropped") else "")
        orders=" / ".join(f"#{o[0]} {escape(o[1])} × {o[2]}" for o in db["orders"]) or "—"
        held,boxes,minutes,log,active,pools=db["values"]
        response=f'<a href="{i}-response.png">请求后</a>' if i else ""
        expected="空团" if not i else f'HTTP {plan[i-1]["status"]} · {plan[i-1]["total"]} 盒'
        rows.append(f"""<tr><td>{escape(s["name"])}<br>{http}</td><td>{expected}</td><td>{orders}</td>
        <td>{ui["boxes"]} 盒 · {ui["minutes"]} 分</td><td>{boxes} 盒 · {minutes} 分</td>
        <td>{held} / {log} / {active}</td><td>{response} <a href="{i}.png">刷新后</a></td></tr>""")
    title="未取得完整快照"
    if rows:
        first=data["steps"][0]
        title=f'团 {first["ui"]["batch"]} · 池 {first["db"]["pool"]} · {escape(first["ui"]["ref"])}'
    html="""<!doctype html><meta charset=utf-8><title>ArtFlow · 导入验收</title>
<style>body{font:16px/1.65 system-ui;color:#183b39;background:#f6f4ed;margin:6vh auto;max-width:1320px;padding:16px}header{background:#113e3d;color:white;padding:24px;border-radius:14px}tr:hover{background:#edf6ef}th{background:#e1eee6}table{width:100%;background:white;border-collapse:collapse}td,th{padding:15px;text-align:left;border-bottom:1px solid #ddd}a{color:#0a7162}</style>"""
    html+=f"""<header>REPROPILOT　/　ARTFLOW　·　本地 MySQL 快照<h1>渠道导入验收 · {escape(data["result"])}</h1>{title}</header>
    <p>{escape(data.get("reason",""))} 每件消耗 1 盒及 15 分钟。每次请求后刷新并核对数据库，匹配预期才继续。丢弃回执由浏览器模拟。</p>
    <table><tr><th>步骤与响应</th><th>预期</th><th>数据库订单</th><th>页面剩余</th><th>池已占用</th><th>预占 / 流水 / 有效件数</th><th>截图</th></tr>
    {''.join(rows)}</table><p>仅反映执行时刻。未付款订单后续可能过期。<a href="trace.json">查看原始数据</a></p>"""
    (folder/"report.html").write_text(html,encoding="utf8")


if __name__=="__main__":
    import sys
    render(Path(sys.argv[1]))
