"""Local audit and CI: 0 clean, 1 failure, 2 incomplete."""
import argparse
import json
from pathlib import Path
from .cases import compare, demo,build


def read(path):
    raw=Path(path).read_text(encoding="utf-8-sig")
    try:
        item=json.loads(raw)
        return item if type(item)==list else [item]
    except json.JSONDecodeError:
        return [json.loads(line) for line in raw.splitlines() if line.strip()]


def gate(report):
    counts=report["counts"]
    if counts.get("fail") or counts.get("regression"): return 1
    if not report["cases"] or any(counts.get(k) for k in ("mixed","missing","new")): return 2
    if any(s.get("unfinished") or s.get("empty") for s in report["stats"]): return 2
    return 0


def main():
    p=argparse.ArgumentParser()
    p.add_argument("baseline",nargs="?")
    p.add_argument("candidate",nargs="?")
    p.add_argument("--demo",action="store_true")
    p.add_argument("--history",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.history:
        data=[r for f in a.history.glob("*/trace.json") if "decisions" in (r:=json.loads(f.read_text(encoding="utf8")))]
        _,stats=build(data)
        print(json.dumps(stats))
        return 0 if stats["unique"] else 2
    if a.demo: report=compare(**demo())
    elif a.baseline and a.candidate: report=compare(read(a.baseline),read(a.candidate))
    else: p.error("provide baseline and candidate files")
    if a.out: a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(report["counts"])
    return gate(report)


if __name__=="__main__":
    raise SystemExit(main())
