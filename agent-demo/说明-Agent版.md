# 说明 · 求职助手 Agent 版（一页版）

> 交付日期：2026-12-22　·　目录：`D:\求职助手Demo`　·　入口：`启动Demo.bat`（默认打开 `求职助手-Demo-Agent版.html`）
> 回退：`启动接线版Demo.bat`（原 `求职助手-Demo-接线版.html` 未改动）　·　完整说明：`README.md` §2-C

## 1. 新增了什么（相对接线版）

- **「对话 · Agent」tab**：用自然语言指挥，消息里自动展示本轮工具步骤（`1. parse_resume ✓ · 16507ms`）；原 5 个页面（准备/待办/审核台/跟进/复盘）行为不变，只是按钮改走同一套工具层。
- **原生 `tool_calls` 主循环**：`messages = system（规则+当前状态+长期记忆+用户明确要求+摘要）+ 最近 12 条 + 新消息`；`maxIter=8` 轮数熔断；同工具同参数连续 3 次熔断；模型/网络失败只报错不自动重试、状态不崩。
- **7 个工具**（`TOOLS` 注册表，自动生成 `TOOL_DEFS`）：`parse_resume`、`analyze_jd`、`write_opener`、`decide_job`、`mark_sent`（高风险，Agent 调用先弹确认）、`retro_summary`、`query_state`。参数先过 JSON Schema 校验，不合法就返回「错在哪 + 当前值 + 应为什么格式」诊断书，让模型自己改。
- **外层状态机**：`prep / todo / review / follow / retro / error`，`prep` 与 `error` 拒绝写操作，其它阶段放行写入工具（保原按钮路径）；`/reset` 或「重置流程 → prep」可重置。
- **三层记忆**：窗口 12 条 / >24 条或 >3000 tokens 自动压成 1 条本地摘要 / `S.memory.notes`（偏好，≤12）+ `S.pins`（「记住…」，≤6）；每次请求只带 system + 最近 12 条（对齐 user 边界），以上不可驱逐区永远在 system 里。
- **调试面板**：对话页右上勾选「调试面板」，每轮发给模型的 messages（system/user/assistant[tool_calls]/tool[tool_call_id]）可见；每轮标题带「耗时 · tokens」，面板顶部有合计「总 X · N 轮 · 模型 X · 工具 Xms」；控制台入口 `window.__agent`。
- **发送提示 + 耗时（v3.2）**：键位不变——**Ctrl+Enter 发送 · Enter 换行**，输入框下方常驻一行灰字提示（不只写在 placeholder 里），中文输入法组字时按 Ctrl+Enter 不误发；每条回答头部显示「共 N 轮 · 本轮 X（模型 … + 工具 …ms）」；带 tool_calls 的中间步骤只显示一行「第 N 轮 · 模型 … · 请求 1 个工具：query_state(…)」，不再出现空的「助手 · 第 1 轮」气泡；报错气泡带「失败 · Xs」；老对话消息（无耗时字段）照常显示。
- **启动脚本**：`launch.ps1` 默认指向 Agent 版（不存在时自动回退接线版）；新增 `启动AgentDemo.bat`、`启动接线版Demo.bat`。

## 2. 最短演示路径（约 3 分钟）

1. 双击 `启动Demo.bat` → 设置里确认「AI 已连接 · glm-4-flash」→ 导入 `sample\demo_seed.demo.json`。准备页可直接把 `.pdf/.docx/.md` 简历拖进上传区（或点击选择）自动转成纯文本，再点「AI 拆成能力档案 →」；旧版 `.doc` 请先另存为 `.docx`（详见 README §2-C-8）。待办页「粘贴一份新 JD」也支持截图识图：BOSS 直聘不能复制时 `Win+Shift+S` 截图后在 JD 文本框直接 `Ctrl+V`，或点「识别 JD 截图」/拖图（一次最多 3 张，默认 `glm-4v-flash`，设置页可改视觉模型），识别文本会填入文本框、改完再点「分析这份 JD」（详见 README §2-C-12）。
2. 进「对话 · Agent」→ 输入「查一下现在状态」→ 按 **Ctrl+Enter** 发送（Enter 只是换行；输入框下方常驻提示「Ctrl+Enter 发送 · Enter 换行」）→ 看到一行「第 1 轮 · 模型 … · 请求 1 个工具：query_state(…)」和最终回答「共 N 轮 · 本轮 X（模型 … + 工具 …ms）」；`本轮工具` 里有 `1. query_state ✓`。
3. 发一句组合任务（附简历 + JD）：`把这份简历拆成能力档案，再分析这份 JD，建议投就写开场话术，不用再问我` → 看到 `parse_resume → analyze_jd → write_opener` 三步；切待办/审核台可见新岗位与话术。
4. 发「demo12 投」「demo04 已经发出去了，标记已发」（会弹确认框）、「复盘一下」「记住：我不投销售岗」各看一眼。
5. 勾「调试面板」再发一条 → 看每轮 messages；`停止Demo.bat` 后再发一条 → 看报错文案（不白屏、不重试），`启动Demo.bat` 后同会话可继续。
6. 刷新页面 → 对话、阶段、岗位、档案都在。

