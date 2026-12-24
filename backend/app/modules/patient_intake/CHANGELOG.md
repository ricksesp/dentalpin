# Patient intake changelog

## Unreleased

- Add the in-clinic tablet flow: staff request a 30-minute link/QR
  (`POST /intakes/request`), the patient fills personal data and a health
  questionnaire (public page `/p/intake`, token in the URL fragment, hash stored,
  migration `pint_0003`), staging is reviewed by reception (contact) and the
  dentist (health). Communication choices are not collected in this flow.
- Add the tablet page (`/p/intake`), the request button and pending card on the patient summary, the review modal and the `patient-intake` pending page, with Spanish and English strings.
- Preserve notification preferences until signed communication choices are applied at administrative review.

- Add immutable form versions, staging, scoped staff review and selective
  updates to patient and clinical records.
- Append verified consent changes with provenance and cancel affected pending
  messages transactionally.
- Configure retention and clean up unsigned and discarded staging records.
