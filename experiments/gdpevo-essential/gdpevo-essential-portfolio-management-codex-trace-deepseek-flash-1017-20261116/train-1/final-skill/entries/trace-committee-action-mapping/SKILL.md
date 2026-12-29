---
name: trace-committee-action-mapping
description: Use when a committee or investment memo asks for sleeve actions, rebalance triggers, concentration flags, or a final approval step that must reconcile holdings, correlations, and active views.
version: 2026.11.15.1
---

# Committee decision mapping

## Applicability
Use after correlation and allocation views exist when the task asks for a compact committee decision with target sleeve actions, trigger, risk flag, or next step.

## Procedure
1. Start from live sleeve weights, requested concentration findings, and computed allocation views.
2. Map an equity sleeve to `trim` when it is the concentrated or crowded leg of a breached pair and its active view is UW or deteriorating.
3. Map a positive, high-conviction OW sleeve to `add` when the committee asks for target actions and the live sleeve is not already established at or above its policy target. An UNCHANGED view change, by itself, is not a reason to choose `hold`: the action must reflect the current allocation and risk contribution, not merely the prior comparison.
4. Use `hold` only when the live position already realizes the intended overweight, the task states that no reallocation is permitted, or a binding constraint makes additional exposure impossible. Record that reason when available.
5. For a low-correlation diversifier with an OW or improving view, choose `add`; for a positive but unchanged diversifier already at target, `hold` is supported.
6. For a currency sleeve, distinguish direct exposure reduction from risk reduction. If the active view moves from OW to N because defensive carry has faded, prefer `hedge` when the committee still needs the exposure; reserve `trim` for an outright negative view or an explicit allocation reduction instruction.
7. Set the concentration flag from the policy's high-correlation breach and portfolio exposure. Set the rebalance trigger to the most material breached constraint, prioritizing a correlation cap breach when one is established.
8. Choose the next step from decision readiness: approve a supported rotation when actions reconcile with views and constraints; approve with monitoring when residual risk is bounded; defer or reject only for unresolved or binding issues.
9. Keep target-sleeve rows and allocation-view rows in the template's required order.

## Checks
- Every target-sleeve action has an observable basis in holdings, correlation, or view.
- A positive high-conviction equity view is not mechanically converted to hold merely because its view change is UNCHANGED.
- A hedge is not used as a synonym for a sale; a hold is not used as a synonym for an add.
- The trigger identifies the actual binding issue.
- The final next step is consistent with the flags and proposed actions.

## Failure avoidance
Do not copy the view's change direction into the action mechanically. Do not recommend hold without evidence that the live sleeve already realizes the intended exposure.
