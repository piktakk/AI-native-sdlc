# AI-native SDLC for Codex

**2.1** Codex only, with task checkpoints and pre-review checks. It defaults to fast mode and adapts review depth to risk. Reuse approved prototypes, parallelize independent work and review changes incrementally. [See the workflow rules](skills/ai-native-sdlc-single-chat/references/adaptive.md)

**One chat for software delivery, with independent implementation and review.**

Set the goal, constraints, and stopping point. The main chat assigns implementation and tests to one subagent and sends the resulting candidate to a separate reviewer. Each review round records what was checked and which findings still need work.

[简体中文](README.md) · [Quick start](#quick-start) · [Installation guide](docs/installation.md#installation-and-updates) · [Worked example](examples/csv-export.md)

## Quick start

### 1. Install

Send these four lines as one message in **Codex**. This example installs from the moving branch `main`.

```text
$skill-installer
Install from piktakk/AI-native-sdlc
Use branch main
skills/ai-native-sdlc-single-chat
```

After installing, type `$` in your project chat and select `ai-native-sdlc-single-chat`. For manual installation, updating an existing copy, or finding the skill, see the [installation guide](docs/installation.md#installation-and-updates).

### 2. Give it a specific task

Open Codex in the project you want to change. Use this example and substitute your goal, constraints, and stopping point.

```text
$ai-native-sdlc-single-chat
Keep the header on empty CSV exports.
Keep the API and column order.
Preserve output for non-empty inputs.
Add tests for both cases.
Stop after local verification.
Include test and review results.
```

### 3. Continue in the same chat

- **Resume** · “Continue the current task.”
- **Review only** · “Review the current candidate and record the result. Stop there.”
- **Change the preset temporarily** · “Use quota priority for implementation, then restore balanced.”

The same chat retains the active skill preference. Code explanations and status questions usually get a direct answer.

## How one round works

<p align="center">
  <img src="docs/images/workflow-en.png" width="520" alt="The main chat sets scope and assigns work. A implements and tests the candidate. B reviews it independently and records findings. The main chat checks the evidence and decides whether to request rework, advance, or report and stop.">
</p>

Work starts at the gate supported by existing evidence and proceeds to the endpoint you authorize. The ordinary approval path requires a recorded independent pass, verified closure of required fixes, and supporting evidence. The default limit is three automatic rework attempts per gate or independently approved work slice. The main chat reports the outcome, verification gaps, and how to resume when it reaches the endpoint, exhausts the available retries, or needs a decision. [Skill and stages](skills/ai-native-sdlc-single-chat/SKILL.md) · [Orchestration rules](skills/ai-native-sdlc-single-chat/references/orchestration.md)

## Resource presets

| Preset | When to use it |
| --- | --- |
| **Balanced** (default) | Routine work with effort matched to complexity and risk |
| **Quota priority** | Short handoffs and reuse of valid evidence |
| **Quality priority** | More analysis and independent checks for consequential changes |

All presets preserve role separation and approval requirements. Task risk determines the required checks. [Preset rules](skills/ai-native-sdlc-single-chat/references/presets.md)

## Requirements and checks

The full workflow requires Codex with separate subagent contexts. The optional read-only tools check snapshots, task state, and acceptance evidence using Python 3.10+ and its standard library. Workflow references and templates are written in Chinese. [Check commands](skills/ai-native-sdlc-single-chat/references/checks.md)

<details>
<summary>Run regression tests from the repository root</summary>

```sh
cd skills/ai-native-sdlc-single-chat
python -B -m unittest discover -s scripts
```

</details>

[Changelog](CHANGELOG.md) · [MIT license](LICENSE)
