"""Evidence tools for a local, single-operator ArtFlow workspace."""
from contextlib import contextmanager
from dataclasses import dataclass
from operations import HISTORY, CHANNELS


@dataclass(frozen=True)
class Stock:
    reserved: int
    booked: int
    delta: int
    groups: int
    capacity: int
    held: int
    expected: int
    page: int | None = None
    api: int | None = None


class Archive:
    label = "教学快照 · 非实时，第17团为页面故障注入"
    data = {**HISTORY, (17,"RP6f06a4e8"):[(35,"shop",2)]}

    def orders(self,batch,ref):
        rows=self.data.get((batch,ref))
        if rows is None:
            raise LookupError("历史样例未覆盖该团号与单号组合，请选择示例或切换到本机教学库。")
        return [(i,c,q,batch,"历史记录") for i,c,q in rows]

    def receipts(self,batch,channel):
        # (requested quantity, HTTP status, lost reply), completed steps only.
        return {(17,"网店"):[(2,200,True),(2,200,False)],
                (19,"网店"):[(2,200,True),(2,200,False),(3,409,False)],
                (20,"网店"):[(2,200,False)],(20,"直播"):[(2,200,False)]}.get((batch,channel),[])

    def recheck(self,batch):
        return (6,8) if batch==17 else None

    def stock(self,batch):
        # Last observations from ml2igde9, fz15k78m and su6golii respectively.
        return {17:Stock(2,2,2,1,10,2,2,6,8),19:Stock(2,2,2,1,10,2,2,8,8),
                20:Stock(4,4,4,1,10,4,4,6,6)}[batch]


class ArtFlow:
    label="本机 ArtFlow 教学库 · 只读快照"

    def __init__(self,cursor):
        self.c=cursor

    def orders(self,batch,ref):
        self.c.execute("SELECT seller FROM studio_batch WHERE id=%s",(batch,))
        row=self.c.fetchone()
        if not row:
            raise LookupError("没有找到该团，请确认团号。")
        self.c.execute("""SELECT id,channel,qty,batch_id,state FROM flow_order
                         WHERE seller=%s AND ref=%s ORDER BY id""",(row[0],ref))
        return list(self.c.fetchall())

    def booking(self,batch,oid):
        self.c.execute("""SELECT COALESCE(SUM(qty),0) FROM studio_booking
                          WHERE batch_id=%s AND buyer=%s AND active""",(batch,-oid))
        return int(self.c.fetchone()[0])

    def movement(self,batch,oid):
        self.c.execute("""SELECT COALESCE(SUM(CASE WHEN delta>0 THEN delta ELSE 0 END),0),
            COALESCE(SUM(CASE WHEN delta<0 THEN -delta ELSE 0 END),0)
            FROM flow_log WHERE batch_id=%s AND buyer=%s""",(batch,-oid))
        return tuple(map(int,self.c.fetchone()))

    def stock(self,batch):
        # Shared capacity belongs to the pool. Never attribute it to one order.
        self.c.execute("""SELECT l.reserved,
          (SELECT COALESCE(SUM(qty),0) FROM studio_booking WHERE batch_id=l.batch_id AND active),
          (SELECT COALESCE(SUM(delta),0) FROM flow_log WHERE batch_id=l.batch_id),
          (SELECT COUNT(*) FROM flow_link WHERE pool_id=l.pool_id),
          p.boxes,p.held_boxes,
          (SELECT SUM(reserved*boxes_per) FROM flow_link WHERE pool_id=l.pool_id)
          FROM flow_link l JOIN flow_pool p ON p.id=l.pool_id WHERE l.batch_id=%s""",(batch,))
        row=self.c.fetchone()
        return Stock(*map(int,row)) if row else None


@contextmanager
def tools(live):
    if not live:
        yield Archive()
        return
    from live_flow import connect
    db=connect()
    try:
        with db.cursor() as cursor:
            cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            yield ArtFlow(cursor)
    finally:
        try: db.rollback()
        finally: db.close()
