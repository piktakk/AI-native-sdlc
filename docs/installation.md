# 安装与更新

[English](#installation-and-updates) · [返回快速上手](../README.md#快速上手)

本指南适用于 2.6.0。全流程需要支持独立子代理的 Codex。可选本地工具使用 Python 3.10+ 与 UTF-8。

默认快速流程由 A 一次交付简版设计、实现和自测，独立 B 审核同一候选。子代理资源预设为平衡（默认）、额度优先和质量优先，各档均保留适用的审核和验收要求。 [资源预设](../README.md#资源预设)

安装本技能不会安装或更新 Oil。前端[调研](../skills/ai-native-sdlc-single-chat/references/research.md)默认先读并使用 `oil-ux`、`oil-ui`、`oil-motion-effect`，再按联网要求查证。核对实际入口及配套目录。仅逐项查明不可用、不适用或受用户限制时跳过该项，记依据、替代和缺口。沿用七关和原有工具。

## 通过 Codex 安装

把四行作为一条消息发送至 Codex。`main` 会随仓库更新。需要复现固定版本时，使用已核实的发布提交。

```text
$skill-installer
从 piktakk/AI-native-sdlc 安装
分支 main
skills/ai-native-sdlc-single-chat
```

## 手动安装与更新

Codex 显示名为 **AI原生开发流程**，目录与调用名仍为 `ai-native-sdlc-single-chat`。已有单聊天 2.3、2.4、2.5 的调用可继续使用。如同时安装了早期双聊天版 `ai-native-sdlc`，先确认是否需要保留。迁移时保存原任务的停靠点与审核记录，经授权将旧目录移到扫描范围外，检查旧项目中是否还有指向双聊天版的引用。

1. [下载 main 源码 ZIP](https://github.com/piktakk/AI-native-sdlc/archive/refs/heads/main.zip)并解压，从中定位 `skills/ai-native-sdlc-single-chat`。
2. 首次安装时将整个目录复制到用户级 `~/.agents/skills/` 或项目级 `.agents/skills/`。已有安装先查 Codex 实际加载的入口。确认在途写入已停止并保存接续点，把旧目录和自定义修改完整备份到 Codex 扫描范围外，再原位更新。避免同时加载同名副本。
3. 按[安装核对](../skills/ai-native-sdlc-single-chat/references/checks.md#安装核对)比对完整文件集合及逐文件 SHA-256。旧包缺脚本时使用可信来源的工具。打开项目聊天输入 `$`，检查 Skill 可见、`SKILL.md` 标为 2.6.0，执行 `python -B <实际安装路径>/scripts/sdlc.py --help`。路径含空格时给脚本路径加引号。如未发现 Skill，检查目录层级并重启 Codex。 [查找位置](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)
4. 需要回退时，暂停相关指派，把已更新目录移出扫描范围，从完整备份还原到原位置，重新核对文件集合、摘要和入口。项目中的任务记录、交接和候选照原流程接续。旧自由文本可用 `status` 只读定位，`resume` 给出线索并返回非零，按原件人工恢复。 [核对工具](../skills/ai-native-sdlc-single-chat/references/checks.md#当前状态)

旧项目继续沿用已有交接、未闭意见和返工计数。无需转换旧回执或度量文件。总帮助应列出 `resources` 和 `batch`。可在安装目录运行 `python -B scripts/sdlc.py batch --help` 只读检查入口。

## Installation and updates

This guide covers 2.6.0. The full workflow requires Codex with separate subagent contexts. The optional local tools use Python 3.10+ and UTF-8.

Fast is the default workflow. A delivers a short design, the implementation, and test results in one assignment. An independent B reviews the same candidate. The subagent resource presets are balanced (default), quota priority, and quality priority. Each keeps the applicable review and acceptance requirements. [Resource presets](../README_EN.md#resource-presets)

Installing this skill leaves Oil installations untouched. For frontend [research](../skills/ai-native-sdlc-single-chat/references/research.md), first read and apply `oil-ux`, `oil-ui`, and `oil-motion-effect`, then follow the user's web access instructions. Check active entries and companion directories. Skip an individual skill only for verified unavailability, inapplicability or user restrictions. Record why, the fallback and any gaps. The seven gates and tools are unchanged.

Send these four lines as one message in Codex. The `main` branch moves with the repository. Use a verified release commit when you need to reproduce a specific version.

```text
$skill-installer
Install from piktakk/AI-native-sdlc
Use branch main
skills/ai-native-sdlc-single-chat
```

The Codex display name is **AI原生开发流程**. The directory and invocation ID remain `ai-native-sdlc-single-chat`. Existing single-chat 2.3, 2.4 and 2.5 calls still work. If the earlier two-chat `ai-native-sdlc` skill is also installed, confirm the migration scope, preserve its task and review records, and move it outside the discovery paths only when authorized. Check older projects for references to that ID.

1. [Download the main source ZIP](https://github.com/piktakk/AI-native-sdlc/archive/refs/heads/main.zip), extract it, and locate `skills/ai-native-sdlc-single-chat`.
2. For a fresh install, copy the whole directory to `~/.agents/skills/` for user-wide use or `.agents/skills/` at the project root. For an update, locate the active installation first. Confirm that active writers have stopped, save the resumption point, and back up the full directory and any customizations outside Codex's discovery paths. Update in place and keep one active copy.
3. Compare the installed file set and per-file SHA-256 hashes with the source. Open the project chat, type `$`, check that the skill appears and that `SKILL.md` identifies 2.6.0, and run `python -B <actual-install-path>/scripts/sdlc.py --help`. Quote the script path if it contains spaces. If the skill is missing, check the directory nesting and restart Codex. [Discovery guide](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)
4. To roll back, pause the relevant assignments, move the updated directory outside the discovery paths, and restore the full backup to the original location. Recheck the file set, hashes, and skill entry. Resume using the project's existing task records, handoffs, and candidates. For legacy free-text records, `status` shows read-only excerpts, while `resume` provides clues and exits nonzero for manual recovery. [Check commands](../skills/ai-native-sdlc-single-chat/references/checks.md#当前状态)

To compare the entire installed skill with a trusted release, use the release copy of scripts/sdlc.py as TOOL. First confirm that both trees are stable and contain no links or reparse points. SOURCE and INSTALLED are the parent directories containing the named skill. Use a verified revision for REV.

```text
python -B TOOL freeze --root SOURCE --revision REV --scope ai-native-sdlc-single-chat
python -B TOOL verify-snapshot --root INSTALLED --revision REV --manifest skill.json --sha256 SHA
```

Save the successful first output as UTF-8 skill.json outside the checked trees. Use its actual SHA-256 as SHA in the second command. Resolve any missing, extra or changed files before relying on the installation. Separately check Codex discovery and the loaded path. Keep existing handoffs, open findings and retry counts. No conversion of receipts or measurements is required. Check that `resources` and `batch` appear in the help. From the installed skill directory, run `python -B scripts/sdlc.py batch --help` to check the batch command.

[Back to Quick start](../README_EN.md#quick-start)
