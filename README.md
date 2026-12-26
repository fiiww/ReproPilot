# ReproPilot · Agent 工具调用评测与故障复现

修改提示词、工具策略或审批流程后，开发者可以导入两个版本的执行轨迹，定位同一决策点上的退步，查看证据并导出回归题。独立运行，无需 ArtFlow。

**[工作台使用说明](WORKBENCH.md)** · Windows 已安装依赖时双击 `workbench.cmd`，点击合成示例或导入两份 JSONL。默认离线运行。可选 DeepSeek 续答和模型复核需要批准。

```powershell
python -m pip install -r requirements-hub.txt
python -m evalhub.calendar_demo
python -m evalhub.cli runs/calendar-example/a.jsonl runs/calendar-example/b.jsonl
python -m evalhub --open
```

日历案例在 SQLite 里模拟创建成功后丢失回执。直接重试产生两场会议，先回查只产生一场。下方保留原有浏览器复现与重放工具的使用说明。

## 业务故障复现与回归验证助手

服务开发和测试人员。收到一条反馈时，回答哪些操作能让问题出现、哪一步开始偏离预期、哪些证据支持下一步排查。准备发布时，可在已知路径上补充边界检查。修复后重放同一份计划，比较结果。使用者可以拿到可复跑的计划、截图和缺陷记录。

## V1.6 · 任务管理的状态回归

启动 start.cmd，默认进入任务管理。也可以单独运行 python todo_ui.py。点「执行当前计划」验证正常清理，再点「演练数据丢失」比较相同界面下的保存结果。任务管理可独立使用，不需要 mall、数据库或教学账号。

