"""Paid extraction-only check. Never contacts ArtFlow."""
from incident import extract,SAMPLE

CASES=[
    (SAMPLE,[["live",3,True],["live",3,False],["live",4,False],["shop",2,False]]),
    ("网店同一单导入1件，随后改为2件再次导入。",[["shop",1,False],["shop",2,False]]),
    ("网店先录2件，直播间用同号录1件，直播间原样又提交一次。",
     [["shop",2,False],["live",1,False],["live",1,False]]),
    ("导入时卡住了，库存不对。",None),
    ("网店订单2件，已付款后要求退款。",None),
    ("网店导入A单2件，直播间导入B单3件。",None),
]


if __name__=="__main__":
    passed=0
    for i,(text,expected) in enumerate(CASES,1):
        try:
            actual,tokens=extract(text)
        except ValueError as exc:
            if not str(exc).startswith("需要同一外部单号"): raise
            actual=None
        passed+=int(actual==expected)
        print(i,actual==expected,actual,flush=True)
    print(passed,len(CASES))
    raise SystemExit(passed!=len(CASES))
