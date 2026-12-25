# ReproPilot · 重复提交故障复现与回归验证 Agent

## V1.1 · 页面改版实验

双击 start.cmd，在「预约改版实验」选择「分步申请」，点击「验证预约改版」。默认不调用模型。首次运行会在本地测试页面注入重复占用，复测时关闭注入，复用刚才记录的按钮路径。打开截图目录中的 issue.md，按步骤对比受理次数、预约条数和小时数。勾选 DeepSeek 后，预约实验只在关键词没有命中时询问模型。原订单和课程模块仍按原策略运行。

推荐试三组页面。

- 分步申请需要先新建，再选房间，最后锁定时段。第二次提交复用发现的路径。
- 合奏空间没有关键词匹配，规则会停止。配置 DEEPSEEK_API_KEY 并勾选模型后可以测试语义匹配。
- 第二次无响应时，资源数字没有变化，但受理计数仍为 1。此时只能返回无法判定。

### 接入自己的测试页

仅使用自己信任的静态 HTML 测试构建。需要内联脚本和样式、可见且名称唯一的标准按钮，以及三组 dt/dd 数字对（预约记录、占用小时、受理次数）。初始值都是 0，成功一次应为 1、2、1，成功两次应为 1、2、2。页面每次受理后应回到初始入口。测试目标固定为同一编号的两小时排练厅预约。参考 booking.html。不要输入线上地址或含真实业务数据的页面。启用模型会发送目标、按钮信息和已点击的按钮名称。

~~~powershell
python booking_run.py --page before.html --fixed-page after.html --model
python scout.py --layout venue --model --bug
python scout_eval.py
$env:REPRO_BROWSER_TESTS="1"
python -m unittest
~~~

第一条命令先测试旧版，发现重复占用才会回放到新版。测试地址会附带 layout，旧版额外附带 bug 参数。指定自己的构建时，应由构建本身体现版本差异。只传 --page 时不做复测。退出码 0 为最终通过，1 为仍有异常，2 为无法判定。第二条命令单独测试模型探索。第三条会产生 API 费用并写入 runs/scout.html，最后两行开启无需 API 的浏览器集成测试。

### 本轮对照结果

相同的六个本地页面包含四个重复占用故障和两个需要停止的场景。原按钮名匹配符合预期 3/6，关键词 5/6，模型探索 6/6（1009 tokens），规则优先加模型 6/6（250 tokens）。模型找到的四条路径在修复版上全部通过，回放零模型调用。两种带模型的策略都在首次发现路径后复用它。结果来自自建样例的一轮运行，不能外推到未知站点。

### 使用边界

驱动没有为每个布局写点击顺序。模型只能从当前按钮列表返回序号。遇到同名选项、路径不一致或缺少第二次受理证据时停止。受理计数由页面提供，不证明数据库已落盘。版本间的按钮变化需要重新探索。页面快照只读取同步更新的计数和按钮，无法覆盖异步后端、登录、跨页面导航或任意网站。故障报告保存在本地，不会自动发布到 GitHub。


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
