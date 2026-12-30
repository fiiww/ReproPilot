"""Audit historical logs only. No API or execution of historical actions."""
from collections import Counter
import json
from pathlib import Path

ROOT=Path(__file__).parent/"runs"


def load(p):
    return json.loads(p.read_text(encoding="utf8"))


def audit():
    rows=load(ROOT/"matrix-browser-model.json")["rows"]
    counts=Counter()
    seen=set()
    for row in rows:
        d=load(ROOT/row["trace"])
        key=d["target"],d["mode"]
        if (key in seen or not d["model"] or d["offline"] or d["stop"]!="finished"
                or key!=(row["target"],row["mode"]) or d["result"]!=row["result"]
                or len(d["tokens"])!=len(d["decisions"]) or sum(d["tokens"])!=row["tokens"]):
            raise ValueError(row["trace"])
        seen.add(key)
        counts["matches"]+=d["result"]==row["truth"]
        counts["inconclusive"]+=d["result"]=="无法判定"
        counts["count_only_errors"]+=row["count_only"]!=row["truth"]
        for c,t in zip(d["decisions"],d["tokens"]):
            kind="forced" if len(c["allowed"])==1 else "choice"
            counts[kind]+=1
            counts[kind+"_tokens"]+=t
            counts["blocked"]+=c["action"] not in c["allowed"]
    stops=Counter()
    failures=[]
    for p in sorted(ROOT.glob("*/trace.json")):
        d=load(p)
        if not d.get("tokens") or d.get("model") is not True or "decisions" not in d: continue
        stops[d["stop"]]+=1
        if d["stop"]!="finished":
            failures.append(dict(folder=p.parent.name,stop=d["stop"],mode=d["mode"],
                                 last=d["decisions"][-1:] ))
    return dict(matrix=len(seen),**counts,all_versions=stops,failures=failures)


if __name__=="__main__":
    print(json.dumps(audit(),ensure_ascii=False,indent=2))
