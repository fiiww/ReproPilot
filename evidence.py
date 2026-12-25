"""Read-only cross-check of browser regression traces and screenshots."""
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "runs"
APPS = {"shop":"网店预售","class":"速写课报名","artflow":"ArtFlow · 模拟接口"}
MODES = {"normal":"重复提交","bug":"重复占用","timeout":"首次响应丢失","unknown":"回查也失败"}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def build(root=ROOT, model=False):
    suffix="-model" if model else ""
    matrix = json.loads((root/f"matrix-browser{suffix}.json").read_text(encoding="utf8"))
    seen, sections, total, missed = set(), [], 0, 0
    for row in matrix["rows"]:
        app, mode = row["target"], row["mode"]
        key = (app,mode)
        check(key not in seen, "重复案例")
        seen.add(key)
        path = (root/row["trace"]).resolve()
        check(path.is_relative_to(root.resolve()), "轨迹路径越界")
        trace = json.loads(path.read_text(encoding="utf8"))
        check(not trace["offline"] and trace["model"]==matrix["model"], "运行环境不符")
        check((trace["target"],trace["mode"])==key and trace["stop"]=="finished",str(key))
        n = 1 if app=="class" else 2
        expected = [("observe",[0,0]),("submit",None if mode in ("timeout","unknown") else [1,n])]
        if mode in ("timeout","unknown"):
            expected.append(("observe",None if mode=="unknown" else [1,n]))
        if mode!="unknown":
            expected.append(("submit",[1,2*n if mode=="bug" else n]))
        check([(s["action"],s["state"]) for s in trace["steps"]]==expected,str(key))
        truth={"bug":"发现异常","unknown":"无法判定"}.get(mode,"通过")
        check(trace["result"]==row["result"]==truth,str(key))
        missed+=int(row["count_only"]!=truth)
        cards=[]
        for i, step in enumerate(trace["steps"],1):
            img=path.parent/f"{i}.png"
            check(step["image"]==img.name and img.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),str(img))
            total+=1
            url=escape(img.relative_to(root).as_posix())
            state=step["state"]
            label="未收到状态" if state is None else f"{state[0]} 条记录 · 占用 {state[1]}"
            action="提交" if step["action"]=="submit" else "读取"
            cards.append(f'<a href="{url}"><img loading="lazy" src="{url}">{i}　{action}　{label}</a>')
        sections.append(f'<details {"open" if mode=="bug" and app=="shop" else ""}><summary><b>{APPS[app]}</b><span>{MODES[mode]}</span><strong class="{mode}">{truth}</strong></summary><div>{"".join(cards)}</div></details>')
    check(seen=={(a,m) for a in APPS for m in MODES},"缺少测试组合")
    page="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>ReproPilot · 回归证据</title><style>
body{max-width:1030px;margin:5vh auto;padding:16px;background:#f5f7f6;color:#153340;font:16px/1.7 system-ui}
header{background:#103542;color:white;padding:28px;border-radius:16px;margin-bottom:25px}
h1{font-size:clamp(20px,4vw,32px);margin:8px 0}details{background:white;border-radius:12px;margin:9px 0;padding:14px}
summary{cursor:pointer;display:grid;grid-template-columns:1.4fr 1fr auto;gap:10px}strong,a{color:#08705a}
.bug{color:#bb4224}.unknown{color:#8b6406}div{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}a{flex:1;min-width:210px;text-decoration:none;font-size:14px}img{width:100%;display:block;margin-bottom:10px}
</style>"""
    strategy="模型决策" if matrix["model"] else "固定策略"
    page+=f"<header>REPROPILOT　/　{strategy}<h1>12 组结果符合预期 · {total} 张截图</h1>只看记录数会误判 {missed} 组。展开每行查看操作，点击截图放大。</header>"
    page+="<p>模拟故障和响应丢失。记录数与资源占用分别核对。回查失败时应停止写入并返回无法判定。ArtFlow 仅使用本地界面，未连接交易数据库。</p>"
    (root/f"evidence{suffix}.html").write_text(page+"".join(sections),encoding="utf8")
    print(len(seen),total,missed)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",action="store_true")
    build(model=parser.parse_args().model)
