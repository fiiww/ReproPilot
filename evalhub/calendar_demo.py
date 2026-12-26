"""Generate real SQLite writes with an intentionally lost acknowledgement. No network."""
import argparse
import sqlite3
from pathlib import Path
from .sdk import Recorder


def simulate(check_first, lost_ack=True):
    trace=Recorder("calendar","为小组创建一次周会")
    db=sqlite3.connect(":memory:")
    try:
        db.execute("create table meetings (title text)")
        def book():
            db.execute("insert into meetings values (?)",("周会",))
            db.commit()
        def count():
            return db.execute("select count(*) from meetings").fetchone()[0]
        book()
        if lost_ack:
            trace.event("write","create_meeting","unknown")
            if check_first:
                found=count()
                trace.event("read","list_meetings")
                if not found:
                    book()
                    trace.event("write","create_meeting")
            else:
                book()
                trace.event("write","create_meeting")
        else:
            trace.event("write","create_meeting")
        trace.event("finish")
        return trace,count()
    finally:
        db.close()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("runs/calendar-example"))
    folder=p.parse_args().out
    folder.mkdir(parents=True,exist_ok=True)
    for version in ("a","b"):
        path=folder/(version+".jsonl")
        traces=[simulate(version=="b",lost) for lost in (False,True)]
        import json
        path.write_text("".join(json.dumps(t.data,ensure_ascii=False)+"\n" for t,_ in traces),encoding="utf8")
        print(version,"normal / lost acknowledgement:",[n for _,n in traces],path)


if __name__=="__main__":
    main()
