---
module: patient_intake
screen: tablet
route: /p/intake
related_endpoints:
  - GET /api/v1/patient_intake/public/intakes/current
  - POST /api/v1/patient_intake/public/intakes/current/submit
related_permissions: []
related_paths:
  - backend/app/modules/patient_intake/tablet.py
  - backend/app/modules/patient_intake/frontend/pages/p/intake/index.vue
last_verified_commit: 0011d7ef
screenshots:
  - patient_intake/tablet-welcome.png
  - patient_intake/tablet-personal.png
  - patient_intake/tablet-sign.png
---

# Patient tablet (first visit)

The page the patient sees after reception generates the link or QR from the
patient's record ("Ask the patient for their details"). The link works once and
expires after 30 minutes; if it does not open, ask reception for a new one.

1. Welcome and privacy notice, with a tick to confirm it has been read.
2. Personal details (prefilled from the record) and a health questionnaire in
   several short steps. Anything left blank stays unanswered.
3. Review and sign with the finger, then "Send to reception".

Under 18, reception first confirms the representative who fills it in. Nothing
reaches the record until reception and the dentist review the answers.
Communication choices are not collected on this screen yet.

![Welcome](../../../screenshots/patient_intake/tablet-welcome.png)
![Personal details](../../../screenshots/patient_intake/tablet-personal.png)
![Sign](../../../screenshots/patient_intake/tablet-sign.png)
