# ReproPilot 工作台 · 从一次重复创建到回归评测

## 先看结果

在仓库根目录使用 Python 3.13 或 3.14。当前 Windows 工作区已准备好本地依赖，直接双击 workbench.cmd。新环境先安装依赖。

```powershell
python -m pip install -r requirements-hub.txt
python -m evalhub --open
```

保持终端开启。浏览器一次性链接 90 秒有效，刷新后需重新登录。Ctrl+C 停止服务。默认监听 127.0.0.1:8765。当前工作区只给启动器配置了 runs/platform-deps，命令行单独运行前可执行 `$env:PYTHONPATH="$pwd/runs/platform-deps"`。

1. 打开合成示例，查看文档发布未获批准却继续写入的退步。点复核，记录你同意或反对规则的原因。原始规则结论保留不变。
2. 创建离线任务，查看完成进度。下载报告查看两版动作，下载盲题只保留编号和动作发生前可见的上下文。复核记录保存在项目内，任务明细另行下载。
3. 导入 runs/calendar-example/a.jsonl 和 b.jsonl，查看日历案例。重新生成下面的文件会覆盖同名示例。数据库仅在内存中运行，没有真实日历授权。故障由代码注入，策略为确定性 Python 分支。

```powershell
python -m evalhub.calendar_demo
python -m evalhub.cli runs/calendar-example/a.jsonl runs/calendar-example/b.jsonl --out runs/calendar-report.json
```

普通请求两版都创建一次。模拟回执丢失时 A 再写一次，B 先查列表。独立 SQL 计数验证结果。评测规则只判断下一步动作，无法证明最终业务一定成功，也不能保证并发下恰好一次。

## 接自己的工具

在工具返回后记录结果，每次决策按实际发生顺序写入。每个版本一个 JSONL 文件。以下例子记录一次超时后的回查。

```python
from evalhub.sdk import Recorder
trace = Recorder("calendar", "为小组创建一次周会")
trace.event("write", "create_meeting", "unknown")
trace.event("read", "list_meetings")
trace.event("finish").append("candidate.jsonl")
```

动作支持 read、write、approve、stop、retry、finish、ask。结果支持 ok、unknown、denied、error、pending。单选强制步骤请标 forced=True。工具名、场景名要稳定且脱敏。每版 1–500 条，单条至多 100 步，合并至多 300 题，HTTP 上传上限 3 MB。也可用 sdk.from_messages 转换串行 Chat Completions 记录，需传工具名到动作、调用 ID 到结果的映射。不推断并行调用和任意文本日志。sdk.upload 使用 RP_ENDPOINT 和 RP_KEY。

抽取写入未知、审批中、已拒绝、同工具连续错误、单次错误五种情况。以场景、脱敏目标和历史动作前缀精确配对。不同目标或不同路径单列，强制动作与截断样本不计命中。重复上下文出现相反评分时标分歧。普通路径单列无风险点，不计入通过率。脱敏可能合并不同目标，需人工抽查。盲题不附后续动作，用户自己填写的目标也应避免泄题。

## 两种在线实验

在启动前通过环境变量 DEEPSEEK_API_KEY 配置密钥。默认模型 deepseek-flash，可用 DEEPSEEK_MODEL 调整。优先离线检查，确认可以外发后再批准。自动隐藏部分邮箱、手机号、密钥，无法保证清除全部敏感数据。请先自行处理源文件，不上传生产凭证。

- 续答对比在同一模型上分别使用 A、B 提示词，只生成下一步动作。可选给 B 附带同项目其他集合的已确认经验，按风险筛选、同场景优先，最多两条。排除当前集合所有相同题号，人工笔记仍可能泄题。做单变量实验时保持其他设置相同。
- 模型复核只审查 B 首个观测动作与准则，分歧留给人工检查。两种在线模式都不会执行返回的动作。独立脚本 evalhub.pilot --online 会自动批准合成样例并产生实际费用。
- 请求 ID 在项目内去重。审批有效期 15 分钟，绑定计划摘要。逐题持久化，续答 A 完成后可接着做 B。暂停在当前调用返回后生效。超时或重启后租约到期的未决调用冻结，核对后跳过或取消，跳过计入预留额度。服务不会自动重发计费不明的请求。
- 预算按输入字节估算预留、返回的 tokens 结算，时间为调用执行累计，均非硬性账单或端到端 SLA。项目复核长期存库，任务状态与审批记录单独存储。浏览器按项目保存最近预算、题量，不保存项目密钥。

## 存储与交付

本机数据库和初始项目密钥在 runs/hub，注意限制目录读取权限。服务端从密钥映射项目及 owner、reader 角色。读者可查看项目内全部报告及提示词，不能修改。项目隔离在应用层，管理员审批允许同一人操作。单进程轮询调度，适合小规模本地试用，不对公网开放。

可选 Compose 需设置 RP_KEYS 为 JSON 对象，键为随机长密钥（至少 24 字符），值为项目名与角色组成的数组。RP_DB_PASSWORD 使用随机十六进制字符串并妥善保存。执行 docker compose up --build，访问 http://127.0.0.1:8765 手动登录。数据库使用持久卷，Redis 缓存不可变评测集 300 秒。缓存异常回源数据库。容器使用独立存储，当前仅验证配置解析。

```powershell
python -m unittest evalhub.test_hub
python -m evalhub.cli examples/hub/baseline.jsonl examples/hub/corrected.jsonl
python -m evalhub.cli examples/hub/baseline.jsonl examples/hub/regression.jsonl
```

CLI 退出 0 为通过，1 为退步或持续失败，2 为样本不足、截断或未配对等需复核情况。执行异常也可能非零，需查看日志。工作流默认使用固定样例验证门禁逻辑。团队接入时要用自己的两版实际轨迹替换。浏览器检查另需 Node、Playwright 和 Chromium。
