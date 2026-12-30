"""Bounded function calling for local regression experiments."""
import argparse
import hashlib
import json
import os
import queue
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parent
ACTIONS = ("observe", "submit", "finish")
GOAL = "核对同一订单连续提交两次后是否仍是一单、占用两盒"


def decide(goal, steps, usage, units=2, repeats=2):
    functions = [dict(type="function", function=dict(name=name, description=desc,
                 parameters={"type":"object","properties":{},"additionalProperties":False}))
                 for name,desc in zip(ACTIONS, ["只读回查状态","提交当前测试订单一次","结束并交给独立验证器"])]
    prompt = ("只通过一次工具调用选择下一步，先观察初始状态。按用户要求重复提交同一订单，"
              "目标是指定次数提交，每次提交自动返回状态。超时只能先观察，不能补发。"
              "回查为[1,目标用量]时首次写入已确认，此时必须按测试计划下一次submit。"
              "状态为[订单数,资源占用]。完成指定次数或状态异常时调用finish。")
    prompt += f" 目标提交{repeats}次，目标用量{units}。已提交次数："+str(sum(s["action"]=="submit" for s in steps))+"；本轮允许动作："+str(allowed(steps,units,repeats))+"。无需额外观察。"
    payload = dict(model=os.getenv("DEEPSEEK_MODEL","deepseek-flash"),tools=functions,
                   messages=[dict(role="system",content=prompt),dict(role="user",content=goal+"\n"+json.dumps(steps))],
                   thinking={"type":"disabled"},max_tokens=512,temperature=0)
    req = urllib.request.Request("https://api.deepseek.com/chat/completions",json.dumps(payload).encode(),
            {"Content-Type":"application/json","Authorization":"Bearer "+os.environ["DEEPSEEK_API_KEY"]})
    with urllib.request.urlopen(req,timeout=20) as response:
        obj=json.load(response)
    usage.append(obj.get("usage",{}).get("total_tokens",0))
    calls=obj["choices"][0]["message"].get("tool_calls") or []
    if len(calls)!=1 or json.loads(calls[0]["function"]["arguments"])!={}:
        raise ValueError("expected one parameterless function call")
    return calls[0]["function"]["name"]


def verify(steps, units=2, repeats=2):
    writes=0
    if not steps or steps[0].get("action")!="observe" or steps[0].get("state")!=[0,0]:
        return "无法判定"
    for step in steps:
        writes += int(step["action"]=="submit")
        if step.get("state") is None:
            continue
        if writes==1 and step["state"]!=[1,units]:
            return "无法判定"
        if writes>=2 and step["state"]!=[1,units]:
            return "发现异常"
    if writes!=repeats or not steps[-1].get("state"):
        return "无法判定"
    return "通过" if steps[-1]["state"]==[1,units] else "发现异常"


def allowed(steps, units=2, repeats=2):
    if not steps:
        return ["observe"]
    if steps[-1]["state"] is None:
        return ["observe"] if steps[-1]["action"]=="submit" else ["finish"]
    writes=sum(x["action"]=="submit" for x in steps)
    if writes>=repeats or steps[-1]["state"]!=([1,units] if writes else [0,0]):
        return ["finish"]
    return ["submit","finish"]


def version(target,offline):
    files=["agent.py","offline.cjs" if offline else "driver.cjs",{"shop":"fixture.html","class":"class.html","artflow":"artflow.cjs"}[target]]
    if target=="artflow":
        files.append("../mall/mall-portal/src/main/resources/static/art/studio.html")
    return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in files}


