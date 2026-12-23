---
module: payments
last_verified_commit: 0000000
---

# Production settlement storage

Revision `pay_0006` follows `pay_0005` on the payments branch. The
application writes settlement inputs through the payments service and
[reports exposes the permission-gated API](../reports/production-by-professional.md#settlement-inputs).

| Table | Data and indexes |
| --- | --- |
| `professional_payout_rates` | Clinic, professional user FK, percent as `numeric(5,2)` with range check 0–100, and effective date. Unique on clinic, professional and date. Indexed by clinic. Creation and correction track user and time. |
| `production_lab_entries` | Clinic, treatment ID, nullable source session ID, signed `numeric(12,2)` amount, optional 160-character note, and user/time for create, update and soft delete. Indexed by clinic and by clinic, treatment and session. The work key can repeat. |
| `production_payout_history` | Clinic, target type and ID, action, actor, timestamp, and JSON states before and after the change. Indexed by clinic and by clinic, target ID and timestamp. |

The lab key uses the earned ledger's treatment and source session. A null
session matches only a null session. Mutations check the work exists in the
clinic and lock the ledger row to serialize writes with changes to that work.
The key is independent of the professional assigned to the ledger row. Each
successful change appends its audit record in the same transaction. The
history follows the pattern of `payment_history`, which is tied by FK to an
actual patient payment. The new history stores no patient or treatment details.
Keep the optional accounting note free of patient or clinical data.

Production reports read rate and lab inputs in the same statement as the
ledger row. Rate selection uses the clinic-local date of performance and the
ledger's current professional. Rate correction locks the existing row and
retains its effective date. A new rate creates a separate row.

To inspect the branch, use `alembic heads --verbose` and `alembic current`.
A downgrade from `pay_0006` to `pay_0005` drops all three new tables,
including their contents. Back them up before running the downgrade if
settlement records have been entered.
