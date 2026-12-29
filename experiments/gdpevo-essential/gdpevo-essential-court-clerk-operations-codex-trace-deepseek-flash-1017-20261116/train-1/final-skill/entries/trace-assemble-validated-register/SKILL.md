---
name: trace-assemble-validated-register
description: Use when assembling or checking a structured disposition, docket, register, batch-total, or financial-packet answer against exact schema keys, enums, ordering, dates, and arithmetic.
version: 2026-11-15
---

# Assemble a validated register answer

## When to use
Use after the factual reconciliation, posting gate, fee audit, schedule, and form decisions are complete, or whenever a task requests a structured disposition/register packet.

## Procedure
1. Treat `answer_template.json` as the contract. Reproduce required top-level keys and nested keys, use only listed enum strings, preserve required ordering, and return JSON only. Do not substitute explanatory prose for enum values.
2. Build rows from decisions already supported by evidence. For each matter, keep the same case/citation/petition identity and status across audit, disposition, fee, docket, form, and exclusion sections.
3. Post financial amounts only for matters that pass the disposition gate. Held, pending, or excluded matters contribute zero financial posting and the task's exclusion status. Build docket entries from the same gate decision rather than from a draft worksheet.
4. Compute all totals from the final rows: included item sum, case total, docket financial total, disposed/excluded counts, category subtotals, and grand/batch total. Keep currency as JSON numbers rounded to cents and use exact ISO dates or permitted nulls.
5. Validate mechanically before finishing: parse the JSON; compare keys with the template; check enum membership, sort order, unique identifiers, date/time formats, null usage, and arithmetic closure. For paired attempts or multiple matters, run the same validator on each.

## Verification
No total may double-count an excluded matter or omit a posted item. No draft or unsupported value may leak into a final array. Confirm the answer is internally consistent from individual line through register total; fix the source decision rather than masking a mismatch in a total.
