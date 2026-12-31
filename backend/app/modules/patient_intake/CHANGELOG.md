# Patient intake changelog

## Unreleased

- Require explicit confirmation for conflicting signed intake review fields: when the record was modified after signing, `POST .../admin` and `.../clinical` answer 409 with the list of conflicting fields and write nothing until they are listed in `overwrite`, together with the `seen_updated_at` the reviewer saw (409 `record_changed_again` if the record moved since). An empty selection still marks the review as done.

- Add the in-clinic tablet flow: staff request a 30-minute link/QR
  (`POST /intakes/request`), the patient fills personal data and a health
  questionnaire (public page `/p/intake`, token in the URL fragment, hash stored,
  migration `pint_0003`), staging is reviewed by reception (contact) and the
  dentist (health). Communication choices are not collected in this flow.
- Preserve notification preferences until signed communication choices are applied at administrative review.

- Add immutable form versions, staging, scoped staff review and selective
  updates to patient and clinical records.
- Append verified consent changes with provenance and cancel affected pending
  messages transactionally.
- Configure retention and clean up unsigned and discarded staging records.
