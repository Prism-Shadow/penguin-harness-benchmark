---
name: trace-operational-date-and-route
description: Use when a payer deliverable requires an authorization period, appeal deadline, adverse-determination deadline, reporting period, urgency route, or next operational action derived from source dates and statuses.
version: 2026-11-15
---

# Derive dates and operational routing

## Procedure

1. Read source dates from the controlling business row. Keep received date, denial date, final adverse determination date, service date, request start/end, and reporting date distinct.
2. Use an explicit stored deadline when the controlling row supplies one, such as `appeals.appeal_deadline`. Do not recalculate it unless the task directs a rule.
3. For a completed peer-to-peer that upholds an intended adverse decision, treat the completed P2P event as the final adverse determination event. If the task specifies a 180-day internal appeal window from that date, add 180 calendar days to the event's calendar date (`p2p_events.scheduled_at`). Do not start from the case due date, notice-print date, or current reporting date.
4. Use the authorization approval start/end exactly as approved for an approval; use the requested dates only when policy and evidence support the full request.
5. Determine urgency from the requesting record and any explicit attestation. Do not call an appeal expedited merely because it concerns a serious condition; require the stated attestation or urgency field.
6. Route from the final business status: approval to issuance, pended information to a request, unresolved MD/peer-to-peer criteria to the medical route, adverse final status to denial/letter handling, and queue-only monitoring to payer service action.
7. Compute period boundaries and current-as-of dates exactly as stated. Use ISO calendar dates in output and do not normalize a day earlier or later.

## Verification

- State the anchor date used for each derived deadline.
- Recompute additions with calendar arithmetic and check month/year rollover.
- Confirm an adverse-only deadline is null for approvals.
- Confirm the next action and letter type agree with the final status and route.
