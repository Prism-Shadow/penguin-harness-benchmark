---
name: trace-contract-first-json
description: Use when a task requires a JSON decision file, especially when a template, enums, sort rules, or numeric precisions must be followed exactly.
version: 2026.11.15
---

# Contract-first JSON delivery

## Applicability
Use before any retrieval or analysis when the task names a JSON answer template, allowed enum values, ordering rules, required fields, or rounding precision.

## Procedure
1. Read the task statement, request payload, and answer template separately. Extract required keys, required subkeys, list lengths, allowed values, item order, tie-break rules, and precision.
2. Treat request prose as context and the template as the binding output contract. If they conflict on shape, follow the template and use request fields only through the template.
3. Resolve every requested row in the stated order. Sort identifiers only where the contract says to sort them.
4. Keep full precision during calculation. Round once, at serialization, with decimal half-up behavior unless the contract specifies otherwise.
5. Emit only the required JSON object to the assigned answer path. Do not wrap it in prose or markdown.
6. Parse the written file again and verify keys, types, enum membership, list lengths, ordering, and displayed precision.

## Checks
- Every required top-level and nested key is present, and no accidental extra keys are added.
- Numeric strings are not used where numbers are required.
- Booleans are true/false, not labels.
- Dates are ISO calendar dates and use the current business record where requested.
- Validation uses Python's standard library when optional shell utilities such as `jq` are unavailable.

## Failure avoidance
Do not let a successful calculation compensate for a malformed answer. Do not place calculations, checks, or narrative outside the JSON unless the template explicitly requests them.
