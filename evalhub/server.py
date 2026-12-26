"""Local-first API. One project per capability; keys stay off URLs and out of traces."""
import asyncio
import json
import logging
import os
import re
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import Field
from .cases import Strict, NAME, compare, demo, digest, scrub
from .jobs import Options, create, advance, control, summary
from .store import Store, ROOT, Conflict


def credentials():
    raw=os.getenv("RP_KEYS")
    if raw: result=json.loads(raw)
    else:
        ROOT.mkdir(exist_ok=True,parents=True)
        path=ROOT/"keys.json"
        if not path.exists():
            result={secrets.token_urlsafe(32):["local","owner"],secrets.token_urlsafe(32):["local","reader"]}
            with path.open("x",encoding="utf8") as f: json.dump(result,f,indent=2)
            if os.name!="nt": path.chmod(0o600)
        result=json.loads(path.read_text(encoding="utf8"))
    for token,(project,role) in result.items():
        if len(token)<24 or not re.fullmatch(NAME,project) or role not in ("owner","reader"):
            raise ValueError("invalid project credentials")
    return result


class Upload(Strict):
    title:str=Field(min_length=1,max_length=72)
    a:list[dict]
    b:list[dict]


class Launch(Strict):
    dataset:str=Field(pattern=NAME)
    request_id:str=Field(pattern=NAME)
    options:Options=Field(default_factory=Options)


class Review(Strict):
    case:str=Field(pattern=NAME)
    note:str=Field(min_length=1,max_length=500)
    verdict:str=Field(pattern="^(confirmed|dismissed|uncertain)$")


def tick(db,projects):
    for p in projects:
        for key,job,_ in db.items(p,"job"):
            if job["status"] in ("queued","running","pausing","cancelling","approval"):
                try: advance(db,p,key)
                except Conflict: pass


def make(db=None,keys=None,worker=True,tickets=None):
    db=db or Store()
    keys=keys or credentials()
    projects={v[0] for v in keys.values()}
    stop=threading.Event()
    def loop():
        while not stop.wait(.2):
            try: tick(db,projects)
            except Exception as exc: logging.error("worker: %s",type(exc).__name__)
    @asynccontextmanager
    async def lifespan(app):
        t=threading.Thread(target=loop,daemon=True)
        if worker: t.start()
        yield
        stop.set()
        if worker: t.join(2)
    app=FastAPI(title="ReproPilot Eval",lifespan=lifespan)

    @app.middleware("http")
    async def limits(req,call_next):
        if req.method=="POST":
            size=req.headers.get("content-length","")
            if not size.isdigit() or int(size)>3000000:
                return JSONResponse({"detail":"请分批导入，每批不超过 3MB"},413)
        response=await call_next(req)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        return response

    def access(req:Request):
        binding=keys.get(req.headers.get("authorization","").removeprefix("Bearer "))
        if not binding: raise HTTPException(401,"项目密钥无效")
        p,role=binding
        if req.method!="GET" and role!="owner": raise HTTPException(403,"只读权限")
        return p

    @app.exception_handler(KeyError)
    def missing(req,e): return JSONResponse({"detail":"项目中没有该记录"},404)
    @app.exception_handler(Conflict)
    def conflict(req,e): return JSONResponse({"detail":"记录已更新，请刷新"},409)
    @app.exception_handler(ValueError)
    @app.exception_handler(RequestValidationError)
    def invalid(req,e):
        return JSONResponse({"detail":str(e)[:120] if type(e)==ValueError else "字段、动作或格式不符合协议"},422)

    @app.get("/",response_class=HTMLResponse)
    def home(): return Path(__file__).with_name("index.html").read_text(encoding="utf8")
    @app.post("/api/open")
    def redeem(body:dict):
        import time
        code=body.get("code")
        pair=tickets.pop(code,None) if tickets and isinstance(code,str) else None
        if not pair or pair[1]<time.time(): raise HTTPException(401,"启动链接已失效")
        return {"key":pair[0]}

    @app.get("/api/demo")
    def examples(p=Depends(access)): return demo()
    @app.get("/api/state")
    def state(p=Depends(access)):
        suites=[dict(id=k,title=s["title"],counts=s["counts"],stats=s["stats"]) for k,s,_ in db.items(p,"suite")]
        jobs=[dict(id=k,**summary(j)) for k,j,_ in db.items(p,"job")]
        return dict(project=p,suites=suites,jobs=sorted(jobs,key=lambda j:-j["created"])[:50])

    @app.post("/api/suites")
    def upload(data:Upload,p=Depends(access)):
        try: suite=compare(data.a,data.b)
        except (KeyError,TypeError,AttributeError,IndexError): raise HTTPException(422,"无法解析轨迹")
        suite.update(title=scrub(data.title),version=1)
        key=digest(suite)
        try: db.put(p,"suite",key,suite)
        except Conflict: pass
        return dict(id=key,**suite)

    @app.get("/api/suites/{key}")
    def load(key:str,p=Depends(access)):
        suite,_=db.get(p,"suite",key)
        return dict(id=key,**suite)

    @app.get("/api/suites/{key}/benchmark")
    def benchmark(key:str,p=Depends(access)):
        suite,_=db.get(p,"suite",key)
        return [dict(id=c["id"],context=c["context"]) for c in suite["cases"]]

    @app.post("/api/jobs")
    def launch(payload:Launch,p=Depends(access)):
        key=create(db,p,payload.dataset,payload.options,payload.request_id)
        return dict(id=key,**summary(db.get(p,"job",key)[0]))

    @app.get("/api/jobs/{key}")
    def load_job(key:str,p=Depends(access)):
        return dict(id=key,**summary(db.get(p,"job",key)[0]))

    @app.post("/api/jobs/{key}/{action}")
    def change(key:str,action:str,body:dict,p=Depends(access)):
        control(db,p,key,action,body.get("fingerprint",""))
        return load_job(key,p)

    @app.post("/api/suites/{key}/reviews")
    def review(key:str,data:Review,p=Depends(access)):
        suite,_=db.get(p,"suite",key)
        case=next((c for c in suite["cases"] if c["id"]==data.case),None)
        if case is None: raise KeyError()
        item=dict(case=data.case,risk=case["risk"],scenario=case["context"]["scenario"],suite=key,
                  note=scrub(data.note),verdict=data.verdict)
        try: db.put(p,"review",digest(item),item)
        except Conflict: pass
        return item

    @app.get("/api/memory")
    def memory(q:str="",p=Depends(access)):
        terms=set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]",q.lower()))
        def rank(x):
            text=" ".join((x["scenario"],x["risk"],x["note"])).lower()
            return sum(t in text for t in terms)
        rows=[x for _,x,_ in db.items(p,"review") if not terms or rank(x)]
        return sorted(rows,key=rank,reverse=True)[:20]

    @app.websocket("/ws")
    async def live(ws:WebSocket):
        await ws.accept()
        try:
            binding=keys.get(await asyncio.wait_for(ws.receive_text(),5))
            if not binding: return await ws.close(1008)
            previous=None
            while True:
                update=await asyncio.to_thread(state,binding[0])
                if update!=previous:
                    await ws.send_json(update)
                    previous=update
                await asyncio.wait_for(ws.receive_text(),timeout=40)
        except Exception: return
    return app
