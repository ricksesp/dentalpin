---
module: reports
screen: production_by_professional
route: /reports/payments/production-by-professional
related_endpoints:
  - GET /api/v1/reports/payments/production-by-professional
  - GET /api/v1/reports/payments/production-by-professional/rates
  - POST /api/v1/reports/payments/production-by-professional/rates
  - PATCH /api/v1/reports/payments/production-by-professional/rates/{rate_id}
  - GET /api/v1/reports/payments/production-by-professional/works/{work_id}/lab
  - POST /api/v1/reports/payments/production-by-professional/works/{work_id}/lab
  - PATCH /api/v1/reports/payments/production-by-professional/works/{work_id}/lab/{entry_id}
  - DELETE /api/v1/reports/payments/production-by-professional/works/{work_id}/lab/{entry_id}
related_permissions:
  - reports.production.read
  - reports.production.manage
related_paths:
  - backend/app/modules/reports/frontend/pages/reports/payments/production-by-professional.vue
  - backend/app/modules/reports/frontend/components/settings/ProfessionalRatesSettingsPage.vue
  - backend/app/modules/reports/frontend/plugins/settings.client.ts
last_verified_commit: 0000000
---

# Production by professional

Open **Reports → Payments → Production by professional**. The report is
available to users with the production read permission, granted to administrators by default.

![Production report with synthetic data](../../../../screenshots/reports/production-by-professional-en.png)

1. Pick **From** and **To**, then select **Run report**. Both dates are
   included in the clinic's time zone.
2. Select a professional, **All professionals**, or **Unassigned**.
3. Use **Sort by** to choose Date, Patient, or Amount, and the arrow to change
   the direction. Select **Run report** to apply and save the choice in the URL.
   CSV and print follow this order within each professional. The printout also
   shows the sort field and direction.
4. Review the entries, the subtotal for each professional, the treatment
   subtotals and the displayed period total. Each row represents a performed
   treatment or a completed session. Negative amounts are shown and included
   in the total.
5. Select **Export CSV** to download the filtered entries with the internal
   chart reference. The screen and print view display patient names.
   **Print** opens the browser dialog, which also lets you save a PDF.

Production uses the
amount booked for the work, including any discounts already applied. Refunds
and credit notes leave the production total unchanged.


## Calculate the payable amount

1. Open **Settings → People → Professional percentages** (`/settings/people/professional-rates`), or select the **Manage percentages** link from the report. Review the table of all professionals (current percentage or **Not set**, effective date, and change count) and each professional's history. Select **New percentage** with an **Effective date** for a rate change. Use **Correct** only for typos: correcting a saved date changes work from that date until the next rate starts.
2. Select the amount in **Laboratory** to open the entries for that work.
   Select **+** to add an entry directly. You can edit or delete entries and
   review their total in the dialog. Enter credits as negative amounts and
   keep patient information out of the note.
3. Review **Laboratory half** and **Payable**. The report applies the
   percentage to the work amount and deducts half of the lab cost. The amount
   rounds to cents for each row. Negative amounts appear in red. Rows without
   an applicable percentage show a warning and are excluded from payable
   subtotals.
4. Save the **CSV** when you pay. A later change may affect the live report.
   Professional subtotals and the period total follow the detail in the CSV.
   **Print** includes the settlement columns.

Adding or correcting rates and managing laboratory entries requires the production management permission.

Select **Include patient name in the CSV** when you need it for settlement.
This starts unchecked and your choice stays in the browser tab session for your
user and clinic.
