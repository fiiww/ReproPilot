"""Run the actual UI in a disposable project. No external credentials or model calls."""
import os
import secrets
import socket
import subprocess
import tempfile
import threading
from pathlib import Path
import uvicorn
from .server import make
from .store import Store

root=Path(__file__).resolve().parent.parent
key=secrets.token_urlsafe()
allowed={"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LOCALAPPDATA","USERPROFILE","HOME",
         "PLAYWRIGHT_BROWSERS_PATH","REPRO_PW","COMSPEC","PATHEXT"}
env={k:v for k,v in os.environ.items() if k.upper() in allowed}
env["NO_PROXY"]="127.0.0.1"
env["RP_TEST_TOKEN"]=key
if (root/"runs/browsers").exists(): env.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(root/"runs/browsers"))
pw=next(root.parent.glob("outputs/opensource_selection_*/sources/interview-guide/frontend/node_modules/.pnpm/node_modules/playwright"),None)
if pw: env.setdefault("REPRO_PW",str(pw))
with tempfile.TemporaryDirectory() as temp,socket.socket() as sock:
    db=Store("sqlite:///"+(Path(temp)/"app.db").as_posix())
    sock.bind(("127.0.0.1",0))
    sock.listen(128)
    app=make(db,{key:("demo","owner")})
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    t=threading.Thread(target=server.run,kwargs={"sockets":[sock]})
    t.start()
    try:
        subprocess.run(["node","evalhub/smoke.cjs",str(sock.getsockname()[1])],env=env,check=True,timeout=60,cwd=root)
    finally:
        server.should_exit=True
        t.join()
        db.engine.dispose()
