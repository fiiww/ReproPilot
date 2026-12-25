"""Paired local UI change benchmark. Keep incomplete runs separate from detected defects."""
import json
from concurrent.futures import ThreadPoolExecutor
from html import escape
from scout import ROOT,audit

CASES={"classic":"发现异常","compact":"发现异常","wizard":"发现异常","venue":"发现异常",
       "ambiguous":"无法判定","silent":"无法判定"}


def evaluate(case):
    layout,strategy=case
    result,folder=audit(layout,True,strategy)
    rows=[]
    def record(r,path,truth):
        ok=r["result"]==truth and (r["stop"]=="finished" if truth!="无法判定" else
            r["stop"]=={"silent":"missing second acknowledgement","ambiguous":"ambiguous"}[layout])
        rows.append(dict(layout=layout,strategy=r["strategy"],result=r["result"],ok=ok,
                         stop=r["stop"],seconds=r["seconds"],tokens=sum(r["tokens"]),path=path.name))
        print(layout,r["strategy"],r["stop"],ok,flush=True)
    record(result,folder,CASES[layout])
    if strategy=="model" and result["result"]=="发现异常":
        replay,path=audit(layout,False,"replay",route=result["route"])
        record(replay,path,"通过")
    return rows


def main():
    with ThreadPoolExecutor(max_workers=2) as pool:
        groups=pool.map(evaluate,[(k,s) for s in ("model","fixed","rules","hybrid") for k in CASES])
        rows=[row for group in groups for row in group]
    root=ROOT/"runs"
    (root/"scout.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
    page="""<!doctype html><meta charset=utf-8><title>预约改版回归 · ReproPilot</title>
<style>body{background:#f1f4f1;color:#163c34;max-width:960px;margin:5vh auto;font:16px/1.6 system-ui}
table{width:100%;background:white;border-collapse:collapse}td,th{padding:10px;border-bottom:1px solid #dedede;text-align:left}
a{color:#026858}.bad{background:#ffeadb}small{letter-spacing:3px}</style>
<small>REPROPILOT　 /　 UI CHANGE LAB</small><h1>预约流程改版后，哪些测试仍然有效？</h1>
<p>四个重复占用场景，两个必须停止的场景。点击页面名称查看逐步截图。复测使用修复版，其余策略使用故障版。</p>"""
    for strategy,name in [("fixed","原按钮名"),("rules","关键词规则"),("model","模型探索"),("hybrid","规则优先，模型补充"),("replay","修复后复测")]:
        group=[r for r in rows if r["strategy"]==strategy]
        page+=f'<h2>{name} · 符合预期 {sum(r["ok"] for r in group)}/{len(group)}</h2>'
        page+='<table><tr><th>页面</th><th>结论</th><th>停止原因</th><th>耗时</th><th>Tokens</th></tr>'
        for r in group:
            page+=f'<tr class="{"" if r["ok"] else "bad"}"><td><a href="{r["path"]}/report.html">{r["layout"]}</a></td><td>{r["result"]}</td><td>{escape(r["stop"])}</td><td>{r["seconds"]} s</td><td>{r["tokens"]}</td></tr>'
        page+='</table>'
    (root/"scout.html").write_text(page,encoding="utf8")
    return len(rows)==28 and all(r["ok"] for r in rows if r["strategy"] in ("model","replay","hybrid"))


if __name__=="__main__":
    raise SystemExit(not main())
