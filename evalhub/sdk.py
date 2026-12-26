"""Dependency-free trace emitter and CI client. No inputs, tool arguments or replies captured."""
import json
import os
import urllib.request
from pathlib import Path


class Recorder:
    def __init__(self,scenario,goal):
        self.data=dict(scenario=scenario,goal=goal,spans=[])

    def event(self,action,tool="agent",outcome="ok",forced=False):
        self.data["spans"].append(dict(action=action,tool=tool,outcome=outcome,forced=forced))
        return self

    def append(self,path):
        with Path(path).open("a",encoding="utf8") as f:
            f.write(json.dumps(self.data,ensure_ascii=False)+"\n")


def from_messages(scenario,goal,messages,actions,outcomes):
    """OpenAI Chat Completions, serial calls only. Outcomes keyed by tool_call_id."""
    trace=Recorder(scenario,goal)
    pending=None
    seen=set()
    for m in messages:
        if m["role"]=="assistant":
            if pending: raise ValueError("missing tool result")
            calls=m.get("tool_calls",[])
            if not calls:
                trace.event("finish")
            elif len(calls)==1:
                call=calls[0]
                tool=call["function"]["name"]
                pending=call["id"]
                if not pending or pending in seen: raise ValueError("missing or duplicate tool_call_id")
                seen.add(pending)
            else: raise ValueError("parallel calls require an explicit adapter")
        elif m["role"]=="tool":
            if not pending or m["tool_call_id"]!=pending: raise ValueError("unmatched tool result")
            trace.event(actions[tool],tool,outcomes[pending])
            pending=None
    if pending: raise ValueError("missing tool result")
    return trace.data


def upload(title,a,b):
    endpoint=os.getenv("RP_ENDPOINT","http://127.0.0.1:8765")
    body=json.dumps(dict(title=title,a=a,b=b)).encode()
    req=urllib.request.Request(endpoint.rstrip("/")+"/api/suites",body,
        {"Content-Type":"application/json","Authorization":"Bearer "+os.environ["RP_KEY"]})
    with urllib.request.urlopen(req,timeout=30) as result:
        return json.load(result)
