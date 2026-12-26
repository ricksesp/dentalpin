---
last_verified_commit: 0000000
---

# Clinic Home layout

Home stores one non-secret object per clinic in `clinics.settings.ui.home_layout` (JSONB).
Every member receives it through `GET /api/v1/auth/clinics`. The client patches its
clinic state after a successful write. Other sessions pick it up on their next clinic refresh.

```json
{"version": 2, "items": [{"id": "agenda.dashboard.inClinicNow", "w": 4}, {"id": "agenda.dashboard.todayTimeline", "w": 8}], "hidden": ["agenda.dashboard.inClinicNow"]}
```

| Permission | Endpoint | Result |
| --- | --- | --- |
| `admin.clinic.write` | `PUT /api/v1/clinic/ui-layout/home` | Returns the versioned layout in `data`. |
| `admin.clinic.write` | `DELETE /api/v1/clinic/ui-layout/home` | Removes the preference and any now-empty `ui` object. Returns `data: null`. |

Writes pass `clinic_id`, lock and refresh that clinic row and copy both settings dictionaries.
Each list accepts up to 60 distinct, case-sensitive ids matching `^[a-zA-Z0-9_.-]{1,100}$`.
The server does not need the frontend registry. Hidden cards keep their position and width in `items`.
Legacy PUT bodies with `order` and `hidden` are stored as version 1. Home reads their ranks
within each original block, assigns default widths and saves version 2 on the next edit.

Home resolves each [slot](creating-modules.md#canonical-slots-v1) with its permissions
and conditions before applying the layout. The greeting and search stay fixed. The
`host.dashboard.onboarding` card keeps its existing visibility rules and first position.
A missing or invalid preference leaves the original five blocks intact. Editing or a valid
preference activates a single grid. The editor retains unknown and inaccessible ids without
rendering them. New cards follow the saved items in registry order.

| Block | Default width | Minimum |
| --- | ---: | ---: |
| hero | 4 | 4 |
| timeline | 12 | 8 |
| attention, activity, widgets | 6 | 4 |

Optional `defaultWidth` and `minWidth` override these values. Widths are 4, 6, 8 or 12
columns out of 12. Clamp to the card minimum before adapting to available content width.
Below 680 px all cards fill one row. From 680 to 1079 px widths up to 6 occupy half a row
and larger widths fill it. At 1080 px and above the grid uses the actual width. Keyboard
controls change order, width and visibility. Until Save, edits stay in a local draft.

To remove the preference for one clinic, restore the original layout in Home or
use DELETE in that clinic. Removing the feature requires reverting the code and
rebuilding frontend and backend. Older versions ignore the key. No migration is needed.
