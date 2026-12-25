"""Read-only local ArtFlow import reconciliation. Never submits an order."""
import argparse
from live_flow import connect


def decide(rows,batch,qty):
    if not rows:
        return "未查到该渠道订单，可能仍在处理。先刷新核对，不自动补发。"
    if len(rows)!=1:
        return "同一商家和渠道有多条记录，暂停重试并核对唯一键。"
    order,actual,count,state=rows[0]
    detail=f"订单 #{order} · 团 {actual} · {count} 件 · {state}"
    if actual!=batch or qty!=count:
        return f"同号冲突，团号或件数不同。请核对来源，不要重发。\n{detail}"
    return f"已入库，不要重复导入。当前状态以订单明细为准。\n{detail}"


def lookup(batch,channel,ref,qty):
    if batch<=0 or qty<=0 or channel not in ("shop","live") or not ref or not ref.isascii() or len(ref)>60:
        raise ValueError("请检查团号、渠道、订单号和件数")
    db=connect()
    try:
        with db.cursor() as c:
            c.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            c.execute("SELECT seller FROM studio_batch WHERE id=%s",(batch,))
            row=c.fetchone()
            if not row:
                return "团号不存在，请检查本地环境和团号。"
            c.execute("""SELECT id,batch_id,qty,state FROM flow_order
                         WHERE seller=%s AND channel=%s AND ref=%s LIMIT 2""",(row[0],channel,ref))
            return decide(c.fetchall(),batch,qty)
    finally:
        db.rollback()
        db.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("batch",type=int)
    parser.add_argument("channel",choices=["shop","live"])
    parser.add_argument("ref")
    parser.add_argument("qty",type=int)
    print(lookup(**vars(parser.parse_args())))
