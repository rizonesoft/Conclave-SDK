# Documentation

What each document in `docs/` is for. The kits' own documents (the review prompts and the TODO workflow) are installed copies: change them in their kit, then run `python forge.py self-sync`.

## Working with the kits

| Document | What it covers |
| -------- | -------------- |
| [TODO workflow](todo-workflow.md) | The TODO contract: small sections, five-part steps, the generated plan |
| [Skills and rules](agent-skills-and-rules-structure.md) | Where each agent finds its skills, rules and entry docs |
| [Bosun](bosun.md) | Bosun, the queue that heavy builds and test suites take turns in |

## Review prompts

The reviewer kit fills these with `scripts/review-prompt.py` and sends them with `scripts/review-dispatch.py`.

| Prompt | Pass |
| ------ | ---- |
| [Plan review](plan-review-prompt.md) | The plan review, before a section is built |
| [Review round](review-round-prompt.md) | The round, after the build, carrying every defect lens |
| [Completion review](completion-review-prompt.md) | The completion and excellence review of the finished section |
| [Reconciliation review](reconciliation-review-prompt.md) | A reconciliation after a pass that returned gaps |
| [Design check](design-check-prompt.md) | The one design check a `Surface: yes` section gets during its build |

## Records

| Folder | What it holds |
| ------ | ------------- |
| [`specs/`](specs/) | Approved designs, one per subsystem, named by date |
| [`plans/`](plans/) | Plans and audits that shaped the roadmap, named by date |
| [`phase-runs/`](phase-runs/) | The record of each run that worked through a phase of the plan |
| [`reviews/`](reviews/) | Reviewers' findings, kept byte for byte, by domain and section |

The live plan itself is [`todo/implementation-plan.md`](../todo/implementation-plan.md), generated from the TODO files.
