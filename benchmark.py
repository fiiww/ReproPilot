"""Audit two full runs before comparing their outcomes, latency and usage."""
import json
from statistics import median
from math import ceil
from agent import ROOT, version
from evidence import build


def summarize(model):
    root = ROOT / "runs"
    suffix = "-model" if model else ""
    matrix = json.loads((root/f"matrix-browser{suffix}.json").read_text(encoding="utf8"))
    if matrix["model"] != model:
        raise ValueError("strategy mismatch")
    build(root, model)
    rows = matrix["rows"]
    times, tokens, browsers, models = [], 0, set(), set()
    for row in rows:
        trace = json.loads((root/row["trace"]).read_text(encoding="utf8"))
        if trace["version"] != version(row["target"],False):
            raise ValueError("stale trace " + row["trace"])
        if model and not trace["tokens"]:
            raise ValueError("missing model calls")
        times.append(trace["seconds"])
        tokens += sum(trace["tokens"])
        browsers.add(trace["browser"])
        models.add(trace["model_id"])
    times.sort()
    bugs = [r for r in rows if r["mode"]=="bug"]
    healthy = [r for r in rows if r["mode"] in ("normal","timeout")]
    return dict(strategy="DeepSeek" if model else "固定策略",model=list(models),browser=list(browsers),
                workers=matrix.get("workers",1),cases=len(rows),passed=sum(r["ok"] for r in rows),
                false_positive=sum(r["result"]=="发现异常" for r in healthy),healthy=len(healthy),
                missed=sum(r["result"]!="发现异常" for r in bugs),bugs=len(bugs),
                count_only_missed=sum(r["count_only"]!="发现异常" for r in bugs),
                p50=round(median(times),3),p95=times[ceil(.95*len(times))-1],tokens=tokens)


if __name__=="__main__":
    summaries=[summarize(False),summarize(True)]
    result=json.dumps(summaries,ensure_ascii=False,indent=2)
    (ROOT/"runs/comparison.json").write_text(result,encoding="utf8")
    print(result)
