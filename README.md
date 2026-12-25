# ReproPilot · 重复提交故障复现与回归验证 Agent

一次提交超时，用户再次点击，后台仍然只显示一笔订单。库存真的只扣了一次吗？ReproPilot 同时核对记录数和资源占用，保存每一步的截图和状态，并把执行过程导出为无需模型的 Python 回归测试。

## 本地启动

Windows 已配置环境下双击 start.cmd。选择「同一订单连续提交两次」与「重复占用」后运行，打开截图及轨迹。预期记录数始终为 1，包装盒从 2 增到 4，结果为发现异常。切换为回查失败，预期只写一次并返回无法判定。

新环境需要 Python 3.11+（桌面版需 Tk）、Node.js 20+ 和 npm。PowerShell 在项目根目录运行以下命令。

~~~powershell
npm install
npm run setup
$env:REPRO_BROWSER="chromium"
python -X utf8 desktop.py
~~~

默认使用 Edge。也可设置 PLAYWRIGHT_BROWSERS_PATH 为项目 runs/browsers 的绝对路径再执行 npm run setup，项目会自动选用该位置的 Chromium。ArtFlow 测试需要相邻的 ../mall/mall-portal/src/main/resources/static/art/studio.html，使用真实本地页面和内存接口，不接交易数据库。缺少该文件时可单独运行订单、课程用例。离线订单演示只需 Python 和 Node.js。

## 脚本入口

~~~powershell
python -m unittest
python agent.py --mode bug
python agent.py --browser --goal "同一订单连续提交三次" --mode renamed
python agent.py --goal "同一课程报名四次" --mode timeout --model
python regression.py --browser
python evidence.py
python regression.py --browser --model --workers 2
python evidence.py --model
python benchmark.py
python replay_suite.py
~~~

--model 读取 DEEPSEEK_API_KEY，可选 DEEPSEEK_MODEL，默认 deepseek-flash。会向供应商发送任务和结构化状态并产生费用，请勿输入敏感信息。其余模式不调用模型。单次 agent.py 退出码 0 表示通过，1 表示发现异常，2 表示无法判定，3 表示回放不一致。矩阵和导出脚本以是否符合预期为准，成功复现已知故障也返回 0。

每次运行产生 runs 下的独立目录。将实际路径传给 python export_case.py 可导出脚本，保留在 runs 下执行。python agent.py --replay 加轨迹路径可以直接回放。脚本会核对执行器及页面文件摘要和逐步状态，环境、包版本和截图像素不参与比较。源码改变后需要重新审查基线。评测汇总按策略覆盖，原始轨迹保留。不要同时写同一策略的汇总文件。

## 设计与七阶段验收

|阶段|实现|验收范围|
|---|---|---|
|1|独立业务断言|一笔记录但二次扣减可被发现|
|2|Playwright 驱动|Chromium 无头点击、状态读取、逐步截图|
|3|受限工具调用|DeepSeek 每轮选择 observe、submit 或 finish，Python 校验动作和参数，最多七轮，轮间检查时间和 token 预算|
|4|故障恢复|首次写入回执丢失后只读回查，二次未知即停。两个演示页面支持精确备用按钮名称|
|5|跨界面验证|订单、课程、ArtFlow 前端。接口及故障受控模拟|
|6|轨迹与交付|本地桌面窗口、导出脚本、批量回放及 HTML 证据报告|
|7|对照评测|比较固定策略、模型策略和只查记录数的判定方法，记录耗时及 token|

自然语言入口使用关键词与次数规则，只支持同一对象提交 2 至 4 次。业务期望由适配器固定，课程占一个座位，订单占两个盒子。故障在第二次提交即被发现时提前结束。模型不接收网页源码，也不能执行任意脚本、访问任意网址或改写验证结果。按钮改名仅模拟添加“确认”前缀。响应丢失通过隐藏已执行动作的回执模拟。

## 本机实测

三个页面各覆盖正常、重复占用、首次响应丢失、回查失败。每种策略 12 例，6 例应通过、3 例应发现异常、3 例应停止并返回无法判定。每组留存 39 张截图。

|策略|符合预期|误报|漏报|单例中位耗时|P95|总 tokens|
|---|---|---|---|---|---|---|
|固定策略，单 worker|12/12|0/6|0/3|2.101 秒|2.43 秒|0|
|DeepSeek，双 worker|12/12|0/6|0/3|15.18 秒|20.85 秒|26428|

只检查记录数会漏掉 3/3 个重复占用故障。两组并发不同、样本很小，耗时只描述本次运行。模型没有提升这组用例的正确率，已知路径优先使用固定策略或回放。模型价值还需要更多未知变体检验。报告在 runs/evidence.html、runs/evidence-model.html 和 runs/comparison.json。完整评测要求两个矩阵全部符合预期，否则查看各自 JSON 和失败轨迹。
