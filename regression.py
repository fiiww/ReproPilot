"""Reproducible matrix; run with --browser to include both extra applications."""
import argparse
import json
from agent import ROOT, experiment


def run(browser=False, model=False, workers=1):
    rows = []
    expected = {"normal":"通过", "bug":"发现异常", "timeout":"通过", "unknown":"无法判定"}
    targets = ["shop","class","artflow"] if browser else ["shop"]
    cases = [(target,mode,truth) for target in targets for mode,truth in expected.items()]

    def evaluate(case):
        target,mode,truth = case
        r, path = experiment(mode, offline=not browser, model=model, target=target)
        steps = r["steps"]
        states = [s["state"] for s in steps]
        count_only = ("通过" if states and states[-1] and states[-1][0] == 1
                      else "无法判定")
        writes = sum(s["action"]=="submit" for s in steps)
        ok = (r["result"] == truth and r["stop"]=="finished"
              and writes == (1 if mode=="unknown" else 2))
        row = dict(target=target,mode=mode,ok=ok,result=r["result"],truth=truth,
                         count_only=count_only,seconds=r["seconds"],tokens=sum(r["tokens"]),
                         trace=path.name+"/trace.json")
        print(target,mode,r["result"],ok,flush=True)
        return row

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(evaluate,cases))
    report = dict(workers=workers,rows=rows,model=model,passed=sum(x["ok"] for x in rows),
                  seconds=round(sum(x["seconds"] for x in rows),3),
                  tokens=sum(x["tokens"] for x in rows),
                  mistakes={k:sum(x[k]!=x["truth"] for x in rows) for k in ("result","count_only")})
    (ROOT/"runs"/("matrix"+("-browser" if browser else "")+("-model" if model else "")+".json")).write_text(
        json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    return report["passed"]==len(rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser",action="store_true")
    parser.add_argument("--model",action="store_true")
    parser.add_argument("--workers",type=int,choices=[1,2,3],default=1)
    args=parser.parse_args()
    raise SystemExit(not run(args.browser,args.model,args.workers))
