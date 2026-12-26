---
last_verified_commit: 0000000
---

# Clinic Home layout

Home stores one non-secret object per clinic in `clinics.settings.ui.home_layout` (JSONB).
Every member receives it through `GET /api/v1/auth/clinics`. The client patches its
clinic state after a successful write. Other sessions pick it up on their next clinic refresh.

```json
{"version": 1, "order": ["agenda.dashboard.inClinicNow", "agenda.dashboard.todayAppointments"], "hidden": ["agenda.dashboard.todayAppointments"]}
```

| Permission | Endpoint | Result |
| --- | --- | --- |
| `admin.clinic.write` | `PUT /api/v1/clinic/ui-layout/home` with `order` and `hidden` | Returns the versioned layout in `data`. |
| `admin.clinic.write` | `DELETE /api/v1/clinic/ui-layout/home` | Removes the preference and any now-empty `ui` object. Returns `data: null`. |

Writes lock and refresh the selected clinic row and copy both settings dictionaries.
Each list accepts up to 60 distinct, case-sensitive ids matching `^[a-zA-Z0-9_.-]{1,100}$`.
The server does not need the frontend registry. An id may occur in both lists.

Home first resolves each [slot](creating-modules.md#canonical-slots-v1) with its permissions
and conditions. Within that block, listed cards follow the saved order and unlisted
cards follow in registry order. Hidden cards are removed. A missing or malformed
layout leaves the original entries intact. The editor keeps unknown and inaccessible
ids when saving. The greeting and search stay outside the registry. The fixed
`host.dashboard.onboarding` card keeps its existing visibility rules and first position.

To remove the preference for one clinic, restore the original layout in Home or
use DELETE in that clinic. Removing the feature requires reverting the code and
rebuilding frontend and backend. Older versions ignore the key. No migration is needed.
