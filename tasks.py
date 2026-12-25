"""Compile supported Chinese requests into a bounded, local test plan."""
import re


def parse_task(goal):
    matches = re.findall(r"([0-9一二两三四五六七八九十]+)次", goal)
    counts = {"两":2,"二":2,"三":3,"四":4,"2":2,"3":3,"4":4}
    targets = [name for name, words in (("class", ("报名","课程","座位")),
               ("artflow", ("artflow","导入")), ("shop", ("下单","订单","预售")))
               if any(w in goal.lower() for w in words)]
    if "artflow" in targets and "shop" in targets:
        targets.remove("shop")
    if (len(goal)>160 or len(targets)!=1 or len(matches)!=1 or matches[0] not in counts
            or not re.search("提交|报名|下单|导入",goal)
            or re.search("取消|删除|支付|退款|不要|禁止|https?://",goal)):
        raise ValueError("请指定一个测试场景及重复次数，例如 同一课程报名三次")
    return targets[0], counts[matches[0]]
