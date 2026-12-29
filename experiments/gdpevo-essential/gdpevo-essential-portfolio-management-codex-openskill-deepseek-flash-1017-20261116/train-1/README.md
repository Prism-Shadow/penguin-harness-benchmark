# Training provenance

- Method: `openskill`; scenario: `portfolio-management`.
- Training: one scenario-specific run; the five held-out test tasks were not used for training.
- Selected source recorded in all 15 test configurations: `openskill-portfolio-management-retry-train/2026-11-16__02-43-24/train_tasks__z6fsrfQ/artifacts/submission/skill`.
- The 15 test configurations contain identical injected `SKILL.md` text.
- [Example test configuration](https://github.com/Peiyuan-Wang/gdpevo-codex-toolkit-traces/blob/7c4486e3ea483c4b5d60d32725120eb2eb486804/experiments/gdpevo-essential/gdpevo-essential-portfolio-management-codex-openskill-deepseek-flash-1017-20261116/traces/test/attempt-1/portfolio-management-test-001/result.json).
- The frozen `final-skill/SKILL.md` reproduces the text embedded in those configurations.
- Source archive: [openskill-portfolio-management-retry-train.tar.gz](https://github.com/Peiyuan-Wang/gdpevo-codex-toolkit-traces/blob/7c4486e3ea483c4b5d60d32725120eb2eb486804/reproducibility/training-archives/openskill-portfolio-management-retry-train.tar.gz).
- Skill in archive: `openskill-portfolio-management-retry-train/2026-11-16__02-43-24/train_tasks__z6fsrfQ/artifacts/submission/skill/`.
- Harbor trial result in archive: `openskill-portfolio-management-retry-train/2026-11-16__02-43-24/train_tasks__z6fsrfQ/result.json`.
- The archived skill matches the text embedded in every test configuration.
- The local final-skill copy removes excess trailing blank lines from these files; the archive and test configuration retain the exact original content:
  - `SKILL.md`
  - `scripts/README.md`
  - `scripts/__init__.py`
  - `skills/allocation-committee-views/SKILL.md`
  - `skills/asteria-data-contract/SKILL.md`
  - `skills/credit-portfolio-rebalance/SKILL.md`
  - `skills/equity-correlation-review/SKILL.md`

## Score and usage

- The score, where available, is the Harbor verifier score for the exported training answers; it is not a held-out test score or necessarily the skill selection mean.
- `score_std` is null because the training was run once. Unknown score, time, cost, duration, or token totals are null rather than estimated.
- Recorded duration covers the coordinator execution interval of this job. For resumed runs, the total duration is unknown and is left null.
- A complete token total is reported only when the coordinator and delegated session records can be reconciled; resumed, interrupted, missing, incomplete, or duplicated records are not treated as complete.
- `usage-audit.json` identifies the retained coordinator usage, delegated usage, missing records, duplicates, and interruptions. Known components are not the total for incomplete runs.
