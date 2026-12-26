import argparse
import secrets
import socket
import threading
import time
import webbrowser
import uvicorn
from .server import credentials,make
from .store import Store


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--open",action="store_true")
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    keys=credentials()
    tickets={}
    db=Store()
    app=make(db,keys,tickets=tickets)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",args.port))
        sock.listen(128)
        if args.open:
            owner=next(k for k,v in keys.items() if v==["local","owner"])
            code=secrets.token_urlsafe(32)
            tickets[code]=(owner,time.time()+90)
            threading.Timer(1,webbrowser.open,args=(f"http://127.0.0.1:{args.port}/#open={code}",)).start()
        uvicorn.Server(uvicorn.Config(app,access_log=False)).run(sockets=[sock])


if __name__=="__main__":
    main()