## 3. 怎么加一个新工具

在 `求职助手-Demo-Agent版.html` 的 `var TOOLS=[ … ]` 里追加一项 `{name, description, parameters(JSON Schema), returns, risk, timeout, handler}`；需要限制状态就在 `transitionFor` 的 `switch` 加一行 `case`；再在 `tests/test_agent.mjs` 加用例。`TOOL_MAP / TOOL_DEFS / executeTool / agentRun` 不用改。

## 4. 验证结果（2026-12-22，`node tests\test_agent.mjs`：**PASS 119 / FAIL 0**；`--skip-live` 离线 105 项同样全过）

- T1 真模型一句话组合任务：48.0s / 4 轮 / 3 工具全 ✓，新岗位「广州云栈智能…」判「投」85 分，话术已写，状态→review。
- T2 非法参数：直接 `executeTool("decide_job",{decision:"再看看"})` → 诊断书、不执行、状态不变；mock 循环里诊断作为 `role:"tool"` 回传，模型下一轮改「投」成功。
- T3 `maxIter=2` 强停 →「已达最大轮数，任务未完成（max_iterations=2）…」；T4 连续 3 次同参 →「⛔ 熔断…已拦截」且模型能收尾。
- T5 断 8787 →「⚠️ 本轮调用失败…不会自动重试」只请求 1 次、状态不变；重启代理后同会话继续成功。
- T6 刷新恢复 + 悬空 tool_calls 自动补占位；T7 26 条→15 条、摘要+不可驱逐区都在；T8 调试面板渲染出 `[system]`/`[tool tool_call_id=…]`。
- 回归 12/12：原 5 页按钮（拆简历 / 分析 JD / 写话术 / 标记已发 / 跟进 / 复盘 / 测试连接 / 导入 12 条 / 7 视图 render）全过；状态机 8/8。
- v3 简历上传：自动化 A1~A6 共 32 项全过；另用 Chrome 159 headless 实测 M1~M8：真 `.docx`（mammoth）→ 390 字、中文 `.pdf`（pdf.js）→ 382 字、`.md` 清洗 → 295 字，三者都能拆出档案（`evOk` 回查机制生效）；v3.1 起 `.docx` 每个 Word 段落压成一行，不再每行之间夹空行（与 PDF 行结构一致，实测 docx/pdf 均为 15 行、0 个空行对）；扫描件 PDF / `.doc` / `.png` / >5MB / 损坏文件各自提示且原文本不动；刷新后文本仍在；真实鼠标点击可开文件选择框、拖拽可用、解析中 disabled；CDN 被拦时报「解析库没加载上…」页面不崩，解除后重试成功。
- v3.2 发送提示 + 耗时：自动化 B1~B7（22 项）+ T1-h/i（真模型耗时口径，总 53363ms = 模型 27119 + 工具 26239，差 5ms）；Chrome 159 headless 实测：Enter 只换行（`"查一下现在状态\n"`、不发消息）、Ctrl+Enter 发出；常驻提示「Ctrl+Enter 发送 · Enter 换行」输入后仍可见；真模型 2 轮 →「第 1 轮 · 模型 1.1s · 请求 1 个工具：query_state({"include_jobs": true})」、最终「共 2 轮 · 本轮 4.9s（模型 4.9s + 工具 1ms）」、调试面板「总 4.9s · 2 轮 · 模型 4.9s · 工具 1ms / 第 1 轮 · 1.1s · 2008 tokens / 第 2 轮 · 3.7s · 2099 tokens」；停代理 →「失败 · 0.0s」（23ms），重启后同会话成功（总 3990ms = 模型 3985 + 工具 0，差 5ms）；刷新后耗时仍在，v3.1 老消息注入后正常显示、无 undefined/NaN；输入法组字时 Ctrl+Enter 不误发。

## 5. 已知限制

- 同轮多个 `tool_calls` 串行执行；「清空对话」是整段清空、摘要不可回看；摘要为本地确定性拼装（不调 LLM）。
- `error` 安全态仅由 `state.cur` 非法触发；工具报错、模型失败不进 error（保证断网恢复后可继续）。
- `mark_sent` 确认用浏览器 `window.confirm`（测试可用 `window.__agentConfirm` 注入）。
- 上游 `glm-4-flash` 高峰偶发慢/读超时（代理 120s → 502），表现就是 T5 报错文案，重发即可。
- 上传解析（v3）纯前端：扫描件/图片型 PDF 不 OCR、旧版 `.doc` 不支持；`cdn.jsdelivr.net` 偶发连接重置，代码自动重试 3 次，仍失败就重试或直接粘贴文字（`.md/.txt` 不依赖 CDN）。
- 不改 `zhipu_proxy.py`、不改 4 个 prompt 正文、不动 `adapt_export.py`、不引框架、不拆文件。