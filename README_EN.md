# AI-native SDLC for Codex

**2.6.0** Codex only. Fast is the default. Choose express, fast, standard, or strict according to the risk of the change. [Adaptive workflow](skills/ai-native-sdlc-single-chat/references/adaptive.md)

**One chat for software delivery, with independent implementation and review.**

Set the goal, constraints, and stopping point. In fast mode, A delivers a short design, the implementation, and test results in one assignment. An independent B reviews the same candidate. Keep the goal, acceptance criteria, and references in the existing issue if available, with separate records for implementation and review.

For large jobs, budget parallel disk use by volume. Run a positive and a negative control through the same test and reporting path. Save each result as it finishes. After an interruption, verify the originals and fill only the gaps. In the first review, trace writes to each reader and check the full message and state after reopening. Small changes can stay in the existing issue. Existing records need no conversion.

| What to check | Optional local command |
| --- | --- |
| Disk space for concurrent jobs | [resources](skills/ai-native-sdlc-single-chat/references/resources.md) |
| Expected failure reasons and missing acceptance results | [batch](skills/ai-native-sdlc-single-chat/references/batch.md) |
| Missing paths, mismatched roles or installed builds | [scenarios](skills/ai-native-sdlc-single-chat/references/checks.md#组合场景) |
| First-round findings, issues introduced during rework, substantive retries and time to acceptance | [metrics --review](skills/ai-native-sdlc-single-chat/references/checks.md#首审与返工) |
| Last result and active assignments | [status / resume --compact](skills/ai-native-sdlc-single-chat/references/checks.md#任务断点) |
| File changes between review rounds | [delta](skills/ai-native-sdlc-single-chat/references/checks.md#比较两次清单) |
| Receipts against original files | [brief --evidence-root](skills/ai-native-sdlc-single-chat/references/checks.md#可选的原件核对) |
| Overlapping wait intervals and reruns | [metrics](skills/ai-native-sdlc-single-chat/references/checks.md#时长与返工归因) |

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

After installing, type `$` in your project chat and select **AI原生开发流程** or type `$ai-native-sdlc-single-chat` directly. For manual installation, updating an existing copy, or finding the skill, see the [installation guide](docs/installation.md#installation-and-updates).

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

## How research informs requirements

Once intent is clear, [research](skills/ai-native-sdlc-single-chat/references/research.md) informs the specification. Reuse current evidence for small changes (R0), investigate a specific question (R1), or study the full scope of a new product or redesign (R2). Follow the user's web access instructions and stopping point. A research-only request ends with findings and sources. The seven gates remain unchanged.

For frontend work, first read `oil-ux`, `oil-ui`, and `oil-motion-effect` and apply relevant guidance. Then take open questions to the web for examples and primary sources. Check each skill even offline or when reusing evidence. Skip one only when it is demonstrably unavailable, outside its remit, or restricted by the user. Record the reason, fallback and remaining gap. Keep using the other applicable skills.

For a filter dialog, first decide what survives cancellation, how to place actions and where focus should return. Then check whether the target component supports that behavior. Summarize sources and trade-offs in the specification and map each adopted decision to testable acceptance criteria. Keep the [full research record](skills/ai-native-sdlc-single-chat/assets/research.md) as an attachment or in the same issue.

## How one round works

<p align="center">
  <img src="docs/images/workflow-en.png" width="520" alt="The main chat sets scope and assigns work. A implements and tests the candidate. B reviews it independently and records findings. The main chat checks the evidence and decides whether to request rework, advance, or report and stop.">
</p>

Work starts at the gate supported by existing evidence and proceeds to the endpoint you authorize. The ordinary approval path requires a recorded independent pass, verified closure of required fixes, and supporting evidence. The default limit is three automatic rework attempts per gate or independently approved work slice. Strict changes retain each applicable review gate. The main chat reports the outcome, verification gaps, and how to resume when it reaches the endpoint, exhausts the available retries, or needs a decision. [Skill and stages](skills/ai-native-sdlc-single-chat/SKILL.md) · [Orchestration rules](skills/ai-native-sdlc-single-chat/references/orchestration.md)

## Resource presets

| Preset | When to use it |
| --- | --- |
| **Balanced** (default) | Routine work with effort matched to complexity and risk |
| **Quota priority** | Short handoffs and reuse of valid evidence |
| **Quality priority** | More analysis and independent checks for consequential changes |

All presets preserve role separation and approval requirements. Task risk determines the required checks. [Preset rules](skills/ai-native-sdlc-single-chat/references/presets.md)

## Requirements and checks

The full workflow requires Codex with separate subagent contexts. Optional tools use Python 3.10+ and its standard library. They support UTF-8 pipes, test receipt checks, and metrics for comparable tasks. The main chat checks the original records when resuming from a read-only excerpt of a legacy record. Workflow references and templates are written in Chinese. [Check commands](skills/ai-native-sdlc-single-chat/references/checks.md)

<details>
<summary>Run regression tests from the repository root</summary>

```sh
python -B -m unittest discover -s skills/ai-native-sdlc-single-chat/scripts
```

</details>

[Changelog](CHANGELOG.md) · [MIT license](LICENSE)
