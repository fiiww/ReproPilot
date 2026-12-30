"""Compare the same frozen teaching cases. Offline by default; never writes to ArtFlow."""
import argparse
import json
import os
from pathlib import Path
from html import escape
from order_loop import LABELS
from tempfile import mkdtemp
from time import monotonic
import investigation as inv
import review_queue as queue

# Expected tools are a set, not a prescribed sequence.
CASES=[
    ("复合反馈",inv.EXAMPLES[2]+"，导入也没回音","orders receipts stock recheck","复测时仍有差异"),
    ("同号改量",inv.EXAMPLES[0]+"，查库存","orders receipts stock","导入曾被拒绝"),
    ("跨渠道",inv.EXAMPLES[1]+"直播，查回执","orders receipts stock","其他渠道"),
    ("仅页面异常",inv.EXAMPLES[2],"orders stock recheck receipts","页面与接口"),
    ("丢回执追加核查","第19团网店单号 RP9ac80beb 2件，导入超时","orders receipts stock","回执丢失"),
    ("错渠道","第19团直播单号 RP9ac80beb 2件，查库存","orders","没有查到"),
]


def validate(r,expected,finding,hold):
    steps=r["trace"]["steps"]
    names=[s["tool"] for s in steps]
    return (sorted(names)==sorted(expected.split()) and names[0]=="orders"
            and all(s["tool"] in s["allowed"] for s in steps)
            and finding in inv.render(r) and bool(r["issues"])==hold)


def compare(folder,ask=None):
    out=dict(mode="rules" if ask is None else "comparison",requests=0,results=[])
    def flush():
        (folder/"report.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf8")
    def limited(prompt,data):
        if out["requests"]>=6: raise ValueError("budget")
        out["requests"]+=1
        flush()
        return ask(prompt,data)
    for name,text,required,finding in CASES:
        c=inv.extract(text)
        baseline=inv.run(c)
        hold=name not in ("跨渠道","丢回执追加核查")
        started=monotonic()
        r=inv.run(c,ask=limited if ask else None)
        elapsed=round(monotonic()-started,3)
        db=folder/(str(len(out["results"]))+".sqlite")
        key=queue.create(r,False,db)
        saved=queue.decide(key,1,"approve",path=db)
        trace=r["trace"]
        consistent=queue.signature(baseline)==queue.signature(r)
        ok=(validate(r,required,finding,hold) and validate(baseline,required,finding,hold)
            and consistent and saved["state"]==(queue.HOLD if hold else "已撤销重复申请"))
        out["results"].append(dict(name=name,passed=ok,same_evidence=consistent,
            baseline=[s["tool"] for s in baseline["trace"]["steps"]],
            actual=[s["tool"] for s in trace["steps"]],seconds=elapsed,
            calls=trace["calls"],outcome=saved["state"],evidence=r["evidence"],issues=r["issues"]))
        flush()
        if any(x["status"]!="ok" for x in trace["calls"]): break
    return out


def render(folder):
    """Regenerate a human-readable comparison locally without repeating API calls."""
    report=json.loads((folder/"report.json").read_text(encoding="utf8"))
    rows=report["results"]
    tokens=sum(x["tokens"] or 0 for r in rows for x in r["calls"])
    label="教学快照 · 模型辅助与规则对照" if report["mode"]=="comparison" else "教学快照 · 免费规则复测"
    title=f"{label}　{sum(r['passed'] for r in rows)}/{len(CASES)} 项符合预期"
    html="""<!doctype html><html lang="zh"><meta charset="utf-8"><title>订单调查 · 对照实验</title>
<style>body{font:16px/1.65 system-ui;background:#f6f4ed;color:#173e37;max-width:960px;margin:5vh auto;padding:0 18px}
header,details{border-radius:14px;background:white;padding:18px 24px;margin:14px 0}
header{background:#153e39;color:white}h1{font-size:23px}summary{cursor:pointer;font-weight:600}a{color:#146856}
small{color:#477162}li{margin-bottom:5px}</style>"""
    html+=f"""<header>REPROPILOT　/　多步调查<h1>{title}</h1>模型请求 {report['requests']} 次 · 已知用量 {tokens} tokens</header>
<p>展开每个案例查看核查顺序和证据。验收检查所需工具、业务事实和本机申请结果。模型只对有多个选项的步骤排序，不能批准补单。单次教学演练不代表线上效果。</p>"""
    for r in rows:
        path=lambda steps:escape(" → ".join(LABELS[s] for s in steps))
        html+=f"""<details><summary>{escape(r['name'])}　·　{escape(r['outcome'])}　·　{'符合预期' if r['passed'] else '需复查'}</summary>
<p>规则路径　{path(r['baseline'])}<br>实测路径　{path(r['actual'])}</p>
<small>模型请求 {len(r['calls'])} 次　·　{'同一份业务证据' if r['same_evidence'] else '证据有差异'}</small><ul>"""
        html+="".join("<li>"+escape(item)+"</li>" for item in r["evidence"]+r["issues"])
        html+="</ul></details>"
    (folder/"report.html").write_text(html+'<a href="report.json">查看原始记录</a></html>',encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--paid",action="store_true",help="at most 6 DeepSeek Flash calls, archived cases only")
    args=parser.parse_args()
    send=None
    if args.paid:
        import model_client
        if not model_client.configured_key(): parser.error("缺少密钥")
        os.environ["DEEPSEEK_MODEL"]="deepseek-flash"
        send=model_client.ask
    base=Path(__file__).parent/"runs"
    base.mkdir(exist_ok=True)
    folder=Path(mkdtemp(dir=base,prefix="order-loop-"))
    print(folder,flush=True)
    result=compare(folder,send)
    render(folder)
    print("requests",result["requests"])
    for row in result["results"]:
        print(row["name"],row["passed"],row["actual"],[(x["status"],x["tokens"]) for x in row["calls"]])
    raise SystemExit(0 if len(result["results"])==len(CASES) and all(
        row["passed"] and all(x["status"]=="ok" for x in row["calls"]) for row in result["results"]) else 1)
