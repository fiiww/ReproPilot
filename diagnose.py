"""Local evidence only. Differences indicate a boundary, not a source-code root cause."""
def differences(ui,db,step):
    n=step["total"]
    fields=[]
    def compare(layer,names,actual,expected):
        for name,value,target in zip(names,actual,expected,strict=True):
            if value!=target:
                fields.append(dict(layer=layer,field=name,expected=target,actual=value))
    compare("数据库",["预占件数","已用盒数","已用分钟","流水净件数","有效预订","共享团数"],
            db["values"],[n,n,n*15,n,n,1])
    compare("数据库",["渠道订单"],[[list(o[1:]) for o in db["orders"]]],
            [[[c,q,1] for c,q in step["orders"]]])
    compare("查询接口",["剩余盒数","剩余分钟"],ui["view"],[10-n,120-n*15])
    compare("页面",["剩余盒数","剩余分钟","订单行数"],
            [ui["boxes"],ui["minutes"],ui["rows"]],[10-n,120-n*15,len(step["orders"])])
    return fields


def diagnosis(first,second):
    if second is None:
        return "回查证据不足，请保留现场，不要自动重发。"
    if not first:
        return "核对请求状态、订单标识与测试对象，当前资源读数不足以确认原因。"
    if not second:
        return "首次观察到偏差，刷新后已恢复。检查更新时序，不能据此认定重复扣减。"
    if first!=second:
        return "两次偏差不同，需排查并发更新或刷新时序。"
    layers={d["layer"] for d in first}
    if "数据库" in layers:
        return "数据库快照与业务预期不符。先核对订单、预订和流水，再检查共享池更新。"
    if "查询接口" in layers:
        return "数据库符合预期，查询接口返回偏差。优先检查查询逻辑与缓存。"
    if any(d["field"]=="订单行数" for d in first):
        return "页面行数与数据库不符。需要进一步比对订单列表接口。"
    return "两次页面显示均异常，查询接口和数据库符合预期。优先检查页面渲染，未见重复扣减证据。"
