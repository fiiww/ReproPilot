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
        api=ui.get("view")
        api_text=f"{api[0]} 盒 · {api[1]} 分" if api else "未采集"
        rows.append(f"""<tr><td>{escape(s["name"])}<br>{http}</td><td>{expected}</td><td>{orders}</td>
        <td>{ui["boxes"]} 盒 · {ui["minutes"]} 分</td><td>{api_text}</td><td>{boxes} 盒 · {minutes} 分</td>
        <td>{held} / {log} / {active}</td><td>{response} <a href="{i}.png">刷新后</a></td></tr>""")
    title="未取得完整快照"
    if rows:
        first=data["steps"][0]
        title=f'团 {first["ui"]["batch"]} · 池 {first["db"]["pool"]} · {escape(first["ui"]["ref"])}'
    html="""<!doctype html><meta charset=utf-8><title>ArtFlow · 导入验收</title>
<style>body{font:16px/1.65 system-ui;color:#183b39;background:#f6f4ed;margin:6vh auto;max-width:1320px;padding:16px}header{background:#113e3d;color:white;padding:24px;border-radius:14px}tr:hover{background:#edf6ef}th{background:#e1eee6}table{width:100%;background:white;border-collapse:collapse}td,th{padding:15px;text-align:left;border-bottom:1px solid #ddd}a{color:#0a7162}</style>"""
    verdict={"通过":"本次未发现偏差","核对失败":"发现偏差","无法判定":"证据不足"}[data["result"]]
    source="演练 · 人工注入页面少显示两盒" if data.get("injected") else "本地教学环境"
    lines=[f"# {source} · {verdict}",title,""]
    evidence=""
    if "failed_at" in data:
        i=data["failed_at"]
        headline=f"首次偏差 · 第 {i} 步 · {data['steps'][i]['name']}"
        lines.extend([headline,data["reason"],data["diagnosis"]])
        for d in data["steps"][i]["diff"]:
            lines.append(f"{d['layer']} · {d['field']}　预期 {d['expected']}，实际 {d['actual']}")
        if "recheck" in data:
            again=data["recheck"]["ui"]
            lines.append(f"只读回查 · 页面剩余 {again['boxes']} 盒，接口剩余 {again['view'][0]} 盒")
        evidence='<section style="background:#fff2da;padding:16px;margin-top:14px">'+''.join(
            '<div>'+escape(t)+'</div>' for t in lines[3:])+'</section>'
        if "recheck" in data:
            evidence+='<a href="recheck.png">查看回查截图</a>'
    if "planner" in data:
        meta=data["planner"]
        costs=meta["tokens"]+sum(t["tokens"] for t in meta["tools"])
        notes=["计划检查 · "+"、".join(meta["covered"])+f"　/　{costs} tokens"]
        if meta["lost_first"]: notes.append("演练 · 浏览器在首步丢弃响应")
        if "interrupted_at" in meta:
            notes.append("冻结写入后，模型选择的工具")
            for tool in meta["tools"]:
                label={"ledger":"核对数据库","refresh":"刷新页面和查询接口","stop":"停止"}[tool["tool"]]
                notes.append(label+(" · 一致" if tool.get("matched") else " · 未确认"))
            notes.append("已恢复原计划" if meta.get("resumed") else "未恢复写入")
        evidence+='<section style="padding:16px;background:#e1eee6;margin-top:12px">'+'<br>'.join(map(escape,notes))+'</section>'
        lines.extend(notes)
    lines+=["","## 实际执行记录"]+[f"{i}. {s['name']} [截图]({i}.png)" for i,s in enumerate(data["steps"])]
    lines+=["","[完整计划](plan.json) · [证据](trace.json)"]
    (folder/"issue.md").write_text("\n\n".join(lines),encoding="utf8")
    html+=f"""<header>REPROPILOT　/　ARTFLOW　·　{source}<h1>{verdict}</h1>{title}</header>{evidence}
    <p>{escape(data.get("reason",""))} 每件消耗 1 盒及 15 分钟。每次请求后刷新并核对数据库，匹配预期才继续。丢弃回执由浏览器模拟。</p>
    <table><tr><th>步骤与响应</th><th>预期</th><th>数据库订单</th><th>页面剩余</th><th>接口剩余</th><th>池已占用</th><th>预占 / 流水 / 有效件数</th><th>截图</th></tr>
    {''.join(rows)}</table><p>仅反映执行时刻。未付款订单后续可能过期。<a href="trace.json">查看原始数据</a> · <a href="issue.md">排查记录</a></p>"""
    (folder/"report.html").write_text(html,encoding="utf8")


if __name__=="__main__":
    import sys
    render(Path(sys.argv[1]))
