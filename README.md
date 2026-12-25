# ReproPilot ｜ Web 功能复现与回归验证 Agent

目标是让开发者输入一条业务预期，得到可复查的操作记录和验证结果。ArtFlow 是后续第一个外部验证对象。支持固定策略、DeepSeek 工具调用与轨迹回放。当前聚焦重复提交。

## 路线图
|阶段|实现与验收|状态|
|---|---|---|
|1|独立断言、离线轨迹，识别订单未增加但包装盒重复扣减|已通过|
|2|Playwright 实际点击、截图、页面读回，复测正常版与故障版|已核对 12 组浏览器记录|
|3|Python Harness 接入 DeepSeek，中文需求生成受限动作，限制步数、时间和可访问页面|已完成受限场景接入|
|4|状态回读与恢复，提交超时先确认结果，未知时暂停|模拟响应丢失已验证|
|5|接入 ArtFlow 隔离测试环境与第二个不同业务页面，验证泛化|已验证前端与模拟接口|
|6|回放与回归脚本，固定版本、保留失败现场与断言|已支持版本校验与轨迹回放|
|7|评测集与消融实验，对比任务成功率、误判率、耗时与成本|已完成固定策略基线|

## 本地使用
需要 Python 3.11+ 和 Node.js 20+。进入本目录执行 python main.py --offline，打开 runs/offline.html。离线模式用最小 DOM 替身执行 fixture.html 的按钮逻辑，不能证明浏览器定位成功。也可手动打开 fixture.html 连点两次，在地址末尾加 #bug 并刷新可对照故障版。

浏览器模式需 Edge 与 Playwright。可运行 npm install 后执行 python main.py，打开 runs/report.html。本机若未安装项目依赖，脚本会尝试复用相邻工作区已有的 Playwright。报告与轨迹均留在本机。返回码 0 表示正常版通过且故障被识别。

## 第一课
从 main.py 的 verify 开始读。两个页面都显示提交成功，订单也始终只有一笔，唯有读回包装盒数量才能发现异常。试着解释为什么首次提交就失败时无法判断重复提交是否有问题。每轮记录失败、修复、复测，简历仅写实际完成项。

## 复查证据

运行 python -m unittest。准备 Edge、Playwright 和相邻的 mall 源码后运行 python regression.py --browser，再运行 python evidence.py 并打开 runs/evidence.html。ArtFlow 使用 studio.html 和内存接口，浏览器矩阵默认不使用模型。12 组为三个页面各四种受控情形，不能据此推算任意网页任务的成功率。

设置环境变量 DEEPSEEK_API_KEY 后可用 python agent.py --model --mode timeout 测试真实模型与离线页面。调用会消耗 API 额度。用 python agent.py --replay runs/具体运行目录/trace.json --mode timeout 回放对应离线任务。退出码 0 表示通过，1 表示发现异常，2 表示无法判定。
