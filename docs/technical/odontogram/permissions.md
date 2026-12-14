---
module: odontogram
last_verified_commit: f8f53890
---

# Odontogram — permissions

Returned by `OdontogramModule.get_permissions()`
(relative names; the registry namespaces them as `odontogram.<name>`).

| Permission | Allows | Required by |
|------------|--------|-------------|
| `odontogram.read` | Read tooth records, odontogram state, history, and timeline. | `GET /patients/{patient_id}/odontogram`, `GET /patients/{patient_id}/teeth/{tooth_number}`, `GET /patients/{patient_id}/teeth/{tooth_number}/full`, `GET /patients/{patient_id}/teeth/{tooth_number}/history`, `GET /patients/{patient_id}/history`, `GET /patients/{patient_id}/odontogram/timeline`, `GET /patients/{patient_id}/odontogram/at` |
| `odontogram.write` | Create or update tooth conditions, surfaces, and positional markers. | `PUT /patients/{patient_id}/teeth/{tooth_number}`, `PATCH /patients/{patient_id}/teeth/{tooth_number}`, `PATCH /patients/{patient_id}/teeth/bulk` |
| `odontogram.treatments.read` | List and view clinical treatments on a patient's odontogram. | `GET /patients/{patient_id}/treatments`, `GET /treatments/{treatment_id}` |
| `odontogram.treatments.write` | Create, edit, delete, and mark clinical treatments as performed. | `POST /patients/{patient_id}/treatments`, `PUT /treatments/{treatment_id}`, `DELETE /treatments/{treatment_id}`, `PATCH /treatments/{treatment_id}/perform` |
| `odontogram.treatments.price_override` | Override the catalog price snapshot when marking a treatment as performed (sending `price` on `PATCH …/perform`). Returns `403` when `price` is sent without this permission. | `PATCH /treatments/{treatment_id}/perform` (when request body includes `price`) |

## Role assignment

Default grants are declared in `OdontogramModule.manifest["role_permissions"]` (`backend/app/modules/odontogram/__init__.py`):

- `admin`, `dentist`: `["*"]` (all odontogram permissions, including `odontogram.treatments.price_override`).
- `hygienist`: `["read", "write"]`.
- `assistant`: `["read"]`.
- `receptionist`: `[]`.

Clinics can grant `odontogram.treatments.price_override` (and other module permissions) to additional roles from **Settings → Roles** without code changes.

## Adding a new permission

1. Add the relative name to `get_permissions()` in
   `backend/app/modules/odontogram/__init__.py`.
2. Update `manifest["role_permissions"]` in the same file if default role grants change.
3. Add a row to the table above.
4. Annotate the endpoint(s) with `Depends(require_permission(...))` or check `has_permission_for(...)` for conditional fields.
5. Update `frontend/app/config/permissions.ts` if it gates UI.
