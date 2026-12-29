---
name: trace-service-eligibility-and-outage-gates
description: Check service eligibility, authentication, and active-outage gates before diagnostics and choose the corresponding terminal or waiting status
version: 2026.11.15
---

# Service eligibility and active-outage gates

## Apply when

Use for a service ticket or queue row that asks for resolution status, route, blocker, diagnostic need, escalation owner, or outage wait before troubleshooting begins.

## Prerequisites

Bind the ticket to its account, service area, and service type. If the task supplies account, line, bill, or incident records, also bind the relevant status and reason fields.

## Gate order

Evaluate these gates in order and stop when a gate determines the outcome:

1. **Missing target account.** If the target account cannot be found, classify the ticket as failed/invalid-account, assign no diagnostic or technical team, and leave outage empty. Do not let a ticket with a malformed account consume technical diagnosis.
2. **Authentication failure.** If the account's last login and recovery status both show failure, classify an authentication failure. Use **failed** as the final status when the template's status vocabulary separates failed from escalated, but still route the blocker to the tier-two/authentication team when that team exists. The technical failure is not resolved and transport/bandwidth checks are irrelevant.
3. **Suspension.** Read the suspension reason and the queue context. A suspended account is not normally resolved by troubleshooting. If the task exposes no customer payment readiness and its enums allow a personal-action state, still use **failed** as the final status for an unpaid suspension while routing the billing blocker to accounts payable. Use pending-action only when the task explicitly says the customer has an actionable payment/continuation step. Select the resolution route from the **actual task enum set**: if no billing-recovery route exists, use the ineligible/invalid-account route for a failed suspension rather than the generic escalation route. A separate ineligible route remains reserved for an account that is absent or categorically barred, not merely overdue.
4. **Active matching outage.** Match an active outage by service area and reported service type. An outage wait takes precedence over technical diagnostics: mark the ticket as waiting/pending, carry the outage identifier, use the outage-wait route, assign no technical escalation team, and clear latency/stability/bandwidth flags unless the task explicitly requires outage symptom flags.
5. **Eligible, authenticated, no active matching outage.** Continue to diagnostic symptom and routing analysis.

## Output mapping guidance

Use only the enums present in the current template. Typical distinctions are pending customer wait for an outage, failed for invalid/ineligible or unpaid-suspension records, escalated for unresolved technical faults including authentication, and resolved after successful automatic troubleshooting. Do not equate routing a blocker to a team with escalating the ticket: an outage wait has no route team, while a billing blocker can be routed without changing a failed final status when the task supports that distinction. Summaries count final statuses and route teams independently.

## Verification

Re-read the target account and outage immediately before writing the decision. Check that the outage's active flag is true, its service area matches exactly, and its service types include the ticket's reported type. Verify that the summary counts agree with the decisions.

## Uncertainty

Suspension taxonomies vary by task. When both a billing-recovery route and an ineligible route are available, use the suspension reason, customer intent, and task-specific enums rather than treating all suspensions alike.
