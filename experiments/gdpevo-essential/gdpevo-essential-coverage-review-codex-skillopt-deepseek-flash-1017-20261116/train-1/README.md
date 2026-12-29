# Training provenance

- Method: `skillopt`; scenario: `coverage-review`.
- Training: one scenario-specific run; the five held-out test tasks were not used for training.
- Selected source recorded in all 15 test configurations: `skillopt-coverage-review-train/2026-11-16__05-12-51/train_tasks__QH6xmG9/artifacts/submission/skill`.
- The 15 test configurations contain identical injected `SKILL.md` text.
- [Example test configuration](https://github.com/Peiyuan-Wang/gdpevo-codex-toolkit-traces/blob/7c4486e3ea483c4b5d60d32725120eb2eb486804/experiments/gdpevo-essential/gdpevo-essential-coverage-review-codex-skillopt-deepseek-flash-1017-20261116/traces/test/attempt-1/coverage-review-test-001/result.json).
- The frozen `final-skill/SKILL.md` reproduces the text embedded in those configurations.
- Source archive: [skillopt-coverage-review-train.tar.gz](https://github.com/Peiyuan-Wang/gdpevo-codex-toolkit-traces/blob/7c4486e3ea483c4b5d60d32725120eb2eb486804/reproducibility/training-archives/skillopt-coverage-review-train.tar.gz).
- Skill in archive: `skillopt-coverage-review-train/2026-11-16__05-12-51/train_tasks__QH6xmG9/artifacts/submission/skill/`.
- Harbor trial result in archive: `skillopt-coverage-review-train/2026-11-16__05-12-51/train_tasks__QH6xmG9/result.json`.
- The archived skill matches the text embedded in every test configuration.
- Checkpoint skill files with identical contents (a match alone does not establish which checkpoint was selected):
  - `records/state/epoch_0/skill/SKILL.md`
  - `records/state/epoch_1/SKILL.md`
  - `records/state/epoch_2/SKILL.md`
  - `records/state/epoch_3/SKILL.md`
  - `records/state/epoch_4/SKILL.md`

## Score and usage

- The score, where available, is the Harbor verifier score for the exported training answers; it is not a held-out test score or necessarily the skill selection mean.
- `score_std` is null because the training was run once. Unknown score, time, cost, duration, or token totals are null rather than estimated.
- Recorded duration covers the coordinator execution interval of this job. For resumed runs, the total duration is unknown and is left null.
- A complete token total is reported only when the coordinator and delegated session records can be reconciled; resumed, interrupted, missing, incomplete, or duplicated records are not treated as complete.
- `usage-audit.json` identifies the retained coordinator usage, delegated usage, missing records, duplicates, and interruptions. Known components are not the total for incomplete runs.
