# 安装与更新

[English](#installation-and-updates) · [返回快速上手](../README.md#快速上手)

## 通过 Codex 安装

在 Codex 聊天中把以下内容作为一条消息发送。示例固定到 `v1.0.0`。

```text
$skill-installer
从 piktakk/AI-native-sdlc 安装
版本 v1.0.0
skills/ai-native-sdlc-single-chat
```

## 手动安装与更新

1. [下载 v1.0.0 源码 ZIP](https://github.com/piktakk/AI-native-sdlc/archive/refs/tags/v1.0.0.zip)并解压。
2. 找到 `skills/ai-native-sdlc-single-chat`，复制整个目录到下面其中一个位置。用户级为 `~/.agents/skills/`，项目级为项目根目录的 `.agents/skills/`。目标目录形如 `.agents/skills/ai-native-sdlc-single-chat/SKILL.md`。
3. 如果已有同名 Skill，先定位旧副本，在原位置更新。确认自定义修改已备份，避免在多个位置重复安装。
4. 在项目聊天输入 `$`，查看是否出现 `ai-native-sdlc-single-chat`。如未出现，重启 Codex 并检查 `SKILL.md` 是否多嵌套了一层目录。 [Codex Skill 查找位置](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

## Installation and updates

Send the following as one message in Codex.

```text
$skill-installer
Install from piktakk/AI-native-sdlc
Use tag v1.0.0
skills/ai-native-sdlc-single-chat
```

For manual installation, [download the v1.0.0 source ZIP](https://github.com/piktakk/AI-native-sdlc/archive/refs/tags/v1.0.0.zip) and extract it. Copy the entire `skills/ai-native-sdlc-single-chat` folder into `~/.agents/skills/` for user-wide use, or into `.agents/skills/` at the project root. If you already installed the skill, back up any customizations and update the existing copy to avoid duplicate entries.

Type `$` in the target project chat and look for `ai-native-sdlc-single-chat`. If it is missing, restart Codex and check that the installed folder contains `SKILL.md` directly. [Official discovery guide](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

[Back to Quick start](../README_EN.md#quick-start)
