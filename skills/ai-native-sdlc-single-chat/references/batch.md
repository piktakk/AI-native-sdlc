# 分项保存与批次核对

用于昂贵批测、容易中断的验证。小改可沿用原工单。执行方在每项结束时落盘，`batch` 仅读取明确给出的计划、回执及原始执行记录，不运行测试、补写文件或批准放行。

从技能目录外的私有工作区执行 `python -B EXAMPLE demo-batch`。将 EXAMPLE 换成包内 [scripts/example_batch.py](../scripts/example_batch.py) 的实际路径，传入一个尚不存在的目录。示例会新建该目录，写入合成 CSV、计划、原件和回执，各批先显示一项缺失，再只跑第二项。第一批命中指定反例后才跑第二批。每次驱动起止用本机 UTC 实测并记入 detail。候选仅为示例脚本摘要。可在该目录的 full 子目录重读结果，将 TOOL 换成脚本实际路径。

```text
python -B TOOL batch --plan plan.json --evidence-root . good.receipt next.receipt
```

## 先校准

固定候选、实际安装和测试环境。用正式测试的驱动、入口定位、断言、记录和最终汇总跑一正一反。下例都核空数据导出的完整表头。正例应得 `id,name`，反例故意提供 `name,id`。预先约定仅列顺序错误返回 1 和 `column-order`，少列或定位超时另记。错入口、错断言、错因、意外全绿或任何缺口均须停下。不同夹具或汇总器按差异补校准，合格后再另开验收批。

将下例保存为 plan.json。候选用已核清单的 SHA-256，批号每批唯一。尖括号为待替换值。用唯一检查 ID 定位本批的输入、主体及预期。ID、批号、入口、断言、错误标识均用 ASCII 字母或数字开头，可含点、横线和下划线。

```json
{"batch":"C1-smoke","candidate":"<candidate>","purpose":"calibration","checks":[
  {"id":"good","entry":"export","assertion":"header"},
  {"id":"swapped","entry":"export","assertion":"header","error":"column-order","exit_code":1}
]}
```

## 每项退出即保存

1. 驱动在 proof/ 下各写一份原始 JSON，保留实际入口、断言、原始退出码、错误标识及观察（或可回查的原始日志引用）。不得从预期回填实测值。示例为 proof/swapped.json。
2. 原件写完再单独保存回执，如 swapped.receipt。保留可信副本及摘要，每次尝试使用新文件，禁止覆盖。下一项开始前确认已保存。强制中止时由可核实退出的监督方记中断，无依据就留缺项。
3. 所有文件为 UTF-8 JSON，可有 BOM。摘要为最终文件原始字节的 64 位十六进制 SHA-256，包含换行。原件路径用正斜线，相对已核实、稳定的本地证据根，遵循[原件约束](checks.md#可选的原件核对)。计划和回执也使用显式普通文件。检查期间保持文件树稳定，按可信交接核对计划与回执摘要。

```json
{"candidate":"<candidate>","plan_sha256":"<plan>","id":"swapped","entry":"export","assertion":"header","status":"FAIL","exit_code":1,"error":"column-order","detail":"expected id,name / got name,id"}
```

```json
{"candidate":"<candidate>","plan_sha256":"<plan>","id":"swapped","status":"FAIL","reference":"swapped.json","reference_sha256":"<original>"}
```

正例改为 good，填写实际观察及引用，`status` 为 PASS，`exit_code` 为 0，`error` 为 null。FAIL 需非零整数退出码和具体错误标识。BLOCKED、INTERRUPTED、NOT_RUN 的 error 为 null，在 detail 说明原因，未取得退出码填 null，前两种也可保留非零整数退出码。未传回执为 MISSING。

## 核对与恢复

```text
python -B TOOL batch --plan plan.json --evidence-root proof good.receipt
python -B TOOL batch --plan plan.json --evidence-root proof good.receipt swapped.receipt
```

第一行列缺项，返回 1。第二行按计划顺序报告原始 status 和判断 outcome。校准计划必须同时有正反两类检查，只有全部命中 CONTROL 和 COUNTEREXAMPLE 才返回 0，反例保留 FAIL。验收另用 `"purpose":"acceptance"`、新批号和实际检查清单，每项只填 id、entry、assertion，全部 PASS 才返回 0。有 GAP 时返回 1。矛盾、重复、错计划或原件失配时仅向错误流报因，返回 2。脚本核对声明及摘要，仍须回查记录来源、断言语义、观察与真实产物。

接续先核原写者已停止、候选与安装、环境、原件和可能已执行的副作用。只有报告缺失就重汇总。确实缺跑且安全时只补缺项，显式传同计划下每项选定的一次回执。保留中断、失败及重试的历史和选择理由，不混批、不重复发起未查明的写入。必须连续同批的按项目要求整批重验。

可在技能目录运行 `python -B -m unittest discover -s scripts -p test_batch.py`。其中的演示自动填摘要，检查真实的表头对照和缺项补齐。
