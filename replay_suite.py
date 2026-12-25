"""Replay every recorded model case using no credentials. Run from the project root."""
import json
import subprocess
import sys
from agent import ROOT
from export_case import export


def main():
    root=ROOT/"runs"
    rows=json.loads((root/"matrix-browser-model.json").read_text(encoding="utf8"))["rows"]
    if len(rows)!=12:
        raise ValueError("expected 12 runs")
    for row in rows:
        trace=(root/row["trace"]).resolve()
        if not trace.is_relative_to(root) or trace.name!="trace.json":
            raise ValueError("unexpected path")
        script=export(trace)
        subprocess.run([sys.executable,"-X","utf8",str(script)],check=True,timeout=110)
    print("12/12 reproduced")


if __name__=="__main__":
    main()
