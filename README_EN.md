# AI-native SDLC for Codex

[简体中文](README.md) · [Installation](docs/installation.md) · [Example](examples/csv-export.md) · [Changelog](CHANGELOG.md)

Run a software delivery workflow from one Codex chat. The main chat coordinates work and checks each gate. An execution subagent implements changes and records evidence. A separate review subagent checks the exact candidate against the specification and records each review round. You set the scope and authorized endpoint.

## Get started

In a Codex environment with `$skill-installer`:

```text
$skill-installer install https://github.com/13558619177/AI-native-sdlc/tree/v1.0.0/skills/ai-native-sdlc-single-chat
```

Then give the skill a task and an endpoint:

```text
$ai-native-sdlc-single-chat Fix the missing CSV header when there are no rows.
Keep the current interface, add a regression test, and stop after local verification.
```

Continue in the same chat with requests such as “continue”, “review this round only”, or “use quota priority for this stage, then restore balanced”. The main chat uses the current request to decide whether to advance the workflow.

## Workflow

| Role | Responsibility |
| --- | --- |
| Main chat | Track scope, dispatch work, verify gate requirements, and handle user decisions |
| A · Executor | Produce the deliverable, tests, evidence, and handoff |
| B · Reviewer | Check the fixed candidate independently and write the review record |

The available gates cover intent, specification, build plan, implementation, verification, release readiness, and operational follow-up. Work starts at the earliest applicable gate and stops at the authorized endpoint. The default limit is three automatic rework attempts per gate or independently approved work slice.

Choose quota priority, balanced (the default), or quality priority. These presets adjust subagent resource allocation independently of the risk tier and required checks. See [preset rules](skills/ai-native-sdlc-single-chat/references/presets.md) and [the skill instructions](skills/ai-native-sdlc-single-chat/SKILL.md) for details.

## Checks

Codex needs separate subagent contexts for the full workflow. The optional snapshot and evidence tools require Python 3.10+ and use the standard library.

```sh
python -B -m unittest discover -s skills/ai-native-sdlc-single-chat/scripts -p "test_*.py"
```

See the [check commands](skills/ai-native-sdlc-single-chat/references/checks.md) and the [MIT license](LICENSE). The templates and workflow references are written in Chinese. The skill accepts task prompts in either language.
