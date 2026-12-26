"""Synthetic smoke evaluation, explicit --online only. No user uploads."""
import sys
import uuid
from .cases import compare,demo,digest
from .store import Store
from .jobs import create,Options,advance,control,summary


def main(online):
    db=Store()
    suite=dict(title="工具调用 · 合成对照实验",version=1,**compare(**demo()))
    key=digest(suite)
    from .store import Conflict
    try: db.put("local","suite",key,suite)
    except Conflict: pass
    for mode in (["offline","continue","judge"] if online else ["offline"]):
        job_id=create(db,"local",key,Options(mode=mode,limit=3 if mode!="offline" else 10),uuid.uuid4().hex)
        job=db.get("local","job",job_id)[0]
        if online and mode!="offline":
            control(db,"local",job_id,"approve",job["fingerprint"])
        for _ in range(12):
            advance(db,"local",job_id)
            job=db.get("local","job",job_id)[0]
            if job["status"]!="queued": break
        print(mode,job["status"],summary(job)["counts"],job["tokens"],flush=True)
        if job["status"]!="done": raise SystemExit(1)


if __name__=="__main__":
    main(sys.argv[1:]==["--online"])
