"""Local baseline. Python owns decisions, the browser worker only executes allowed actions."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parent
EXPECTED = [[0, 0], [1, 2], [1, 2]]


def verify(states):
    if len(states) != 3 or states[:2] != EXPECTED[:2]:
        return "无法判定"
    return "通过" if states[-1] == EXPECTED[-1] else "发现异常"


def run(mode, offline=False):
    folder = Path(mkdtemp(prefix=mode+"-", dir=ROOT/"runs"))
    env = {k:v for k,v in os.environ.items() if not any(word in k for word in ("KEY","TOKEN","PASSWORD"))}
    if (ROOT/"runs/browsers").exists():
        env.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(ROOT/"runs/browsers"))
        env.setdefault("REPRO_BROWSER","chromium")
    if not (ROOT/"node_modules/playwright").exists():
        local = next(ROOT.parent.glob("outputs/opensource_selection_*/sources/interview-guide/frontend/node_modules/.pnpm/node_modules/playwright"), None)
        if local:
            env.setdefault("REPRO_PW", str(local))
    trace = []
    with subprocess.Popen(["node", ROOT/("offline.cjs" if offline else "driver.cjs"), mode], cwd=folder, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        try:
            for action in ("observe", "submit", "submit"):
                print(action, file=proc.stdin, flush=True)
                raw = proc.stdout.readline()
                if not raw:
                    break
                state = json.loads(raw)
                trace.append(dict(action=action, state=state, screenshot=None if offline else f"{len(trace)+1}.png"))
                if state != EXPECTED[len(trace)-1]:
                    break
            if raw and proc.poll() is None:
                print("stop", file=proc.stdin, flush=True)
        except BrokenPipeError:
            pass
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    result = verify([step["state"] for step in trace]) if not proc.returncode else "无法判定"
    (folder/"trace.json").write_text(json.dumps(dict(mode=mode, result=result, steps=trace), ensure_ascii=False, indent=2), encoding="utf8")
    return result, trace, folder.name


if __name__ == "__main__":
    (ROOT/"runs").mkdir(exist_ok=True)
    html = """<!doctype html><meta charset=utf-8><title>ReproPilot 验证报告</title>
    <style>body{max-width:1100px;margin:5% auto;padding:16px;color:#14384c;font:17px system-ui}section{display:flex;flex-wrap:wrap;gap:1%}a{flex:1;min-width:240px;color:#07695c;text-decoration:none}img{width:100%}h2{margin-top:42px}</style>
    <small>REPROPILOT　 /　 本地实验 01</small><h1>订单只建一次，包装盒也只扣一次吗？</h1>
    <p>同一订单提交两次。预期最终只有 1 笔订单，占用 2 个包装盒。点击截图可放大。</p>"""
    offline = "--offline" in sys.argv
    html += "<p>离线模拟 · 执行测试页脚本，未启动浏览器。</p>" if offline else "<p>Playwright · Edge</p>"
    ok = True
    for mode, name, target in [("normal","正常版","通过"),("bug","故障版","发现异常")]:
        result, trace, folder = run(mode, offline)
        print(name, result, trace)
        ok &= result == target
        html += f"<h2>{name} · {result}</h2><section>"
        for label, step in zip(["提交前","首次提交","重复提交"],trace):
            orders, boxes = step["state"]
            if offline:
                html += f'<a href="{folder}/trace.json" style="padding:18px;background:#edf4f5;border-radius:12px">{label}<h2>{orders} 单 / {boxes} 盒</h2>查看轨迹 ↗</a>'
                continue
            src = folder+"/"+step["screenshot"]
            html += f'<a href="{src}"><img src="{src}">{label} · {orders} 单 / {boxes} 盒</a>'
        html += "</section>"
    (ROOT/"runs"/("offline.html" if offline else "report.html")).write_text(html.replace("点击截图可放大。","" if offline else "点击截图可放大。"), encoding="utf8")
    raise SystemExit(0 if ok else 1)
