# 本地核对工具

按需使用 [sdlc.py](../scripts/sdlc.py)，命令示例在项目根执行。`TOOL` 指安装目录下的 `scripts/sdlc.py`，使用 Python 3.10+。核对命令只读。`flow2.py note` 追加备注，单独运行 `example_batch.py` 才会新建示例目录。大批作业先核[资源预算](resources.md)，昂贵测试先[校准并分项留证](batch.md)。0 为机械检查一致或定位命令已完成，1 为不一致或仍需核对，2 为输入有误或旧记录须人工恢复。主聊天按[放行依据](workflow.md#关口放行依据)核对原件和授权后决定下一步。

## Windows UTF-8 管道

数据输出和诊断分别走 stdout 与 stderr。结构化状态、快照、度量和回执可按 UTF-8 读取，输入文本接受 UTF-8 BOM 和 CRLF。旧记录定位输出为文本。PowerShell 主机也需按 UTF-8 解码原生命令输出。以结构化 run.md 为例，按实际安装路径替换下列 `$SdlcTool`。

```powershell
$SdlcTool = 'path/to/scripts/sdlc.py'
$PreviousOutputEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $SdlcStateOutput = python -B $SdlcTool status --run run.md
    $SdlcExit = $LASTEXITCODE
    if ($SdlcExit -eq 0) {
        $SdlcStateOutput | ConvertFrom-Json
    }
} finally {
    [Console]::OutputEncoding = $PreviousOutputEncoding
}
```

保存需要归档的输出时，成功后用 `Set-Content -Encoding UTF8` 写入获准路径，用 `Get-Content -Encoding UTF8` 读取。不同 PowerShell 版本可能写出不同的 BOM 和换行。摘要对最终保存的原始字节计算。保持 JSON 输出与错误流分离。

## 当前状态

轻量任务直接沿用[编排记录](../assets/run-state.md)。对已有自由文本，`status --run run.md` 返回 0，只摘录带行号的首部最多 16 行、尾部最多 8 行，每行最多 180 字符。`resume --run run.md --root .` 和 flow2 对应别名提供同样线索，并返回 2。可能冲突及无法判定时的提示均要求回查原件。页首可能较新，历史记录也可能带着更新的暂停指令。工具仅定位，须人工核对当前适用的任务、授权和最新审核。旧文本的 `check-gate` 返回非零，原件保持原样。重复、未闭合或无效的结构化块按输入错误处理。

需要结构化状态时，可在当前状态区使用唯一的 `sdlc-state` JSON 围栏，余下历史按原样追加。主聊天只更新这一个状态区。下例为待修改时的字段示意，尖括号内容按原件填入。

```sdlc-state
{
  "task":"T","gate":"03-code","slice":"S2","endpoint":"03-code",
  "owner":"〈主聊天引用〉","workspace":"〈实际项目根〉","skill":"〈入口〉",
  "authority":"〈授权来源与要求〉","risk":"严格，升级恢复",
  "resource_policy":{"default":"额度优先","task_id":"T","overrides":{"03":"质量优先"}},
  "candidate":"s2-03","previous_approved":"s1-02","status":"待修改",
  "next_action":"A 按 F-02 修复后送审","open_issues":["F-02"],
  "pending":[],"inflight":[],"writes":["src","tests","docs/handoff.md"],
  "limit":3,"accepted_rework":{"03-code/S2":["S2-A02","S2-A03"]},
  "snapshot":{"path":"docs/s2-03.json","sha256":"〈清单原始字节摘要〉"},
  "upstream":[{"path":"docs/plan-review.md","sha256":"〈上游记录摘要〉"}],
  "evidence":[{"path":"docs/handoff.md","sha256":"〈交接摘要〉"}],
  "review":{"task":"T","gate":"03-code","slice":"S2","candidate":"s2-03",
    "snapshot_sha256":"〈同一清单摘要〉","round":"R03","result":"需修改",
    "independent":true,"path":"docs/S2-review.md","sha256":"〈审核原件摘要〉"},
  "delivered":"导入预览","development":"回归检查待补","acceptance":"未开始",
  "release":"未发布","unverified":"旧版重试","decision":"暂无"
}
```

- 用关口 ID 表示 endpoint，附加终点条件写入 authority。无切片填 `-`。首次开始的 01-intent 或独立分诊 06-operate 可填 `upstream: []` 并写 `start_basis`。无固定候选或审核时对应字段填 null，不能据此放行。把会影响放行的输入版本一并绑定。原件按项目根相对路径定位，流程文档可独立更新，更新后须人工核对受影响的引用。
- 派工前将预登记项加入 inflight，记录原指派 ID、角色、写入范围、预期交付。派发后补代理引用、选档、实际状态与最后进展。确认结束和交接后才移至历史。pending 列待保存、顺序未定、未合并及其他阻断。原始返工指派 ID 仅在 A 已接收时登记，按关口/切片保留各组历史，恢复时沿用同一 ID。跨关口时不要清除旧组。
- `status --run run.md` 显示当前状态和派工。换用 `rework` 看已登记去重计数与余额，换用 `report` 看简短进度。主聊天核对实际接收证据、可见中断及连续无进展记录。
- `resume --run run.md --root .` 会显示状态并检查在途、待核项、快照和所列原件。未关闭意见需接着处理。先核对实际工作区、所有权、用户最新要求和代理状态，未核实时暂停派工。
- `check-gate --run run.md --root .` 仅用于复核主聊天拟记录的跨关口放行或终点结案。额外检查终点、执行交接或证据原件、审核对象与轮次、独立通过声明和未结必改项。同关口内切片之间的接续先用 resume，手工核对剩余授权范围。额度耗尽仍可接受最后一次返工的有效通过。脚本核对已填字段与文件摘要，无法验证文字结论、外部新轮次、登记的完整性或审批权限。逐级判断放行、正式裁决及确认仍按[工作流](workflow.md#关口放行依据)人工核对。

## 资源预设记录

可选的 `resource_policy` 只供当前聊天接续，旧记录缺省按平衡显示。主聊天根据[用户切换范围](presets.md#听懂切换范围)维护。上例在构建阶段临时采用质量优先，进入验证后恢复额度优先。

- `default` 保存本聊天默认。有临时设置时 `task_id` 须与 task 一致。overrides 的键可用 `task`、两位阶段号或完整关口 ID。多项适用时按关口、阶段、任务、聊天的顺序选取。
- 主聊天在完成或取消对应范围时删除该项，按用户明确的恢复要求更新外层设置。额外的结束条件或指定恢复档写在当前状态的交接说明里。单次指定和在途代理实际选档记在指派中，不改默认值。
- status、resume 和 report 的 `recorded_preset` 是按已保存范围推算的派工偏好，已完成任务只显示聊天默认。命令只读。实际派工前优先核对最新用户要求、单次指定和在途状态，不能从偏好推断某个代理的实际模型。

## 候选清单

```text
python -B TOOL freeze --root . --revision s2-03 --scope src --scope tests --scope docs/spec.md --absent src/old.py
python -B TOOL verify-snapshot --root . --revision s2-03 --manifest docs/s2-03.json --sha256 <送审前记录的清单摘要>
```

将 freeze 输出保存到扫描范围以外的独立文件，按原始字节计算 SHA-256 并登记。以基线差异核实 scope 完整性，路径使用根下的相对路径和正斜线。文件目录递归核对，增加、缺失、修改及声明删除后重现均须处理。单独列文件只覆盖这些文件。工作区变更与交付包需分别指定实际根。流程记录、构建缓存等排除的依据由主聊天核实。

复跑路径可用 `--scope replay.json --replay replay.json` 加入检查。用结构化参数表示从当前根复跑的命令，例如下列文件。

```json
{"revision":"s2-03","argv":["python","-B",{"file":"tests/check.py"},"--input",{"file":"src/data.json"}]}
```

每个 file 必须在本次清单范围内。其余参数只接收字母、数字、下划线和连字符。脚本只核对声明的版本和文件路径，绝不执行参数。旧目录即使仍存在，也不能用来替代本次的根与输入。复杂命令或文档里的自由文本由 A、B 核对实际 cwd、参数、产物和日志。

### 安装核对

先定位 Codex 实际加载的入口，核 `SKILL.md` 的名称和版本、`agents/openai.yaml` 的显示名。用可信发布副本的工具核同名子目录。先确认两棵树可信、静止且无链接或重解析点。SOURCE 和 INSTALLED 均指各自的父目录，REV 为已核实的来源标识。只选择该技能，避免扫描其他目录。

```text
python -B TOOL freeze --root SOURCE --revision REV --scope ai-native-sdlc-single-chat
python -B TOOL verify-snapshot --root INSTALLED --revision REV --manifest skill.json --sha256 SHA
```

两步之间将第一步的成功输出以 UTF-8 保存到检查范围外的 skill.json，SHA 用该文件原始字节摘要。缺件、多件或内容漂移都要核实，包括换行差异。保留原件与在途记录，确认有效版本和授权后再更新。命令只比较所选目录，仍须单独核实 Codex 能否发现和调用该入口。

## 比较两次清单

复审前用两份已生成的 `freeze` 清单和先前独立保存的原始字节摘要定位改动。命令只读两份清单，核摘要和主要字段，不访问清单内的文件。工作区仍用 `verify-snapshot` 验证。

```text
python -B TOOL delta --before OLD_SHA old.json --after NEW_SHA new.json --expect-modified src/list.py
```

- `added`、`removed`、`modified`、`unchanged_count` 只描述两份清单的差异。清单中少了文件，不一定表示工作区中已删除。
- `--expect-modified` 可重复，指定两版都应存在且内容摘要应变化的路径。新增、移出或内容不变的目标列入 `missing_modifications`。范围、声明删除或复跑文件列表的变化记入 `coverage_changes`。任一列表非空时输出差异并返回 1，须人工核对范围。摘要不符返回 1 且无差异表，格式错误返回 2。
- 返回 0 仅表示上述检查一致。版本标识、摘要或文件有变化，仍需对照原意见检查实际修改的段落、触发条件和回归结果。

开发期对照两份清单、实际差异和依赖关系，沿用已有交接中的一行即可。下表为两种互斥的例子。

| 变更与使用方 | 相邻路径与必跑项 | 沿用依据 |
| --- | --- | --- |
| 仅列表局部样式，详情不引用 | 列表长文字、空态、进入详情与返回 | C1 导出原件 E1 可沿用。导出代码、依赖、输入样本、环境和表头断言逐项相同，已核新安装 |
| 列表与导出共享读取依赖更新 | 全量适用检查，含分页、导出、失败与重试 | 旧版结果只作对照 |

逐项注明原候选和证据出处、代码与依赖、输入、环境与实际安装、驱动和断言的等效理由。检查共享依赖、清单覆盖或适用范围是否变化。共享依赖或清单覆盖变化、影响未知、关键风险或正式发布，均扩大至全部适用检查。差异为空也要核真实安装物与环境。

## 验收索引

原有 AC 列表继续使用[台账约定](stages/04-verify.md#可选的验收台账校验)。已有项目可从获准规格或对应的计划矩阵生成索引。

```text
python -B TOOL index --spec spec.md --matrix plan.md --section "## 5. 验收安排与状态"
python -B TOOL check-evidence --spec spec.md --matrix plan.md --index index.json --index-sha256 <已核实索引摘要> --revision s2-03 --evidence evidence.json
```

选择唯一的二级标题，读取该节内含子标题的全部规范管道表格。首列以编号开头，可跟空格和说明，支持 B01、B35-a、V01 等。以报错行号排查空项、重复、错列、缺少边界或混入的其他表格。生成结果携带完整规格与矩阵摘要、各项行号和首列原文。表格若就在规格中，两个参数指定同一文件。

A 在规格或计划交接中列出完整范围，B 核对所有适用表格、正文、子项和映射后，主聊天固定索引原始字节摘要。解析范围外的正文不会自动成为条目。混合格式无法完整提取时，可人工编制 `{"spec_sha256":"〈规格摘要〉","items":[{"id":"B01","line":12,"anchor":"原文定位片段"}]}`，行号从 1 起算，片段应在该行只出现一次。人工索引省略 --matrix，由 B 对照规格逐项复核完整性。引用已核实的摘要，避免用待检查文件自行证明自身有效。仅验部分时按原台账规则重复指定 --acceptance-id，必须有范围依据。

## 本地助手

用 `python -B` 加安装目录中的 [flow2.py](../scripts/flow2.py) 路径。下面用 `FLOW` 指代该脚本。

- `snapshot`、`resume` 分别转发上文 `freeze`、`resume`。自由文本的 resume 显示首尾提示后返回 2。
- `diff OLD.json NEW.json` 比对两份已核来源的清单。0 表示涉及文件无变更，1 输出文件变更，2 表示输入有误或范围、声明删除、复跑文件变动须人工核查。
- `note 路径/run.md 当前文件SHA256 "单行进展"` 仅供主聊天在可信路径、确认唯一写入后追加。参数为非空可打印文本，最多 500 字符。摘要过期时拒绝。历史备注追加后，当前状态仍按原流程更新。禁止填秘密。

### 测试回执

每份回执是 UTF-8 JSON 对象，例如 `{"candidate":"s2-03","check":"单测","status":"PASS"}`。从固定候选和适用测试计划取预期值。

```text
python -B FLOW verify lint.json 单测.json --candidate s2-03 --expect-check lint --expect-check 单测
```

候选必须为非空字符串，按原值精确匹配。检查名必须为非空字符串，去首尾空白后比较。每个报告路径和检查名只用一次，报告里的重复 JSON 键视为输入失效。报告缺失、结构或字段无效、候选不符、状态非 `PASS` 或有额外检查均返回 1。提供 `--expect-check` 时也核查缺少通过回执的预期项，按每项重复给参数。传空白或重复参数值返回 2。原 `verify lint.json 单测.json` 仍可用，核查所给回执来自同一候选，省略预期清单时整项遗漏无法发现。stdout 每个报告一个 `[路径, "PASS" 或 "INCOMPLETE"]` JSON 行，具体诊断走 stderr。核对结果只对应所给回执，实际测试、台账覆盖与证据真实性仍须核原件。

### 交接摘要

已有同一候选的自动化回执时，可把以下 JSON 输出作为工单附件。沿用既有台账即可，无需为工具重填。先从独立核实的候选清单和测试计划取摘要与检查 ID，避免从结果倒推预期。TOOL 为 [sdlc.py](../scripts/sdlc.py) 路径，SHA 为候选清单的 64 位十六进制 SHA-256。示例中的 SHA 需替换为实际值。

```text
python -B TOOL brief --candidate SHA --expect-check UNIT --expect-check DEVICE unit.json device.json
```

- 每份 UTF-8 JSON 回执如 `{"candidate":"SHA","check":"UNIT","status":"PASS"}`。检查 ID 以 ASCII 字母或数字起始，其余可含字母、数字、点、下划线和短横线，区分大小写。状态可为 PASS、FAIL、BLOCKED、NOT_RUN。扩展字段不进入摘要。旧的中文检查名或文本版本号继续使用上节 verify。
- 输出 candidate 和按计划排列的 checks，每项含 check、status、原始字节的 sha256，摘要统一小写。缺少回执时保留 MISSING 和 null。可先不给任何文件预览缺项。只有全部 PASS 才返回 0，缺项或未通过返回 1。错版、无效输入、重复或计划外检查返回 2，不输出摘要。
- 收到 B 的正式交接及原件 SHA-256 后，可在回执文件名前加 `--returned 审核摘要 原件路径`，相符时附 review_sha256，内容不符返回 1 且无摘要。草稿不作输入。仅使用可信、无并发写入的本地文件。
- 回执状态只反映报告者的声明。仍须核实际命令、候选和证据原件，补上验收映射、边界和失败原因。摘要匹配无法判断独立性、是否最新、结论和授权，命令不放行。

#### 可选的原件核对

默认模式沿用原回执。需要逐份核原件时，在回执文件名之前加一次 `--evidence-root DIR`。每份提供的回执都要附相对路径 `reference` 和原件字节摘要 `reference_sha256`，包括未通过的回执。尚无回执时省略该文件，保留预期检查 ID，结果仍为 MISSING。

```text
python -B TOOL brief --candidate SHA --expect-check UNIT --evidence-root proof unit.json
```

```json
{"candidate":"SHA","check":"UNIT","status":"PASS","reference":"logs/unit.txt","reference_sha256":"LOG_SHA"}
```

把 SHA 和 LOG_SHA 换成实际的 64 位十六进制摘要。原件位于 `proof/logs/unit.txt`，按原始字节读取。仅对可信、静止的本机目录使用。根目录上级由调用者核实，根本身和下面的原件路径不得经过符号链接或重解析点。路径以正斜线分隔，禁止绝对路径、点段、盘符和 Windows 保留名称。只接受普通文件。原件缺失、不符或字段不合法时返回 2 且不输出摘要。核对通过的条目增加 `reference_sha256`，不打印文件内容。根约束仅适用于回执内的原件，命令行指定的回执和审核原件仍由调用者选择。该检查不能判定报告是否真实或授权通过。

### 组合场景

高风险改动可先从验收范围选一两条组合路径。先定计划，运行后再从实测独立提取标签。只传可信、静止的本机 UTF-8 JSON 文件。以下用 SHA、PLAN_SHA、LOG_SHA 分别代替候选清单、计划文件、原始记录的 64 位十六进制 SHA-256，均按最终文件字节计算。

plan.json 示例。翻页期间发生重排，导出集合仍完整且唯一。

```json
{"candidate":"SHA","paths":[{"id":"P1","entry":"export","state":"page1","event":"reorder","action":"next","expect":"complete-unique"}]}
```

actual.json 示例。expect 指本次实际使用的断言标识，结果另填 status。

```json
{"candidate":"SHA","plan_sha256":"PLAN_SHA","results":[{"id":"P1","entry":"export","state":"page1","event":"reorder","action":"next","expect":"complete-unique","status":"PASS","evidence_sha256":"LOG_SHA"}]}
```

```text
python -B TOOL scenarios --plan plan.json
python -B TOOL scenarios --plan plan.json --actual actual.json
```

- 每项含唯一 id、入口 entry、初态 state、途中事件 event、后续动作 action、预期或返回目标 expect。需要时在两侧各填准备身份 setup、登录身份 login、断言主体 subject（三者可不同），或设备 device 与安装产物摘要 installed，也可两组都用。每个设备与组合单独编号。除摘要外使用 [brief](#交接摘要) 的区分大小写的脱敏 ID 格式。
- 计划非空且不填状态。实测只列一批，保留其他尝试。PASS 和 FAIL 必附 evidence_sha256。BLOCKED 和 NOT_RUN 可省略摘要，标签指计划项。未提供实测或缺项显示 MISSING。输出按计划列 checks，全 PASS 返回 0，漏项或未通过返回 1。格式错误、未知字段、重复、计划外项目、候选或计划摘要不符、标签错配返回 2，无部分报告。
- 工具仅比声明。核原件时为 P1 另备独立回执 p1.json，如下例。用 [brief 的原件核对](#可选的原件核对) 实读 proof/logs/p1.txt，逐项比对两份输出的 candidate、id 与 check、status、evidence_sha256 与 reference_sha256。摘要不同就回查来源。还须人工核实执行命令、安装、断言与覆盖。两种工具都不判放行。

```json
{"candidate":"SHA","check":"P1","status":"PASS","reference":"logs/p1.txt","reference_sha256":"LOG_SHA"}
```

```text
python -B TOOL brief --candidate SHA --expect-check P1 --evidence-root proof p1.json
```

### 任务断点

保留一处最新断点，沿用原记录中的任务、候选、原指派、写入范围和阻塞项。结构化 `sdlc-state` 可增加以下可选字段。

```json
{"recovery":{"last_result":"A2 已完成单测，见 proof/unit.json","recheck":"python -B tests/smoke.py","remaining":"核实 A3 设备回执"}}
```

```text
python -B TOOL status --run run.md --compact
python -B TOOL resume --run run.md --root . --compact
```

`--compact` 读取原始记录并显示它的 SHA-256、当前责任人、有效预设、在途和待核项、返工余额、恢复提示等。上游与证据长列表只显示数量，单次覆盖、未到期的临时预设、历史和缺项仍查原记录。`recorded_only` 表示来自登记，宿主真实状态需另核。仅 `resume` 会继续执行原有一致性检查，未通过时即使已有输出也不能据此继续。提示里的命令只作定位，核实来源、参数和授权后再决定是否执行。

自由文本可在行首写 `SDLC-NEXT A3 设备复测在途，先查交接 tests/A3.md`。加 `--compact` 时除首尾和告警外，还会定位最后一条这样的行，最多显示标记后 180 个字符。它可能过时。`resume` 对自由文本仍返回 2，必须回查原件。

有恢复需要时，在主交接留任务、原指派、状态、必要摘要与原件定位。可用 `python -B CHECKPOINT T1 A2 started`，`CHECKPOINT` 指 [checkpoint.py](../scripts/checkpoint.py)。通用参数为 `TASK ASSIGNMENT STATE [标签=已有SHA256 ...]`，状态可用 started、implemented、tested、review、blocked。脚本只输出含 UTC 和摘要的一行 JSON，文件路径写在获准交接中。摘要引用恢复前按原件重核。

短进展可用 `note` 追加。断点超过 500 字符时，把完整记录留在执行交接，主聊天用短备注记录任务、原指派、状态、完整原件路径与完整 SHA-256。保留完整标识、意见编号与摘要。短任务可直接沿用已有记录。本地记录要保存于可信且无并发替换的位置。若用 `.local/sdlc/`，先核 `git check-ignore` 与 `git ls-files`；路径未忽略或被跟踪时用仓库外私有位置。提交范围排除私有断点、原始证据和本地项目经验。

## 可选度量

需要比较流程效率时，先固定计时起止点。并行准备与审核重叠的区间只计一次，无法分离的等待记未知。按同类任务比较耗时、首审和漏检，单次样本不外推提速。从已授权的交接和实测记录补一份 UTF-8 JSONL。每行是一项任务或独立切片。所用分类在比较期间保持一致。一组以 `kind/risk/environment/workflow/mode/preset` 区分，比较同一类、相同风险与环境下的各版本、模式或预设。工具只读指定文件。

```text
python -B TOOL metrics --input summary.jsonl
```

下列为合成示例，`-` 表示未切片，`0` 为已实测的零，`null` 和省略字段为未知。

```jsonl
{"task":"T1","slice":"-","kind":"UI修复","risk":"常规","environment":"Windows","workflow":"2.2","mode":"快速","preset":"平衡","elapsed_s":90,"waiting_s":0,"first_review":"pass","usage":{"value":500,"unit":"tokens"},"cost":{"value":0.02,"unit":"USD"}}
{"task":"T2","slice":"-","kind":"UI修复","risk":"常规","environment":"Windows","workflow":"2.2","mode":"快速","preset":"平衡","elapsed_s":110,"waiting_s":null,"first_review":"changes","usage":{"value":2,"unit":"requests"},"cost":{"value":0.15,"unit":"CNY"}}
```

前八项标识都是必填的非空字符串。可填首个可用结果、总耗时和等待秒数 `first_usable_s/elapsed_s/waiting_s`，非负整数 `assignments/reworks/checks_run/checks_reused/missed_issues`，以及 `first_review` 的 `pass/changes/blocked`。用量和费用为 `{"value": 数值, "unit": "单位"}`，时长、用量、费用均须为有限非负数。每对 `task/slice` 只出现一次。无效行或重复条目带行号报错，退出 2。

输出按组列样本数、已知／缺失数、数值中位数与首审结果计数。示例中总耗时中位数为 100 秒，等待有 1 条实测 0 秒和 1 条未知。tokens 与 requests、USD 与 CNY 各自汇总。可见用量的单位还应采用一致的计量口径。样本不足就报告数量及缺失情况，费用以可见实测为依据。

### 时长与返工归因

主聊天在长任务结束或中断交接时，按已有记录整理样本。优先复用时间戳，使用同一起点、同一终点和同一任务范围，接续同一切片时更新原样本。以下为合成示例。

```jsonl
{"task":"T3","slice":"S1","kind":"UI修复","risk":"常规","environment":"本机","workflow":"2.4","mode":"快速","preset":"平衡","clock":{"start":"2026-01-01T08:00:00Z","first_usable":"2026-01-01T08:01:00Z","end":"2026-01-01T08:02:00Z"},"intervals":{"waiting_s":[[10,30],[20,45]],"recovery_s":[[100,110]]},"reworks":0,"environment_reruns":1,"driver_fixes":1,"recoveries":1}
```

- 可选 `clock` 中起止时间必填，首个已确认可用的时间可省略。格式为带时区的 ISO 时间，如上例的 Z 或 +08:00，可用 1–6 位小数秒。自动推算 `elapsed_s` 和提供了时间戳的 `first_usable_s`，同一指标不能再填数值。例中总耗时 120 秒，首个可用结果耗时 60 秒。
- `intervals` 可给 `waiting_s` 和 `recovery_s` 各自一组相对起点的秒数区间。各组内部对重叠部分只计一次，例中等待 35 秒、恢复 10 秒。空数组表示实测为零，缺少该组且无数值表示未知。给出区间的指标不能另填数值。未知总耗时仍可合并区间，不推算总耗时。
- 时长和端点须有限、非负且区间不得倒置。总耗时已知时，首个可用结果、等待、恢复及各端点均不得超过它。各指标可能重叠，不把它们相加。并行做其他工作的时间不当作纯等待。
- `reworks` 沿用实际接收的返工指派次数。`environment_reruns` 计环境原因复跑批次，`driver_fixes` 计测试驱动修订次数，`recoveries` 计中断后接续次数，均为可选非负整数。一个批次按同一原因只计一次。漏检、用量和费用无可靠来源时保持未知。

### 触发与依据

只写一条「触发 → 依据 → 受影响输入与动作」。沿用下节的 `metrics --review` 分类和 source，单列需求调整的确认来源及范围。

| 触发与依据 | 受影响输入与动作 |
| --- | --- |
| 产品漏列，R1 对照原规格 | 修产品并复审，正式返工为 substantive |
| 工具读错输出列，日志 L1 | 修驱动并校准，重跑依赖该断言的路径。原件完整且只修汇总可按原口径复算，正式指派为 driver |
| 设备离线，状态 E1 | 恢复实测环境，普通复跑记 environment_reruns |
| 新增列名要求，确认 S2 | 更新规格，重核适用关口。问题来源可记 spec，正式实质修订计 substantive |
| 中断后证据已全，回执 P1 | 只补报告，接续记 recoveries |

正式返工按已接收的原指派 ID 去重，换代理保留计数，普通复跑和恢复另列。混合与未知保留 mixed、unknown 及各自依据。产品有误仍须计数和复审。工具变化只沿用已证明等效且不受影响的原件。

若起止来自同一阶段的 UTC 回执，等待来自已剔除并行工作的两条阻塞记录，可把下行存为 stage.jsonl，运行 `python -B TOOL metrics --input stage.jsonl --review`。该阶段共 20 秒，两段纯等待并集 15 秒。部分窗口不能推算整个开发周期。未取得可靠时间就省略相应值，核实无等待才填 `[]`。不凭静默推断等待、用量或费用。

```jsonl
{"task":"T5","slice":"stage","kind":"export","risk":"normal","environment":"local","workflow":"2.5.1","mode":"standard","preset":"balanced","clock":{"start":"2026-01-01T00:00:00Z","end":"2026-01-01T00:00:20Z"},"intervals":{"waiting_s":[[0,10],[5,15]]},"review":{"window":"partial"}}
```

### 首审与返工

需要复盘时运行 `python -B TOOL metrics --input samples.jsonl --review`。每次只传一个 `--input`，重复传入时退出码为 `2`，标准输出为空。只读显式指定的本机普通文件。保留原分组，另按输入顺序输出每个 task、slice 的 review 明细。不开此选项时仍按旧格式处理。下例首轮发现 1/2，后续新增中确认返工引入 1/1，实质返工一次，从开发到验收完成用时 120 秒。

```jsonl
{"task":"T4","slice":"export","kind":"fix","risk":"normal","environment":"local","workflow":"2.5","mode":"standard","preset":"balanced","elapsed_s":120,"reworks":1,"review":{"window":"development_to_acceptance","issues":[{"id":"F1","origin":"first","source":"R1"},{"id":"F2","origin":"introduced","source":"R2"}],"assignments":[{"id":"A2","kind":"substantive","source":"R1"}]}}
```

- 同一范围的第一次正式独审为首轮，分审合并。若设计组和代码组分开统计，各组单列 slice，代码组首次发现不能凭时间归为返工引入。只列独立必改项 issues 与已接收的正式返工 assignments。用稳定问题编号、原指派 ID 和指向原件的 source 代号，均按 brief 的 ID 语法。续修保留原发现，同一 ID 重复相同分类及出处只计一次，矛盾或与已填 reworks 总数不符报错。
- origin 取 first（首轮）、missed（首轮已有且可检）、introduced（返工造成）、extension（原问题下独立新缺口）、new_evidence、spec、mixed 或 unknown。后七类均已知首轮后新增，依据见[复审](review.md)。first_share 以全部必改为分母，introduced_share 以首轮后新增为分母，只计确认引入的分子。两者都给 numerator、denominator、ratio。零分母时 ratio 为 null。混合和未知归因在 origins 单列。首现轮次都不明时省略整个 issues。
- kind 取 substantive（实质修订规格、设计或产品）、evidence、driver、environment、recovery、mixed 或 unknown。按 kinds 查看分布。普通复跑或接续另记。混合原因保留各自证据，产品问题仍须修复复审，返工预算照计。
- 仅 window 为 development_to_acceptance 时，development_s 取实测 elapsed_s 或 clock 推算值，substantive_reworks 取完整清单中 substantive 次数。缺计时仅耗时未知，含混合或未知指派时实质次数未知。阶段、未完成或其他口径用 partial，保留阶段用时和分类，两个完整窗口指标均为 null。review 及其三项均可缺或为 null。数组只在已核全时提供，空数组表示核实为零。
