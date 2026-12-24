---
module: patient_intake
screen: pending
route: /patient-intake
related_endpoints:
  - GET /api/v1/patient_intake/pending/admin
  - GET /api/v1/patient_intake/pending/clinical
  - POST /api/v1/patient_intake/intakes/request
related_permissions:
  - patient_intake.issue
  - patient_intake.review_admin
  - patient_intake.review_clinical
related_paths:
  - backend/app/modules/patient_intake/router.py
  - backend/app/modules/patient_intake/frontend/pages/patient-intake/index.vue
last_verified_commit: 0011d7ef
screenshots:
  - patient_intake/staff-pending.png
  - patient_intake/staff-review.png
---

# Patient details to review

Reception (contact details) and the dentist (health answers) see here what
patients entered on the tablet. The same card appears on the patient's summary,
next to the "Ask the patient for their details" quick action.

- **Review** opens the comparison between what is in the record and what the
  patient wrote. Pick what to accept; blank answers never erase data and
  unchanged values are not touched.
- **Mark as reviewed** closes a review with nothing to apply; **Discard** drops it.
- Health answers have their own review permission (the dentist's).

![Pending card](../../../screenshots/patient_intake/staff-pending.png)
![Review](../../../screenshots/patient_intake/staff-review.png)
