# Changelog

## v2.1.0

Single-chat workflow uses Codex only. Added path-free checkpoint records, pre-review regression checks, grouped UI delivery and project lessons. Existing review gates remain in force.

## v2.0.0

- 新增四种流程模式、风险分级、合并交付模板及增量复审。
- 支持按额度选模、断点接续和独立任务并行。
- 新增 flow2.py 与测试，补充维护者重大更新同步规则。

## v1.0.0

首个公开版本，提供 `ai-native-sdlc-single-chat`。

- 主聊天编排，执行与审核代理使用独立上下文，逐关记录审核和返工。
- 提供额度优先、平衡和质量优先预设，支持任务和关口内的临时覆盖及恢复。
- 提供候选清单、状态接续、返工计数、验收索引和证据台账的只读工具。
- 补充安装、示例、MIT 许可证和自动测试工作流。
