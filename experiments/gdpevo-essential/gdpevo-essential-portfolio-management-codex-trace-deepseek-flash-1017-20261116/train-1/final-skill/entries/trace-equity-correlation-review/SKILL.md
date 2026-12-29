---
name: trace-equity-correlation-review
description: Use when a task requires Pearson correlations from monthly index levels, concentration or diversification pairs, correlation thresholds, sleeve actions, or a compact correlation memo.
version: 2026.11.15
---

# Equity correlation review

## Applicability
Use when a task names an equity index universe and a level window and asks for extrema, concentration, diversification, or related sleeve decisions.

## Procedure
1. Retrieve metadata for every requested index and select the levels whose dates lie inside the stated start/end window. Order levels chronologically.
2. Convert consecutive levels to simple returns: current level divided by prior level, minus one. A window with N levels yields N-1 return observations shared across the aligned indices.
3. Compute Pearson correlation directly from the aligned return vectors using the population covariance denominator. Keep full precision until final rounding.
4. Compute the entire pairwise matrix. Sort each pair's identifiers according to the contract before writing it.
5. Separately identify literal extrema: maximum positive correlation and minimum correlation. If the task also asks for a concern-specific concentration pair, select that pair from the policy and memo context; do not overwrite a contract field labeled "highest positive" with a concern-specific pair.
6. Compare the concentration pair to the policy's high threshold and set the breach flag from the unrounded value.
7. Identify diversification candidates from the allowed universe using the policy's low threshold and the concentration pair or relevant portfolio exposure. Rank them by the requested role, not by unrelated trailing performance.
8. Map actions: trim or reduce the concentrated sleeve; add the best supported diversifier; monitor or hold when evidence is not decisive. Keep rows in the required order.
9. Recompute the displayed correlations from source levels and verify three-decimal rounding.

## Checks
- Return count is one less than aligned level count.
- No level-date mismatch or future level is included.
- Pair identifiers are alphabetically sorted.
- Threshold flags use unrounded values.
- Correlation fields and concern fields are internally consistent but not conflated.

## Failure avoidance
Do not infer correlations from index names or prior knowledge. Do not use returns spanning different date windows. Do not let a future reference row enter a historical window.
