# DSH 指令 · 判定输出补 4 个解释字段（matched / gaps / reason / summary）

> 用法：整段复制给 DSH（工作目录：本地工作空间/JD筛选与半自动化投递/）。
> 目标：让 `screen_parallel.py` 产出的 `all_1218_判定.json` 每条记录**多带 4 个解释字段**，供前端 Demo / 待投清单 / 复盘复用。
> 原则：**只暴露已有中间量，不改判定**。

---

## 0. 你的角色

你是这个项目的**脚手架工程师**，不是算法改稿人。你不改阈值、不改计分、不改三档结果，只做三件事：

1. 看清 `jd_assistant/judge.py`（及 `pipeline.py`）内部**已经算了什么**；
2. 把已经算出来的东西，按下面 schema 暴露到判定结果 dict 里；
3. 跑回归，证明 `ratio / decision / hard_ok / hard_hits` 与改前完全一致。

---

## 1. 动手前先复述（必须，5 行以内）

- 你要新增的 4 个字段分别是什么、放哪；
- 你理解的「只暴露、不重算」边界在哪；
- 你准备先看哪几个文件（judge.py / pipeline.py / config.py / profile.py / gapdb.py）；
- 你判断这 4 个字段里，哪几个能纯规则拿到、哪几个可能拿不到；
- 你认为最可能破坏回归的 1 个点。

复述完直接往下做，不用等我确认。

---

## 2. 输入与现状

- 判定输出：`boss_jd/all_1218_判定.json`，每条现有字段：`company / title / url / salary / ratio / learn / decision / hard_ok / hard_hits`
- 核心库：`jd_assistant/judge.py`（匹配度打分与三档判定）、`jd_assistant/pipeline.py`（parse → judge → 规则 → 话术 → 记账）、`jd_assistant/config.py`（FIT_PASS=0.45、FIT_MAYBE=0.35、否决项、MIN_JD_CHARS）
- 能力库：`capability_index/capabilities.jsonl`（CAP01 起，含 spoken / strong_evidence / boundary）、`jd_assistant/profile.py`、`jd_assistant/gapdb.py`
- 已有测试：`test_scoring.py / test_veto.py / test_golden_labels.py / test_acceptance.py` 等 `test_*.py`（直接 `python test_xxx.py`）

---

## 3. 要新增的 4 个字段（schema）

每条判定记录新增（原有字段一个不动）：

```json
{
  "matched": [{"skill": "提示词设计", "evidence": "JD 原句或能力卡原文，≤40 字"}],
  "gaps":    [{"skill": "SQL 取数", "hard": true, "note": "JD 写「必须熟悉 SQL」"}],
  "reason":  "一句话结论，≤60 字，引用计算依据（ratio / 命中项 / 硬否决）",
  "summary": "一句话说清这个岗做什么，≤40 字；没有就空串"
}
```

字段口径：

- **matched**：最多 6 条。`skill` 用能力档案/能力卡里的名字；`evidence` 必须是 JD 原文或能力卡原文里的句子（不许编、不许改写数字）。
- **gaps**：最多 6 条。`hard=true` 仅当 JD 写「必须 / 硬性 / 至少 N 年 / 限」或命中硬否决项；加分项、优先项 `hard=false`；`note` 写为什么。
- **reason**：一句话，必须能回到 `ratio`、`hard_hits` 或命中项；没有可说的就写「ratio=0.40，无硬否决」这类事实句。
- **summary**：只描述岗位，不评价匹配。
- 拿不到就写 `[]` / `""`，**不许编**。

---

## 4. 分步执行

### S1 · 盘点（先交这个）

读 `jd_assistant/judge.py`、`pipeline.py`，列一张 ≤6 行的表：

| 现有中间量（变量/函数/字段） | 在哪个文件 | 能不能直接给 matched/gaps/reason/summary 用 | 备注 |
|---|---|---|---|

找不到的写 `missing`，不许猜。

### S2 · 映射

- 优先复用 judge 内部已经算出的「要求项命中 / 能力匹配 / 否决命中」等中间量；
- 只有 4 个字段里确实没有任何中间量可用的，才允许新增**纯函数**从 JD 原文 + 能力卡里提取；
- `summary` 允许调用现有 `llm.py` 的 glm-4-flash 生成（单字段、temperature 0），失败降级为空串；**不得**改变 verdict / ratio。

### S3 · 改代码

- 改动范围：`jd_assistant/judge.py`（或 pipeline.py 的 judge 段）——在返回的 dict 里**新增** 4 个 key；
- 给 `screen_parallel.py` 的落盘逻辑确认这 4 个 key 会原样写进 `all_1218_判定.json`；
- 改完先只跑 5 条（用 `--limit 5` 或等价方式）到一个临时文件，别覆盖原 `all_1218_判定.json`。

### S4 · 回归（必须）

1. 拿改前判定结果当基准，比对新结果的 `ratio / decision / hard_ok / hard_hits` —— **逐条 diff 必须为 0**；
2. 跑 `test_scoring.py`、`test_veto.py`、`test_golden_labels.py`，全绿；金标 340 条口径（77.5%→94.6%）不能掉；
3. 抽 3 条人工看：matched 的 evidence 是否真在 JD/能力卡原文里（逐字可搜到）；gaps 的 hard 是否只对应「必须/硬性」。

### S5 · 写回

- 回归全过，才把全量 `screen_parallel.py` 重跑到 `boss_jd/all_1218_判定.json`（覆盖前先备份成 `all_1218_判定.bak.json`）。

---

## 5. 硬约束（违反任一条即返工）

1. 不改 `config.py` 任何阈值；不改 `FIT_PASS=0.45` / `FIT_MAYBE=0.35`；不改否决项。
2. 不重算分数、不调档；`ratio / decision / hard_ok / hard_hits` 必须与改前逐条一致。
3. 不改原有字段名；只新增 4 个 key。
4. 不编证据：`evidence` / `note` 必须能在 JD 原文或能力卡原文里逐字找到。
5. 不新增流程节点；不碰浏览器、不点按钮、不发送消息；默认 dry-run。
6. 找不到中间量就写 `[]` / `""`，不许用「通常」「一般」填空。
7. 不覆盖原判定文件前不备份。

---

## 6. 交付物

| 文件 | DoD |
|---|---|
| S1 盘点表（对话里贴出即可） | ≤6 行；列了文件与变量；找不到写 missing |
| `jd_assistant/judge.py`（或等价） | 新增 4 个字段；无其他逻辑改动 |
| 判定结果 `all_1218_判定.json` | 每条含 4 个字段；原字段 diff=0 |
| 回归记录 | 4 字段外 diff=0；test_*.py 全绿；3 条抽样原文核对通过 |

---

## 7. 回报格式（跑完回这四块，不要贴全文）

```
一、改了什么
- 文件 + 行号：
- 4 个字段分别来自哪个已有中间量 / 哪个新函数：

二、回归结果
- 旧字段 diff：0 / 非 0（列条数）
- test_scoring / test_veto / test_golden_labels：过 / 挂
- 3 条抽样：evidence 原文可搜到 是/否

三、样例 1 条（JSON 节选）

四、需要我拍板的（最多 3 条，每条两个选项）
```