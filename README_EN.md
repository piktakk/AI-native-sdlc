# AI-native SDLC for Codex

Run software delivery in one Codex chat. One subagent implements and tests changes. A separate subagent reviews the exact candidate and records each round. You set the scope and stopping point. The main chat coordinates assignments, rework, and approval to proceed.

[简体中文](README.md) · [Installation guide](docs/installation.md) · [Worked example](examples/csv-export.md) · [Changelog](CHANGELOG.md)

## Quick start

### 1. Install the skill

Send these four lines as one message in a **Codex chat**. The request pins the installation to `v1.0.0`.

```text
$skill-installer
13558619177/AI-native-sdlc
Ref v1.0.0
skills/ai-native-sdlc-single-chat
```

After installation, type `$` in your project chat and look for `ai-native-sdlc-single-chat`. If it is missing, restart Codex or follow the [manual install guide](docs/installation.md). The full workflow requires Codex with independent subagent contexts.

### 2. Give it a bounded task

Open a Codex chat in the project you want to change. State the **goal, constraints, and stopping point**. This example assumes your project already exports CSV files.

```text
$ai-native-sdlc-single-chat
Keep the header on empty CSVs.
Keep the API and column order.
Test empty and non-empty input.
Stop after local verification.
Show the tests and review record.
```

The balanced preset is the default. The main chat coordinates implementation and review, then reports the results after local verification. If it needs permissions, evidence, or a decision, it explains how to resume.

### 3. Continue in the same chat

| To do this | Say something like |
| --- | --- |
| Resume the active task | “Continue the current task.” |
| Review the current candidate only | “Review this round only. Skip rework.” |
| Change the preset for one gate | “Use quota priority for implementation, then restore balanced.” |

Code explanations and status questions usually get a direct answer. Subsequent development requests in the same chat can reuse the active skill preference.

## One delivery and review cycle

<img src="docs/images/workflow-en.png" width="552" alt="The main chat dispatches work, A implements and tests it, and B reviews independently and records findings. The main chat then directs rework, advances to the next gate, or reports and stops.">

The usual path to approval requires a recorded independent pass, verified closure of required fixes, and evidence that project requirements are met. The default limit is three automatic rework attempts after the first review per gate or independently approved work slice. The main chat reports the handoff when it reaches the authorized endpoint, hits the limit, or needs a human decision. [Orchestration rules](skills/ai-native-sdlc-single-chat/references/orchestration.md)

The gates cover intent, specification, build plan, implementation, verification, release readiness, and operational follow-up. Work can start at a gate supported by existing evidence. Build checks, formal acceptance, and deployment have separate records. [Skill and stages](skills/ai-native-sdlc-single-chat/SKILL.md)

## Resource presets

| Preset | When to use it |
| --- | --- |
| Quota priority | Keep handoffs short and reuse valid evidence |
| Balanced (default) | Allocate effort according to task complexity and risk |
| Quality priority | Spend more effort on analysis and independent checks for consequential changes |

The risk tier determines which checks are required. All presets preserve independent review, evidence, and authorization boundaries. [Preset rules](skills/ai-native-sdlc-single-chat/references/presets.md)

## Check tools

The optional read-only tools check candidate snapshots, task state, acceptance indexes, and evidence ledgers. They use Python 3.10+ and the standard library. The workflow references and templates are written in Chinese. [Check commands](skills/ai-native-sdlc-single-chat/references/checks.md)

Maintainers can run the regression suite from the repository root.

```sh
cd skills/ai-native-sdlc-single-chat
python -B -m unittest discover -s scripts
```

[MIT license](LICENSE)
