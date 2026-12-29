---
name: erp-finance-close-control
description: Use current ERP finance API evidence to reconcile reimbursement claims through AP bills and payments, validate prepaid straight-line close schedules against GL balances, perform vendor/compliance release control, and emit exact task-specific JSON.
---

# ERP Finance Close Control

Use this Skill for finance-close and release-control questions backed by claims, AP bills, payments, prepaid invoices, GL balances, close logs, vendors, and compliance objects. Read the live API; local payloads are scope or historical context unless the task explicitly makes one authoritative.

## 1. Parse Before Computing

Record from the task text and template:

- reviewed IDs, candidate set, entity, period, as-of/review date, and account scope;
- per-item thresholds, reporting threshold, default terms, and tolerance/rounding rules;
- required top-level keys, required nested keys, allowed enums, item types, and whether extra keys are forbidden;
- list ordering (scope order or sorted), object key set, date format, and monetary precision;
- definitions of totals, signed variances, flags, and status precedence.

Do not add narrative, fields, or IDs outside the template. Preserve required top-level order when the contract specifies it. Use the task's date literally; do not substitute today's date.

## 2. Query Current Evidence

Use `GET /endpoints` to confirm capabilities, then filtered collection reads such as:

```text
/api/claims?claim_id=...
/api/ap/bills?claim_id=...
/api/ap/payments?bill_id=...
/api/close/logs?area=...&related_account=...
/api/prepaids/invoices?prepaid_invoice_id=...
/api/prepaids/gl-balances?period=...&account=...&entity=...
/api/vendors?vendor_id=...
/api/compliance/objects?business_id=...
/api/compliance/ownership/{business_id}
/api/compliance/registry/{business_id}
/api/compliance/screening/{business_id}
/api/compliance/bank/{business_id}
```

Collection responses are normally `{count,data,total,limit,offset,...}`. Follow pagination when `total` exceeds the returned count. Exact-match filters and non-default limits are supported; use URL encoding for spaces.

Evidence precedence:

1. Current live API component records are authoritative.
2. Cross-link by explicit IDs: claim -> bill -> payment; business -> vendor/compliance -> component endpoints.
3. Local exports, screenshots, notes, and `review_status` are context. Reconcile them to current records; never copy a review summary into a decision when component evidence says otherwise.
4. If records conflict, prefer the record and component endpoint that directly owns the fact, exclude invalid rows from totals, and preserve the conflict as an exception/review condition.
5. Apply the stated as-of date to expiry, linkage, and current-status tests.

## 3. Reimbursement / AP Matching

For each requested claim, build the complete claim -> linked bills -> linked payments graph. Apply these tests independently:

- Bill linkage: the bill's `claim_id` equals the claim ID, currency agrees, and the bill is not `void` or a draft/non-releasable record.
- Ownership: where both sides carry an owner/vendor, values agree; a missing claim vendor is not proof that an unrelated bill owner is valid.
- Amount: use exact Decimal/cent comparison of claim, bill, and payment amounts. Exclude mismatches from open-balance and paid totals.
- Claim readiness: normally require an approved/current claim and complete support. Rejected, submitted, needs-receipt, or materially partial support is not payable unless the task explicitly defines another rule.
- Settlement: classify a claim as paid only when a valid matching bill is paid and a matching payment is `cleared`; amount, bill, vendor, and currency must agree.
- Pending money: `processing` or `scheduled` payments are not cleared. Keep the valid bill's unpaid amount open until a cleared payment settles it.
- Invalid rows: ignore void bills and void/mismatched payments for totals; do not silently repair their links.

Then assign each scoped claim to exactly the role named by the template:

- paid/settled: matching paid bill plus cleared payment for the claim amount;
- payable/eligible/open: approved, supported, and backed by a valid releasable open bill;
- blocked/not-ready: claim support, ownership, amount, link, bill status, or payment state prevents release.

`ap_open_balance_total` normally sums valid open bills for payable claims only: valid bill amount less cleared/matched payments, floored at zero. Do not include invalid, void, mismatched, paid, or out-of-scope rows. Round only at the presentation step.

For close logs, match logs to the relevant account(s), task period/area, and unresolved statuses supported by the task. Treat `closed` as cleared context; `open`, `ready_for_review`, or `blocked` may require review. Report only log IDs that are evidenced as required, sorted as requested.

Batch status precedence, unless the template states otherwise:

1. `blocked` when any in-scope claim is blocked/not ready for a claim, support, identity, or unresolved close-log reason;
2. `needs_ap_refresh` when stale/mismatched AP or payment records must be refreshed but no claim-level blocker exists;
3. `ready_to_close` / `ready_to_send` only when every remaining item is valid and no required review remains.

For stale-export outputs, make the correction specific: current snapshot unchanged, mark in-flight payment, replace with the matched paid bill, exclude amount/vendor mismatch, ignore a void bill, or block an unapproved claim. Never treat the stale value as current.

## 4. Prepaid Straight-Line Close

Restrict records to the exact invoice IDs/accounts/entity/period in scope, preserving scope order where required. Read the current invoice record and the exact-period, exact-entity, exact-account GL row.

For each invoice:

