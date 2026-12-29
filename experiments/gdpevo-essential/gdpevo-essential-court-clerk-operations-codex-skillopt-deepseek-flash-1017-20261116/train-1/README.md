# Training provenance

- Method: `skillopt`; scenario: `court-clerk-operations`.
- Training: one scenario-specific run; the five held-out test tasks were not used for training.
- Selected source recorded in all 15 test configurations: `skillopt-court-clerk-operations-train/2026-11-16__06-13-56/train_tasks__ZyyLQy9/artifacts/submission/skill`.
- The 15 test configurations contain identical injected `SKILL.md` text.
- [Example test configuration](https://github.com/Peiyuan-Wang/gdpevo-codex-toolkit-traces/blob/7c4486e3ea483c4b5d60d32725120eb2eb486804/experiments/gdpevo-essential/gdpevo-essential-court-clerk-operations-codex-skillopt-deepseek-flash-1017-20261116/traces/test/attempt-1/court-clerk-operations-test-001/result.json).
- The frozen `final-skill/SKILL.md` reproduces the text embedded in those configurations.
- Source archive: [skillopt-court-clerk-operations-train.tar.gz](https://github.com/Peiyuan-Wang/gdpevo-codex-toolkit-traces/blob/7c4486e3ea483c4b5d60d32725120eb2eb486804/reproducibility/training-archives/skillopt-court-clerk-operations-train.tar.gz).
- Skill in archive: `skillopt-court-clerk-operations-train/2026-11-16__06-13-56/train_tasks__ZyyLQy9/artifacts/submission/skill/`.
- Harbor trial result in archive: `skillopt-court-clerk-operations-train/2026-11-16__06-13-56/train_tasks__ZyyLQy9/result.json`.
- The archived skill matches the text embedded in every test configuration.
- Checkpoint skill files with identical contents (a match alone does not establish which checkpoint was selected):
  - `records/skillopt/state/candidates/epoch_2_slow_candidate/SKILL.md`
  - `records/skillopt/state/candidates/epoch_3_parent/SKILL.md`
  - `records/skillopt/state/epochs/epoch_2_final/SKILL.md`
  - `records/skillopt/state/epochs/epoch_3_end/SKILL.md`
  - `records/skillopt/state/epochs/epoch_4_end/SKILL.md`

## Score and usage

- The score, where available, is the Harbor verifier score for the exported training answers; it is not a held-out test score or necessarily the skill selection mean.
- `score_std` is null because the training was run once. Unknown score, time, cost, duration, or token totals are null rather than estimated.
- Recorded duration covers the coordinator execution interval of this job. For resumed runs, the total duration is unknown and is left null.
- A complete token total is reported only when the coordinator and delegated session records can be reconciled; resumed, interrupted, missing, incomplete, or duplicated records are not treated as complete.
- `usage-audit.json` identifies the retained coordinator usage, delegated usage, missing records, duplicates, and interruptions. Known components are not the total for incomplete runs.
