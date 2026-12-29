---
name: trace-api-evidence-contract
description: Establish the task's scope, current source-of-record data, exact joins, decimal arithmetic and output-contract validation before producing any finance-control artifact.
version: 2026-11-15-b1
---

# API evidence and contract

Use when a task supplies a JSON API, a scoped entity list, and an answer template.

## Establish scope

0. Read `catalog.yaml` and choose the ordered applicable skill IDs **before** the first substantive API query or decision. Append that decision to `trace-selections.jsonl`, and keep the required machine-readable selected-skills file synchronized with the current selection instead of leaving an earlier exploratory empty list.
1. Read the statement, local payloads and template before querying. Extract the exact entity IDs, as-of date or accounting period, allowed accounts, thresholds, units, required keys, enums, list ordering and any instruction to ignore a stale source.
2. Query `GET /endpoints` when available, then use the documented collection endpoints. Prefer exact-match filters for the scoped identifiers. If a filter is unsupported or empty, paginate the collection with `limit` and `offset` and filter locally; do not infer absence from the first page.
3. Treat the API as the current system of record unless the task explicitly names another source. A local CSV or ticket summary is context, not authority, when current records are required.

## Preserve evidence

- Keep IDs as strings. Preserve `null`, `0`, empty string and absent-key distinctions.
- Record the endpoint, query and observed status or control value that supports each conclusion. Do not use source-system `review_status` as a substitute for the task's derived decision.
- Join on stable IDs first. When a linked join is absent, test exact amount plus vendor and other discriminating fields; reject plausible but non-exact links. Never combine one claim with a bill belonging only to another claim.
- Duplicate rows may be valid historical versions. Resolve them by current status and exact linkage, not by arbitrary first/last position.

## Calculate and verify

1. Use decimal arithmetic in currency, round only at the contract boundary (normally two decimal places), and state the sign convention. Sum only records admitted by the current task's rule.
2. Deduplicate ID lists, sort them as requested, preserve required scope order where a different order is stated, and include every required key exactly once.
3. Validate enums, booleans, numeric precision, ID membership, cross-field totals and the overall-status rule against independent recomputation.
4. Re-read the written JSON after validation. Do not finish until server-derived values and template-derived transformations are distinguishable in the working notes.
5. Reconcile source precedence explicitly: refresh current API evidence before applying a stale-export or stale-status skill, and never let an exploratory empty selection remain as the final machine-readable selection when applicable skills were subsequently used.
