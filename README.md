# AI-native SDLC for Codex

[English](README_EN.md) · [安装指南](docs/installation.md) · [使用示例](examples/csv-export.md) · [版本记录](CHANGELOG.md)

在一个 Codex 聊天中完成软件开发交付。主聊天负责派工和判断何时进入下一关，执行代理负责实现和自检，独立审核代理按规格核对固定候选并逐轮留档。用户决定交付终点和需要人工确认的事项。

## 快速开始

在支持 `$skill-installer` 的 Codex 中请求：

```text
$skill-installer install https://github.com/13558619177/AI-native-sdlc/tree/v1.0.0/skills/ai-native-sdlc-single-chat
```

首次使用时，指定任务和终点：

```text
$ai-native-sdlc-single-chat 修复空数据导出时丢失 CSV 表头的问题。
保持现有接口，补回归测试，推进到本地验证通过。
```

同一聊天后续可说「继续」「只复审这一轮」或「这个阶段用额度优先，完成后恢复平衡」。主聊天按当前意图判断是否需要启动流程。查询进度和解释代码通常直接处理。

## 流程

```mermaid
flowchart LR
    User["用户设定范围和终点"] --> Main["主聊天派工"]
    Main --> A["A 执行、自检、提交候选"]
    A --> B["B 独立审核、留档"]
    B -->|需修改| Main
    B -->|通过或阻塞| Gate["主聊天核对结论和证据"]
    Gate -->|符合放行条件且有下一关| Main
    Gate -->|达到终点或需人工决定| End["报告结果和接续点"]
```

从已有证据支持的关口进入，按授权推进。完整流程包含需求意图、规格设计、构建（计划和代码两关）、验证、发布准备及运行回顾。构建自检、正式验收和实际部署分别记录。每个关口默认最多三次自动返工，必改项仍未关闭时由主聊天按停止条件交回。

| 资源预设 | 适用情况 |
| --- | --- |
| 额度优先 | 精简上下文并复用已有证据 |
| 平衡（默认） | 根据任务复杂度、影响和验证难度安排子代理 |
| 质量优先 | 对关键路径投入更多分析和独立复核 |

资源预设与轻量、标准、严格风险等级独立。三档共享角色边界、必要测试、审核留档和放行条件。“性能优先”可用作资源档位“质量优先”的别名。详见[资源预设](skills/ai-native-sdlc-single-chat/references/presets.md)。

## 运行检查

完整的执行与独立审核需要支持独立子代理的 Codex 环境。可选的只读候选与台账工具使用 Python 3.10+，仅依赖标准库。

```sh
python -B -m unittest discover -s skills/ai-native-sdlc-single-chat/scripts -p "test_*.py"
```

- [Skill 入口](skills/ai-native-sdlc-single-chat/SKILL.md)
- [候选、状态和证据校验](skills/ai-native-sdlc-single-chat/references/checks.md)
- [MIT 许可证](LICENSE)
