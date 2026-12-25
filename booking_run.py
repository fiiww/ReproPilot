"""Turn one exploration into a local defect report and a no-model retest."""
from pathlib import Path
import argparse
from scout import ROOT, audit

TITLES={"classic":"原版","compact":"文案调整","wizard":"分步申请","venue":"合奏空间",
        "ambiguous":"同名按钮","silent":"第二次无响应"}


def investigate(layout,model=False,page=None,fixed_page=None):
    if layout not in TITLES:
        raise ValueError("unknown layout")
    source=Path(page) if page else ROOT/"booking.html"
    strategy="hybrid" if model else "rules"
    first,folder=audit(layout,True,strategy,source)
    result=first["result"]
    summary=[f"# {TITLES[layout]} · {result}", "", first["goal"], "",
             f"执行方式 {strategy}，停止原因 {first['stop']}，消耗 {sum(first['tokens'])} tokens。","",
             "预期同一预约受理两次，只有一条记录，占用两小时。","",
             "|步骤|预约记录|占用小时|受理次数|下一动作|","|---|---|---|---|---|"]
    for i,s in enumerate(first["steps"]):
        a,b,c=s["state"]
        label=s.get("action","结束").replace("|","／").replace("<","＜").replace(">","＞").replace("\n"," ")
        summary.append(f"|[{i}]({i}.png)|{a}|{b}|{c}|{label}|")
    summary+=["","[首次运行截图](report.html)"]
    if result=="发现异常" and (fixed_page or not page):
        fixed,path=audit(layout,False,"replay",fixed_page or source,route=first["route"])
        result+=" → 复测"+fixed["result"]
        summary+=["",f"## 复测 · {fixed['result']}","",
                  f"复用首次路径，无模型调用。停止原因 {fixed['stop']}。",
                  f"[复测截图](../{path.name}/report.html)"]
    (folder/"issue.md").write_text("\n".join(summary),encoding="utf8")
    return result,folder


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--layout",choices=TITLES,default="wizard")
    parser.add_argument("--model",action="store_true")
    parser.add_argument("--page",type=Path)
    parser.add_argument("--fixed-page",type=Path)
    args=parser.parse_args()
    result,folder=investigate(**vars(args))
    print(result,folder/"issue.md")
    raise SystemExit(2 if "无法判定" in result else int(result.endswith("发现异常")))
