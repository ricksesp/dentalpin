---
module: reports
last_verified_commit: 0000000
---

# Production by professional API

`GET /api/v1/reports/payments/production-by-professional` requires
`reports.production.read`, granted to administrators by default. The
route uses the clinic from the authenticated session.

| Query parameter | Default | Meaning |
| --- | --- | --- |
| `date_from`, `date_to` | Required | Inclusive ISO dates in the clinic's time zone. Invalid or reversed ranges return 422. |
| `professional_id` | All | A professional UUID, or `unassigned` for ledger entries with a null professional. |
| `sort` | `date` | Sort entries within each professional by `date`, `patient` or `amount`. |
| `order` | `asc` for date and patient, `desc` for amount | Direction of the selected sort. Allowed values are `asc` and `desc`. |
| `format` | `json` | Use `csv` for a detail export. |
| `include_patient_name` | `false` | Opt-in export setting. Appends a spreadsheet-safe `patient_name` column to CSV. |
| `separator` | `,` | Use `;` to delimit CSV fields with semicolons. |
| `decimal_separator` | `.` | Use `,` for decimal commas. |
| `locale` | Catalog fallback order | Preferred catalog label locale. Session descriptions retain their original text. |

The JSON envelope contains `date_from`, `date_to`, `total` and
`professionals`. Each group has a professional ID and name, a total,
`treatments` with subtotals per catalog item, and `entries` in the requested order. Sessions with a catalog item contribute to its treatment subtotal.
Amounts are serialized as decimal strings. The unassigned group has a
null professional ID. A former professional with no current clinic membership
keeps their own group, with no display name.

Sorting runs in PostgreSQL for JSON and CSV. Dates use the full performance
timestamp. Patients use surname and given name, ignoring case and decomposed
accent marks. Entries without a same-clinic patient sort last in both
directions of patient sorting. Amounts retain their sign. Ties use performance
timestamp where applicable and then entry ID, both ascending. Treatment
subtotals retain their order by first chronological occurrence.

Every entry comes from `PatientEarnedEntry`, with the time and clinic filter
used by `GET /api/v1/payments/reports/by-professional`. The amount includes
any discount already booked in the ledger. Negative entries contribute their
signed amount. Refunds and credit notes have no effect on the production totals.

Teeth come from the linked odontogram treatment in the same clinic and chart.

The CSV starts with one row per entry, with professional identification, clinic date,
patient chart reference, treatment, session, teeth and amount.
The chart reference is the internal patient UUID, the identifier available
on both supported schemas. It is empty if the chart cannot be resolved
within the clinic. Patient names are omitted by default. When explicitly
requested, the optional column contains the name of the same-clinic patient
on detail rows and stays blank on totals. National IDs and contact details
are excluded.
The filename is `production-by-professional-<date_from>_<date_to>.csv`.
Text cells use `csv_row`, while signed amount cells remain numeric.

`reports` declares the already transitively required `odontogram` module
directly to read the treatment's tooth numbers.


## Settlement fields

Each JSON entry and CSV detail row contains `percent`, `lab_cost`,
`lab_share_borne`, `payable` and `has_rate`. The current ledger professional's
latest rate on or before the clinic-local work date applies. A missing rate
leaves `percent` and `payable` null in JSON and blank in CSV. A rate of 0% is
valid. The laboratory cost sums active signed entries on the work key. The
half share retains a third decimal when the amount includes a half-cent.

Payments computes `amount × percent ÷ 100 − lab_cost ÷ 2` and rounds the result
to cents once per work row with `ROUND_HALF_UP`. Signed amounts carry into
the professional and period totals. Both totals add the rounded payable
values and expose `missing_rate_count`. The CSV labels rows with `row_type`.
Its ordered `entry` rows come first, followed by `professional_total` in
report order and a final `period_total`. Filter on `entry` when summing detail
to avoid counting the same amounts again. The CSV and JSON are live reads.

## Settlement inputs

The following routes extend `/api/v1/reports/payments/production-by-professional`.
Reads require `reports.production.read`. Writes require `reports.production.manage`. Both permissions are granted to administrators by default. Successful
responses use `Cache-Control: no-store`.

| Method and suffix | Behavior |
| --- | --- |
| `GET /rates` | List clinic professionals and their rates, newest effective date first. Existing histories remain visible if their professional leaves the clinic. |
| `POST /rates` | Set a percentage with `professional_id`, `effective_from` and `percent`. Requires a professional membership. Duplicate date returns 409. |
| `PATCH /rates/{rate_id}` | Correct `percent` for the stored effective date. Work from that date up to the next effective date can change. |
| `GET /works/{work_id}/lab` | List active entries and their signed total. The work ID is an earned ledger row ID. |
| `POST /works/{work_id}/lab` | Add an entry with signed `amount` and optional `note` up to 160 characters. |
| `PATCH /works/{work_id}/lab/{entry_id}` | Replace `amount` and `note` on an active entry belonging to that work. |
| `DELETE /works/{work_id}/lab/{entry_id}` | Mark the entry deleted and return 204. |

Amounts and percentages accept up to two decimals. Out-of-clinic, missing
or deleted resources return 404. See [production settlement storage](../payments/production-payout.md)
for the key, branch revision and audit records.

## Settings screen

The `reports` Nuxt layer registers a settings page at
`/settings/people/professional-rates` via `registerSettingsPage` in
`backend/app/modules/reports/frontend/plugins/settings.client.ts` (category
`people`, path `professional-rates`), without modifying host core code.

- Viewing the screen and the **Manage percentages** link in the production
  report requires `reports.production.read`.
- Creating a new effective-dated percentage or correcting a typo requires
  `reports.production.manage`.
- The screen displays a summary table of all professionals (current percentage
  or **Not set**, effective date, and number of changes), a per-professional
  history panel, and an explicit notice that **Correct** is only for typos.
