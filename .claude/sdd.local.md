# SDD Local Settings

interview_depth: medium    # easy | medium | hard — plugin-wide default for specify/clarify/design (see _shared/interview-depth.md)
artifact_language: uk      # en | uk (any language tag) — language pipeline DOCUMENTS are written in; headings + machine tokens stay English (see _shared/artifact-language.md)
tdd: true                  # enforce red→green→refactor
team_mode: false           # true → agent team via TeamCreate
workflow_mode: auto        # auto → dynamic Workflow; off → never
max_parallel_agents: 3     # integer >=1 — fan-out cap for team/workflow modes (1 = sequential)
isolation: worktree        # worktree | inplace (parallel>1 => forces worktree)
stop_on_red: true          # halt on a red that survives escalation, vs drop-and-continue
max_red_retries: 3         # integer >=1 — RED->GREEN attempts before escalation
gate_lint: true            # true | false — include lint in the per-task gate
gate_vet: true             # true | false — include vet / static-analysis in the per-task gate
require_integration: auto  # auto | always | never (Docker-probed)
auto_commit: per_task      # per_task | per_phase | off
branch_strategy: feature   # feature | current
cmd_test_unit: ""          # empty = autodetect (escape hatch)
cmd_test_integration: ""
cmd_lint: ""
cmd_vet: ""
model_test_author: sonnet     # per-role model; inherit = session model
model_implementer: sonnet
model_reviewer: opus
judgment_model: opus       # opus | fable — one switch for ALL judgment agents
effort_test_author: medium    # per-role effort; raised to high on escalation
effort_implementer: medium
effort_reviewer: high
dashboard_enabled: true    # true → opt into the SDD visual dashboard
dashboard_port: 4178       # integer — loopback port the dashboard binds

## What each key does

- **interview_depth** — easy | medium | hard. The plugin-wide default for the depth dial of the Q&A skills (specify / clarify / design). The dial controls how much each skill decides itself and how much it asks you. It only pre-selects the recommended option. You can still select a different option for each run, or give --depth= to skip the question.
- **artifact_language** — en | uk (any language tag; default en). The language of the pipeline documents. Only the prose changes: paragraphs, table cells, diagram labels. The structure stays English: section headings verbatim from the template, frontmatter keys and values, verdict literals.
- **tdd** — when false, the engine skips RED and writes code directly. It gives a warning.
- **team_mode / workflow_mode** — inputs for the decision tree. If both can apply, team_mode has priority.
- **max_parallel_agents** — the fan-out limit for team/workflow modes. 1 forces sequential mode.
- **isolation** — worktree gives each parallel agent its own git worktree. inplace edits the checkout directly and sets parallel work to 1.
- **stop_on_red** — true: a red that stays after escalation stops the run. false: drop that task and continue.
- **max_red_retries** — the number of RED->GREEN tries before escalation.
- **gate_lint / gate_vet** — include lint / vet in the per-task gate.
- **require_integration** — auto: run integration tests if Docker answers. always: BLOCK if Docker is absent. never: skip integration tier.
- **auto_commit** — per_task (default), per_phase, or off (the user makes the commits).
- **branch_strategy** — feature: make sure work is on a feature branch. current: commit on the current branch.
- **dashboard_enabled** — true | false (default false). Opt into the SDD visual dashboard. Run /sdd:start after you enable it. Bun must be installed.
- **dashboard_port** — integer (default 4178). The loopback port that the dashboard binds.
