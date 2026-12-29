# Clerk Operations Skill Bank

This bank is a compact, reusable procedure set for clerk-operations tasks that
combine local hearing materials, financial queues, forms, petitions, and a
court-records API. Use the three fixed Skills below. Do not skip the contract
inventory, and do not let a draft worksheet override a signed or on-record
court event.

## Required execution order

1. **`record-evidence-resolution`** — inventory the exact matters, resolve the
   governing identity, counsel, charge, disposition, status, docket, form, and
   petition facts, and record every material conflict.
2. **`financial-reconciliation`** — use the resolved facts to select only
   supported, active fees; classify holds and exclusions; compute balances and
   schedules; and calculate batch totals.
3. **`answer-contract-mapping`** — inspect the supplied answer template, map the
   resolved facts to exactly that structure, apply its ordering and vocabulary,
   and run the final structural and arithmetic checks.

Before step 1, perform a read-only contract inventory from step 3 so that the
evidence work answers the right questions. The formal handoff remains
`record-evidence-resolution` → `financial-reconciliation` →
`answer-contract-mapping`; return to an earlier Skill only when a downstream
check exposes a factual or arithmetic defect.

## Routing

| Skill | Use when | Required handoff |
|---|---|---|
| `record-evidence-resolution` | Records disagree, identifiers may collide, a disposition may be unsigned, or forms and petitions must be matched to a matter. | A matter-by-matter fact table, conflict log, and explicit holds. |
| `financial-reconciliation` | Fees, balances, installments, payment plans, licenses, probation, or batch totals are requested. | Included/excluded financial components, schedule math, date arithmetic, and totals. |
| `answer-contract-mapping` | Any answer JSON is produced or checked. | A template-conformant JSON object with no unsupported fields or prose. |

## Universal guardrails

- Match exact case, citation, petition, charge, and form identifiers together
  with jurisdiction and relevant dates. Similar names are not evidence.
- Treat draft queues, scratchpads, stale labels, and old schedule rows as leads,
  never as final authority.
- If a final order is absent or unsigned, preserve the hold; do not post a
  dispositional financial consequence merely because a draft exists.
- Never infer a missing identifier, address, contact, officer, or office. Use
  the exact placeholder required by the task materials.
- Use source-effective dates, ISO dates, exact enum values, and cent-precision
  arithmetic. Recompute all subtotals and totals independently.
- Include only fields the task template permits. A plausible extra fact is
  still a contract error.

## Bank integrity

The reusable procedures live in `record-evidence-resolution.md`,
`financial-reconciliation.md`, and `answer-contract-mapping.md`. Keep task
answers, case-specific reasoning, scores, and optimizer history outside the
bank.
