"""Export an executable regression test with frozen actions, no model and no user prompt."""
import argparse
import json
from pathlib import Path
from agent import ROOT, version, allowed, verify


def export(path):
    data=json.loads(path.read_text(encoding="utf8"))
    target,mode,offline=data["target"],data["mode"],data["offline"]
    if target not in ("shop","class","artflow") or data["version"]!=version(target,offline):
        raise ValueError("stale trace")
    steps=data["steps"]
    units=1 if target=="class" else 2
    n=data["repeats"]
    if data["stop"]!="finished" or not steps or data["result"]!=verify(steps,units,n):
        raise ValueError("invalid verdict")
    for i, step in enumerate(steps):
        if step["action"] not in allowed(steps[:i],units,n) or step["action"]=="finish":
            raise ValueError("illegal trace")
    if data["result"]=="无法判定" and mode!="unknown":
        raise ValueError("incomplete trace")
    case={k:data[k] for k in ("target","mode","offline","repeats","version","result")}
    case["steps"]=[(x["action"],x["state"]) for x in steps]
    output=ROOT/"runs"/("case_"+path.parent.name+".py")
    output.parent.mkdir(exist_ok=True)
    output.write_text("""import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent import experiment,version
case="""+repr(case)+"""
if case['version']!=version(case['target'],case['offline']):
    raise SystemExit('Source changed. Revalidate before updating this test.')
r,path=experiment(case['mode'],offline=case['offline'],target=case['target'],
                  repeats=case['repeats'],replay=[x[0] for x in case['steps']],goal='Frozen regression')
actual=[(x['action'],x['state']) for x in r['steps']]
print(r['result'],path)
raise SystemExit(int(r['stop']!='finished' or actual!=case['steps'] or r['result']!=case['result']))
""",encoding="utf8")
    return output


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("trace",type=Path)
    print(export(parser.parse_args().trace))
