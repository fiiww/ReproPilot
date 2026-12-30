"""Run one reviewed cleanup plan across isolated contexts, no model requests."""
import json
from html import escape
from pathlib import Path
from tempfile import mkdtemp
import todo

CASES=[
    ("原版对照",False,"normal","通过"),
    ("回执丢失",False,"lost","通过"),
    ("回执和复查都丢失",False,"blind","无法判定"),
    ("清理误删",True,"normal","发现偏差"),
    ("误删且回执丢失",True,"lost","发现偏差"),
]


def audit(actions,r):
    """Check tool order independently of the reported verdict."""
    clear=actions.index("clear")+1
    unknown=r["ack"]=="blind"
    bad=r["injected"] and not unknown
    limit=clear if unknown or bad else len(actions)
    expected=[]
    for i,op in enumerate(actions[:limit],1):
        lost=op=="clear" and r["ack"]!="normal"
        expected.append((i,op,"unknown" if lost else "ok"))
        if lost: expected.append((i,"inspect","unknown" if unknown else "ok"))
    seen=[(e["step"],e["tool"],e["outcome"]) for e in r["events"]]
    states=todo.predict(actions)
    steps=r["steps"]
    if seen!=expected or len(steps)!=limit-int(unknown): return False
    for i,s in enumerate(steps):
        diff=todo.compare(states[i],s["actual"])
        if s["action"]!=actions[i] or s["diff"]!=diff or diff!=(["saved"] if bad and i+1==clear else []):
            return False
    if unknown or bad: return not r["path"] and r["final"] is None
    return r["path"] and r["final"]==states[-1]


def suite(actions,goal,source="rules",tokens=0):
    todo.check_cleanup(actions)
    root=Path(mkdtemp(dir=todo.ROOT/"runs",prefix="cleanup-"))
    rows=[]
    for name,loss,ack,target in CASES:
        r,path=todo.run(actions,loss,ack=ack,source="replay",tokens=0,goal=goal)
        ok=r["result"]==target and audit(actions,r)
        rows.append(dict(name=name,ok=ok,target=target,folder=path.name,**r))
    data=dict(goal=goal,source=source,tokens=tokens,actions=actions,rows=rows)
    (root/"suite.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
    body="""<!doctype html><meta charset=utf-8><title>ReproPilot · 清理回归</title>
<style>body{max-width:1060px;margin:5vh auto;padding:24px;background:#f7f5ee;color:#173e37;font:16px/1.7 system-ui}
header{background:#123f37;color:white;padding:24px;border-radius:16px}table{width:100%;background:white;border-collapse:collapse}
td,th{padding:12px;text-align:left;border-bottom:1px solid #ddd}a{color:#126458}.fail{background:#ffd6ba}</style>"""
    body+=f"""<header>REPROPILOT　/　隔离浏览器 · 故障注入<h1>{escape(goal)}</h1>
计划来源 {escape(source)}　规划用量 {tokens} tokens　同计划执行五次，不重复调用模型</header>
<p>核验检查动作顺序、只读恢复、停止位置和可见业务状态。符合预期的安全停止也能通过核验，业务结果仍然未知。</p>
<table><tr><th>场景与证据</th><th>业务判断</th><th>工具次数</th><th>耗时 / 秒</th><th>核验</th></tr>"""
    for r in rows:
        body+=f"""<tr class="{'ok' if r['ok'] else 'fail'}"><td><a href="../{r['folder']}/report.html">{r['name']}</a></td>
<td>{r['reason']}</td><td>{len(r['events'])}</td><td>{r['seconds']}</td><td>{'符合' if r['ok'] else '复查'}</td></tr>"""
    body+="""</table><p>排查顺序　先核对清理前的未完成项，再看清理后存储。若可见列表为空但存储仍在，切回全部并刷新确认。若存储少了记录，先检查清理写入路径。注入仅用于验证检测能力。</p>
<a href="suite.json">计划与逐步证据</a>"""
    (root/"report.html").write_text(body,encoding="utf8")
    return all(r["ok"] for r in rows),root


if __name__=="__main__":
    import sys
    goal=" ".join(sys.argv[1:]) or todo.GOAL
    ok,path=suite(todo.local_plan(goal),goal)
    print(ok,path)
    raise SystemExit(0 if ok else 1)
