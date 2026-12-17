# 安装与使用 · Installation and usage

## 在 Codex 中安装

在提供 `$skill-installer` 的环境中，可指定 GitHub 上的 Skill 子目录。下面的命令固定到首发版本。

```text
$skill-installer install https://github.com/13558619177/AI-native-sdlc/tree/v1.0.0/skills/ai-native-sdlc-single-chat
```

也可[下载这个版本的源码 ZIP](https://github.com/13558619177/AI-native-sdlc/archive/refs/tags/v1.0.0.zip)。解压后，将完整的 [`ai-native-sdlc-single-chat`](../skills/ai-native-sdlc-single-chat) 子目录放入用户的 `~/.agents/skills/`，或项目的 `.agents/skills/`。保留 `SKILL.md`、`agents/`、`assets/`、`references/` 和 `scripts/` 的相对位置。已有同名安装时，先定位原位置，更新该副本以避免重复入口。找不到 Skill 时重启 Codex。参见 [Codex 技能目录](https://learn.chatgpt.com/docs/build-skills)。

## 使用与接续

在 Codex 里调用 `$ai-native-sdlc-single-chat`，交代需要完成的变更、允许的范围和停止点。例如「只复审，不返工」或「只完成构建和开发自检」。完整执行需要宿主提供独立子代理。只读校验命令需要 Python 3.10+，依赖与用法见[仓库首页](../README.md)。

## Install and invoke

Run the installer prompt above if `$skill-installer` is available. For a manual install, extract the archive and copy the full [skill directory](../skills/ai-native-sdlc-single-chat) into `~/.agents/skills/` for your user or into `.agents/skills/` for a project. Update the existing copy if the same skill is already installed. Restart Codex if the skill does not appear. See the [official discovery guide](https://learn.chatgpt.com/docs/build-skills).

Invoke `$ai-native-sdlc-single-chat` and specify the deliverable and authorized endpoint. See the [CSV example](../examples/csv-export.md) or return to the [English README](../README_EN.md).
