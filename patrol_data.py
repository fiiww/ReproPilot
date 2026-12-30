"""Read a whole seller's operations in one transaction; synthetic demo is explicit."""
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from order_tools import Stock, tools


@dataclass(frozen=True)
class Order:
    id: int
    batch: int
    channel: str
    ref: str
    qty: int
    state: str
    due: datetime | None
    active: int
    held: int
    released: int
    tracking: bool = False


@dataclass(frozen=True)
class Batch:
    id: int
    state: str
    cutoff: datetime
    pool: int | None
    per: int
    reserved: int
    booked: int
    delta: int
    shortage: bool = False
    gaps: tuple = ()


@dataclass(frozen=True)
class Pool:
    id: int
    capacity: int
    held: int


@dataclass
class Snapshot:
    label: str
    now: datetime
    rows: list[Order]
    batches: dict[int,Batch]
    pools: dict[int,Pool]

    def __post_init__(self):
        self.by_ref={}
        self.by_id={}
        self.links={}
        for row in self.rows:
            self.by_ref.setdefault(row.ref,[]).append(row)
            self.by_id[row.id]=row
        for b in self.batches.values():
            self.links.setdefault(b.pool,[]).append(b)

    # Compatible with the single-order investigator. Never mix two snapshots.
    def orders(self,batch,ref):
        return [(o.id,o.channel,o.qty,o.batch,o.state) for o in self.by_ref.get(ref,[])]

    def booking(self,batch,oid):
        return self.by_id[oid].active

    def movement(self,batch,oid):
        row=self.by_id[oid]
        return row.held,row.released

    def stock(self,batch):
        b=self.batches[batch]
        if b.pool not in self.pools: return None
        p=self.pools[b.pool]
        links=self.links[b.pool]
        return Stock(b.reserved,b.booked,b.delta,len(links),p.capacity,p.held,
                     sum(link.reserved*link.per for link in links))


def material_gaps(booked,materials,received):
    if received: return ()
    gaps=[]
    for m in materials:
        short=booked*m["per"]-m["stock"]
        if short>0:
            pack=m["pack"]
            gaps.append(f"{m['name']}缺 {short} {m['unit']}，按包装需 {(short+pack-1)//pack} 包（每包 {pack} {m['unit']}）")
    return tuple(gaps)


def load(seed):
    if type(seed)!=int or seed<=0 or seed>2**63-1:
        raise ValueError("请输入本机教学库中已有的团号。")
    with tools(True) as t:
        c=t.c
        c.execute("SELECT seller,NOW(6) FROM studio_batch WHERE id=%s",(seed,))
        r=c.fetchone()
        if not r: raise LookupError("未找到这个团号，未切换到演示数据。")
        seller,now=r
        c.execute("""SELECT o.id,o.batch_id,o.channel,o.ref,o.qty,o.state,o.deadline,
           COALESCE((SELECT SUM(k.qty) FROM studio_booking k
             WHERE k.batch_id=o.batch_id AND k.buyer=-o.id AND k.active),0),
           COALESCE((SELECT SUM(l.delta) FROM flow_log l
             WHERE l.batch_id=o.batch_id AND l.buyer=-o.id AND l.delta>0),0),
           COALESCE((SELECT SUM(-l.delta) FROM flow_log l
             WHERE l.batch_id=o.batch_id AND l.buyer=-o.id AND l.delta<0),0),
           EXISTS(SELECT 1 FROM flow_work w WHERE w.order_id=o.id AND LENGTH(TRIM(w.tracking))>0)
           FROM flow_order o JOIN studio_batch b ON b.id=o.batch_id AND b.seller=o.seller
           WHERE o.seller=%s ORDER BY o.id""",(seller,))
        orders=[Order(*r[:7],*map(int,r[7:10]),bool(r[10])) for r in c.fetchall()]
        # Material gate follows FlowOrders.SHORTAGE, including manual supply confirmation.
        c.execute("""SELECT b.id,b.state,b.cutoff,l.pool_id,COALESCE(l.boxes_per,0),
            COALESCE(l.reserved,0),
            (SELECT COALESCE(SUM(k.qty),0) FROM studio_booking k WHERE k.batch_id=b.id AND k.active),
            (SELECT COALESCE(SUM(f.delta),0) FROM flow_log f WHERE f.batch_id=b.id),
            EXISTS(SELECT 1 FROM flow_supply s WHERE s.batch_id=b.id),
            JSON_EXTRACT(b.spec,'$.materials')
            FROM studio_batch b LEFT JOIN flow_link l ON l.batch_id=b.id
            WHERE b.seller=%s ORDER BY b.id""",(seller,))
        batches={}
        for r in c.fetchall():
            gaps=material_gaps(int(r[6]),json.loads(r[9] or "[]"),r[8])
            batches[r[0]]=Batch(*r[:4],*map(int,r[4:8]),bool(gaps),gaps)
        c.execute("SELECT id,boxes,held_boxes FROM flow_pool WHERE seller=%s",(seller,))
        pools={r[0]:Pool(*r) for r in c.fetchall()}
    return Snapshot(f"教学库 · 商家 {seller}",now,orders,batches,pools)


def demo():
    now=datetime(2026,12,30,14)
    past=now-timedelta(hours=1)
    soon=now+timedelta(hours=3)
    rows=[
        Order(101,31,"shop","D-01",2,"EXPIRED",past,2,2,0),
        Order(102,31,"live","D-01",1,"DEPOSIT",past,1,1,0),
        Order(103,31,"shop","D-03",1,"BALANCE",soon,1,1,0),
        Order(104,32,"live","D-04",2,"PAID",None,2,2,0),
        Order(105,32,"shop","D-05",1,"READY",None,1,1,0),
        Order(106,33,"shop","D-06",1,"RETURNING",None,1,1,0,True),
        Order(107,33,"live","D-07",1,"CANCELLED",past,0,1,1),
        Order(108,33,"shop","D-08",1,"SHIPPED",None,1,1,0),
        Order(109,33,"shop","D-09",1,"READY",None,1,1,0),
    ]
    batches=[Batch(31,"OPEN",past,7,1,4,4,4), Batch(32,"CLOSED",past,7,2,3,3,3,True,("卡纸缺 3 张，按包装需 1 包（每包 10 张）",)),
             Batch(33,"CLOSED",past,8,1,3,3,3)]
    return Snapshot("合成演示 · 非实时",now,rows,{b.id:b for b in batches},
                    {7:Pool(7,20,12),8:Pool(8,10,3)})