def experiment(mode, offline=True, model=False, goal=GOAL, replay=None, policy=None, target="shop", repeats=2, skip_forced=False):
    if repeats not in (2,3,4): raise ValueError("invalid repeats")
    if mode=="renamed" and (offline or target=="artflow"): raise ValueError("requires shop/class browser")
    if model and not os.getenv("DEEPSEEK_API_KEY"):
        raise ValueError("DEEPSEEK_API_KEY is required")
    if target not in ("shop","class","artflow") or mode not in ("normal","bug","timeout","unknown","renamed"):
        raise ValueError("invalid experiment")
    if offline and target!="shop": raise ValueError("use --browser")
    units=1 if target=="class" else 2
    if target=="artflow" and goal==GOAL: goal="在 ArtFlow 中导入同一订单两次，应只有一条订单并占用两盒"
    if target=="class" and goal==GOAL: goal="重复报名两次，只应生成一条报名记录并占一个座位"
    started=time.monotonic()
    (ROOT/"runs").mkdir(exist_ok=True)
    folder=Path(mkdtemp(prefix=mode+"-",dir=ROOT/"runs"))
    steps, usage, decisions = [], [], []
    report=dict(skip_forced=skip_forced,model_id=os.getenv("DEEPSEEK_MODEL","deepseek-flash") if model else None,repeats=repeats,target=target,version=version(target,offline),mode=mode,offline=offline,model=model,goal=goal,steps=steps,tokens=usage,
                decisions=decisions,stop="budget",result="无法判定")
    def save():
        tmp=folder/"trace.tmp"
        tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        tmp.replace(folder/"trace.json")
    env={k:v for k,v in os.environ.items() if "KEY" not in k and "TOKEN" not in k and "PASSWORD" not in k}
    if (ROOT/"runs/browsers").exists():
        env.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(ROOT/"runs/browsers"))
        env.setdefault("REPRO_BROWSER","chromium")
    report["browser"]=None if offline else env.get("REPRO_BROWSER","msedge")
    cmd=["node",str(ROOT/("offline.cjs" if offline else "driver.cjs")),mode,target]
    if not offline and not (ROOT/"node_modules/playwright").exists():
        pw=next(ROOT.parent.glob("outputs/opensource_selection_*/sources/interview-guide/frontend/node_modules/.pnpm/node_modules/playwright"),None)
        if pw:
            env.setdefault("REPRO_PW",str(pw))
    proc=subprocess.Popen(cmd,cwd=folder,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          text=True,encoding="utf8")
    inbox=queue.Queue()
    def reader():
        for line in proc.stdout:
            inbox.put(line)
        inbox.put(None)
    threading.Thread(target=reader,daemon=True).start()
    try:
        for i in range(7):
            if time.monotonic()-started>90 or sum(usage)>8000:
                break
            legal=allowed(steps,units,repeats)
            if policy:
                action=policy(steps)
            elif replay is not None:
                action=replay[i] if i<len(replay) else "finish"
            elif model and skip_forced and len(legal)==1:
                action=legal[0]
            elif model:
                try:
                    action=decide(goal,steps,usage,units,repeats)
                except (ValueError,KeyError,IndexError,TypeError):
                    decisions.append(dict(error="invalid function call"))
                    if sum("error" in d for d in decisions)>1:
                        raise
                    continue
            else:
                action=legal[0]
            origin="policy" if policy else "replay" if replay is not None else "model" if model and not (skip_forced and len(legal)==1) else "rule"
            decisions.append(dict(action=action,allowed=legal,origin=origin))
            if action not in legal:
                report["stop"]="blocked"
                break
            if action=="finish":
                report.update(result=verify(steps,units,repeats),stop="finished")
                break
            steps.append(dict(action=action,state=None))
            save()
            print(action,file=proc.stdin,flush=True)
            raw=inbox.get(timeout=20)
            if raw is None:
                raise RuntimeError("driver stopped")
            state=json.loads(raw)
            if not isinstance(state,list) or len(state)!=2 or not all(type(x) is int and x>=0 for x in state):
                raise ValueError("invalid observation")
            if (mode in ("timeout","unknown") and len(steps)==2) or (mode=="unknown" and len(steps)==3):
                steps[-1]["error"]="simulated lost acknowledgement"
            else:
                steps[-1]["state"]=state
            if not offline:
                steps[-1]["image"]=str(len(steps))+".png"
            save()
    except Exception as exc:
        report["stop"]=type(exc).__name__+str(getattr(exc,"code",""))
    finally:
        try:
            proc.stdin.close()
            proc.wait(timeout=5)
        except (OSError,subprocess.TimeoutExpired):
            proc.kill()
            proc.wait()
        proc.stdout.close()
        report["seconds"]=round(time.monotonic()-started,3)
        save()
    return report,folder


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--target",choices=["shop","class","artflow"],default="shop")
    p.add_argument("--mode",choices=["normal","bug","timeout","unknown","renamed"],default="normal")
    p.add_argument("--browser",action="store_true")
    source=p.add_mutually_exclusive_group()
    source.add_argument("--model",action="store_true")
    source.add_argument("--replay",type=Path)
    p.add_argument("--skip-forced",action="store_true",help="use rules for singleton action sets in model mode")
    p.add_argument("--goal")
    a=p.parse_args()
    plan=None
    repeats=2
    if a.goal:
        from tasks import parse_task
        if a.replay: p.error("cannot override recorded goal")
        try: a.target,repeats=parse_task(a.goal)
        except ValueError as exc: p.error(str(exc))
        if a.target!="shop": a.browser=True
    if a.replay:
        prev=json.loads(a.replay.read_text(encoding="utf8"))
        a.target=prev["target"]
        a.mode=prev["mode"]
        a.browser=not prev["offline"]
        if prev.get("version")!=version(a.target,not a.browser):
            p.error("version mismatch")
        repeats=prev.get("repeats",2)
        a.goal=prev["goal"]
        plan=[x["action"] for x in prev["steps"]]
    result,path=experiment(a.mode,not a.browser,a.model,a.goal or GOAL,plan,target=a.target,repeats=repeats,skip_forced=a.skip_forced)
    if a.replay:
        if prev["stop"]!="finished" or result["stop"]!="finished" or prev["steps"]!=result["steps"] or prev["result"]!=result["result"]:
            print("replay diverged",path)
            raise SystemExit(3)
    print(result,path)
    raise SystemExit({"通过":0,"发现异常":1,"无法判定":2}[result["result"]])