使用 [Playwright 的 TodoMVC 测试演示应用](https://demo.playwright.dev/todomvc/)，首次运行下载五个固定版本文件，核对摘要后缓存在 runs/todo。上游文件变更会停止执行。应用在隔离的 Chromium 临时上下文运行，拦截网络，仅提供缓存文件。不访问个人任务、生产站点或已有浏览器资料。演练在清理完成后人为清空临时存储，不能据此认定上游存在缺陷。

需要 Python 3.11+、Node.js 20+、Playwright 和 Chromium。新环境在项目目录执行 npm install 和 npm run setup。独立部署只需 todo.py、todo.cjs、todo_ui.py、model_client.py 和安装 Playwright 所用的 package.json，或用 REPRO_PW 指定本机 Playwright。

~~~powershell
python todo.py
python todo.py --loss
python todo.py --goal "编辑未完成任务后刷新，检查改名是否保存"
python todo.py --replay runs/实际目录/plan.json
~~~

本地样例和回放无需模型。目标模式使用 DEEPSEEK_API_KEY，发送目标文本并计费。计划最多 14 步，限预定义任务、编辑、完成切换、筛选、清理和刷新。模型设计路径，Python 状态机独立预测数据。比较筛选状态、可见记录和 localStorage，遇到偏差提前停止。报告、轨迹、截图和可复跑计划保存在 runs/todo-*。退出码 0 表示符合预期，1 表示发现偏差，2 表示运行未完成（驱动运行阶段）。不支持任意未适配网站。

## V1.5 · 从测试目标开始

打开 start.cmd → ArtFlow · 从反馈复现故障，替换输入框中的样例，输入「检查网店订单重复提交会不会多扣包装盒，同号改量能否被拒绝」，点「按目标设计测试」。检查生成的渠道、件数、顺序和预期。可选「演练首步意外丢回执」。点击执行会写入本地教学数据，具体环境见 V1.2。

与「从反馈提取步骤」不同，目标模式允许模型设计原文没有给出的合成数据。目标覆盖仅校验关键词对应的重复、改量、跨渠道和响应丢失，不能保证理解否定语句、指定顺序或具体件数。计划不合规最多再生成一次。人工审阅仍然重要。模型需要环境变量 DEEPSEEK_API_KEY，按量计费。仅输入脱敏目标。

~~~powershell
python planner.py --goal "验证直播间和网店同号是否串单"
python planner.py --execute 路径/proposal.json
~~~

命令行第二条可加 --lost-first，限首步正常计划。执行前请检查文件内容，命令行使用当前文件并重新校验覆盖，无签名防篡改。模型接收目标文本，意外丢回执演练时还会接收渠道、件数、页面汇总和工具核对结果。浏览器在取得后端响应后丢弃回执，模拟的是前端未收到响应。真实网络断开、工具失败或读数不足时保守停止。

回执演练在常规核对完成后冻结后续写入。模型在只读查账、刷新页面、停止中选择，最多两次。必须两类证据均与首次快照一致才恢复原计划，不能自动扩展写入。两项都需要，顺序本身未证明比固定规则更优。报告在 report.html 和 issue.md，原始计划 plan.json 可通过 incident.py 复跑，不附加计划外丢回执。

## V1.4 · 主动检查与证据定位

打开 start.cmd → ArtFlow · 从反馈复现故障。加载本地样例或生成计划，选择「补充边界检查」，核对增加的动作再执行。对每个已出现渠道按顺序补充缺失的同量重放、同号改量，有剩余容量时尝试另一渠道同号导入。总预算六次，可能无法覆盖全部边界。仅在本地教学库执行。日常只查真实状态请用只读入口。

模型负责理解描述，规则负责扩展用例与预期，程序决定何时停止写入。每次刷新都对照页面、团详情接口和 MySQL 快照。发现偏差后只读回查一次，区分展示、查询、存储与恢复后的暂态差异。各层并非同一时刻读取，结论是排查方向，不能直接断定代码根因。报告在运行目录下的 report.html、issue.md、trace.json 和 plan.json。未发现偏差只适用于已执行步骤，计划可能含尚未执行的动作。

可在 Python 中调用：

~~~python
from incident import explore
from live_flow import run

events = explore([["shop", 2, True], ["shop", 2, False]])
run(events, demo_fault=True)  # 仅在浏览器内模拟显示少两盒
run(events)                   # 新建独立教学团做对照
~~~

两次执行都会创建本地教学数据。演练仅用于检验检出能力，禁止将注入的偏差计为产品缺陷。当前主动检查只覆盖已接入场景，未实现任意网站自动巡检或代码级自动修复。

## V1.3 · 从反馈复现渠道订单问题

打开 start.cmd → ArtFlow · 从反馈复现故障 → 加载本地样例，或输入脱敏的同号导入经过并用 DeepSeek 生成计划。检查每次请求的渠道、件数、回执和预期占用，确认后在教学库执行。运行要求见 V1.2。启用模型会发送输入文本，按量计费。教学库中的三个新账号、预售团和订单会保留。已有订单排查请走只读入口。

例子：直播间先导入同一单号的 3 件，响应丢失，原样重发一次，再改成 4 件重发，最后网店也用同号导入 2 件。

模型只提取事件。程序按商家、渠道、外部单号保持首次件数，预测 HTTP 结果和资源变化。仅支持一个团、一个合成单号、2–6 次导入、有效总量不超过 8 件。首次冲突返回 409 不更新原订单。每次提交后刷新并核对所有已见订单 ID 和账本。不一致立即停止。异常反馈若提取错误，需人工纠正，不能把实验通过解释为原始故障不存在。

命令行使用 python incident.py --describe "脱敏反馈" 生成 runs 下的 plan.json。python incident.py --plan 文件路径 预览，加 --run 在新教学团复测，不再调用模型。python eval_incident.py 调用真实模型评估六条固定文本，不写数据库。python live_flow.py 仍支持 V1.2 原流程。

## V1.2 · ArtFlow 本地导入核对

[迭代前评审和验收依据](ITERATION.md)

需要同级 mall 项目、本机教学库 127.0.0.1:13306、仓库外已有的 ../.runtime/mall-dev.env。使用 python -m pip install -r requirements-live.txt 安装数据库驱动。不要上传环境文件和 runs 目录。

**日常核对**　双击 start.cmd，点击「ArtFlow · 只读核对已有订单」，填写团号、渠道、单号和件数。也可执行 python lookup.py 15 shop RP055c0afc 2（本机历史样例）。先按团号确定商家，再按商家、渠道和外部单号查询。只读事务，不自动重试。已入库不代表已付款，未查到也不能证明请求没有执行。

**开发验收**　只在本地 ArtFlow 教学环境执行 python live_flow.py。需要本地 8085 服务、Chromium 和 Playwright，运行中的 studio.html 必须与源码一致。每次新建三个教学账号、一个团及资源池，正常执行会产生两笔教学订单，保留用于排查，未付款后续按业务规则过期。不会调用付款或发货。先在浏览器拦截首个网店请求的响应，再刷新并读取同一个 MySQL 快照里的订单、流水、有效预订和共享池。核对通过后才做同号重放、改量冲突和跨渠道导入。任一步不符即停。输出 runs/artflow-live-*/report.html 和 trace.json。退出码 0 通过，1 核对失败，2 无法判定。

该验收限定新团独享一个资源池，初始 10 盒、120 分钟。回执在服务器返回成功后由 Playwright 丢弃，未模拟真实网络拥塞。每一步单独读取一致性快照，页面与数据库之间仍存在时间差。该流程为确定性验收，不使用模型，也不检测 Redis 缓存过期后的幂等性。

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