1. Use `monthly_amortization` from the source record as the exact monthly expense when present. Do not replace it with a binary-float average; if it is absent, derive only from source `original_amount` and an explicitly supported term.
2. Count service months from `service_start` through the close month inclusive, bounded by `service_end`; a month containing service consumes a full monthly amount unless the task explicitly requires day proration. Future starts consume zero.
3. `current-period amortization` is the monthly amount when the close month intersects the service term and is otherwise zero.
4. `cumulative amortization through period` is monthly amount times service months through the close period, capped at `original_amount`; never create a negative prepaid.
5. `ending balance = original_amount - cumulative amortization`. Do not force rounding residuals to zero.
6. Aggregate by account from the selected invoice rows. `selected_invoice_count` counts selected rows, not every account row.
7. Read `gl_ending_balance` from the exact match. `variance_amount = schedule_ending_balance - gl_ending_balance`; preserve its sign.
8. Set `variance_flag` using the task's absolute threshold and comparator. In the absence of a stated inclusive rule, flag `abs(variance) > threshold`.
9. Set default/missing-term flags from explicit source flags, absent service dates/terms, or use of a task-provided default term. Keep the invoice ID in `default_missing_term_invoice_ids` when that condition applies.
10. Set an invoice exception for nonempty source data-quality flags (rounded amount, missing contract dates/terms, manual override, duplicate invoice, etc.) or another task-defined exception. Sort exception IDs independently of scope order.

Account status precedence:

1. `requires_reconciliation` when the absolute variance exceeds the threshold or the schedule cannot be computed from current evidence;
2. `variance_review` when variance is nonzero within tolerance, or an invoice/default/missing-term exception remains;
3. `reconciled` only when variance and exceptions are clear.

Set account-level default/missing-term flag if any selected invoice on that account has it. Use exact Decimal arithmetic and two-decimal presentation.

## 5. Vendor And Compliance Release Control

Resolve the business -> vendor and business -> compliance object, then independently verify vendor master plus ownership, registry, screening, bank, tax, license, document, and risk evidence. Do not derive release from `review_status` alone.

### Hard-stop enum mapping

Use the template's exact spelling and map evidence as follows:

- `bank_closed`: current bank-account status is `closed`.
- `bank_name_mismatch`: current bank-account status is `name_mismatch`.
- `confirmed_pep`: current PEP status is `confirmed_pep`.
- `expired_license`: license expiry is before the review/as-of date; a license expiring on the as-of date is not yet expired unless the task says otherwise.
- `missing_required_documents`: current missing-fields list is nonempty (emit once, not once per missing field).
- `sanctions_confirmed`: sanctions status is a confirmed match/adverse result, not merely possible or clear.
- `screening_not_run`: sanctions or PEP screening is `not_run`/otherwise not executed.
- `shell_company_suspected`: ownership evidence marks shell-company suspicion true.
- `vendor_on_hold`: current vendor master status is `on_hold`.

Sort each hard-stop list alphabetically by enum value. Deduplicate. Do not add a flag that lacks matching evidence. `bank_account_status=not_verified`, possible PEP/sanctions matches, inactive vendor status, tax discrepancies, and risk thresholds are review/decision inputs even when no hard-stop enum exists.

### Tax, license, UBO, and risk

- Validate tax identifiers using the public task's format. Compare current vendor tax ID with registry/compliance tax ID; a disagreement or malformed/placeholder ID is a release exception.
- Compare ISO dates, not timestamps. Apply the exact as-of date.
- Group UBO rows by normalized unique owner name, accumulate that owner's ownership percentage, then count names at or above the reporting threshold. Do not double-count duplicate rows or duplicate names. Use the threshold explicitly supplied; if the contract omits it, use the boundary evidenced by the source data (commonly 25%) and record the assumption.
- A risk score at or above the task threshold is an override/review flag; keep it distinct from the score itself.

### Decision precedence

Use a conservative, evidence-based default when the task does not provide a fuller policy:

1. `escalate` for confirmed sanctions/adverse screening, confirmed PEP, suspected shell company, or another explicit fraud/integrity red flag.
2. `awaiting_information` / `hold` for fixable or unresolved blockers: missing documents, expired or unverifiable license, tax mismatch/invalid tax, bank name mismatch/closed/not verified, screening not run, possible match/PEP, inactive or on-hold vendor, risk override, or conflicting records.
3. `approve` / `release` only when the vendor is current and active, bank, tax, and license checks pass, required documents are present, sanctions/PEP are clear, no shell suspicion exists, and no task threshold is breached.

For onboarding, use `awaiting_information` where the task requires it; for payment release, use `hold`. Put every non-approve/non-release business in the follow-up/review queue. `overall_release_ready` is true only if every scoped business is approved/released. `review_queue_ids` and `follow_up_business_ids` must agree with decisions and be sorted as required.

## 6. Final Validation

Before writing JSON:

- parse the template and build the object from its exact schema; no extra keys unless allowed;
- verify enums literally and date formats exactly;
- verify every scoped ID occurs once where required and nowhere out of scope;
- verify list order (ascending IDs, scope order, or alphabetical enums as specified);
- verify object key sets, not just values;
- recompute every monetary total from components with Decimal; confirm two-decimal presentation and signed variance;
- verify totals equal their component sums, open/paid/blocked roles are mutually consistent, per-item flags feed the summary lists, and each overall/status field follows its stated precedence;
- verify decision flags agree with summary queues and batch/release status.
