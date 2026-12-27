---
last_verified_commit: 0000000
---

# Clinic Home layout

Home stores one non-secret object per clinic in `clinics.settings.ui.home_layout` (JSONB).
Every member receives it through `GET /api/v1/auth/clinics`. The client patches its
clinic state after a successful write. Other sessions pick it up on their next clinic refresh.

```json
{"version": 2, "items": [{"id": "agenda.dashboard.inClinicNow", "w": 3}, {"id": "agenda.dashboard.todayTimeline", "w": 8, "h": 1}], "hidden": ["agenda.dashboard.inClinicNow"]}
```

| Permission | Endpoint | Result |
| --- | --- | --- |
| `admin.clinic.write` | `PUT /api/v1/clinic/ui-layout/home` | Returns the versioned layout in `data` (omitting `h` when automatic). |
| `admin.clinic.write` | `DELETE /api/v1/clinic/ui-layout/home` | Removes the preference and any now-empty `ui` object. Returns `data: null`. |

Writes pass `clinic_id`, lock and refresh that clinic row and copy both settings dictionaries.
Each list accepts up to 60 distinct, case-sensitive ids matching `^[a-zA-Z0-9_.-]{1,100}$`.
The server does not need the frontend registry. Hidden cards keep their position, width and
optional height in `items`. Legacy PUT bodies with `order` and `hidden` are stored as version 1.
Home reads their ranks within each original block, assigns default widths and saves version 2 on
the next edit.

## Widths, heights and gapless rows

Each item stores `w` in twelfths (`3`, `4`, `6`, `8`, `9` or `12`) and an optional height step
`h` (`1` = `min-height: 16rem`, `2` = `min-height: 24rem`; omitted = automatic height). Cards
never use a fixed height and always grow if their content requires more space.

Home resolves each [slot](creating-modules.md#canonical-slots-v1) with its permissions
and conditions before applying the layout. The greeting and search stay fixed. The
`host.dashboard.onboarding` card keeps its existing visibility rules and first position.
A missing or invalid preference leaves the original five blocks intact. Editing or a valid
preference activates a single `flex-wrap` container (`gap: 1rem`, `align-items: stretch`) where
each card uses `flex: <w> 1 calc(<w>/12*100% - 1rem*(12 - <w>)/12)`. Incomplete rows stretch
proportionally to fill the full width with no trailing gaps, including when a role has fewer
visible cards due to permissions. The editor retains unknown and inaccessible ids without
rendering them. New cards follow the saved items in registry order.

| Block | Default width | Minimum |
| --- | ---: | ---: |
| hero | 4 | 3 |
| timeline | 12 | 4 |
| attention, activity, widgets | 6 | 4 |

Optional `defaultWidth` and `minWidth` override these values (`3`, `4`, `6`, `8`, `9` or `12`).
Saved widths are clamped to the card minimum before adapting to available container width
(`@container` query on the Home content container):

| Container width | Applied widths | Editor handles |
| --- | --- | --- |
| `< 680 px` (mobile) | Single column (`100%`); saved `w` preserved | Grip (drag), bottom edge (height), hide `×` |
| `680 – 1079 px` (tablet) | Half (`w <= 6`) or full (`w > 6`) | Grip, right edge (`½`/`full`), bottom edge, corner, hide `×` |
| `>= 1080 px` (desktop) | All six fractions (`¼`, `⅓`, `½`, `⅔`, `¾`, `full`) | Grip, right edge, bottom edge, corner, hide `×` |

The Today timeline card (`TodayTimelineStrip`) also uses a container query (`<= 520 px`) to switch
from the horizontal hour timeline to a compact list of up to 5 upcoming appointments plus a link
to the agenda.

All editing actions work with mouse, touch and keyboard: focus the grip (`←`/`↑`/`→`/`↓` to move,
`Delete`/`Backspace` to hide), the right edge slider (`←`/`→` for width), the bottom edge slider
(`↑`/`↓` for height) and hidden tray chips (`Enter`/`Space` or drag back to Home). Until Save,
edits stay in a local draft and only non-automatic `h` values are written.

## Removal and rollback

To remove the preference for one clinic, restore the original layout in Home or
use `DELETE /api/v1/clinic/ui-layout/home` in that clinic. Note that an older server without
extended widths (`3`/`9`) or `h` would reject those fields if re-saved; restoring the original
layout before reverting avoids any stale values. Removing the feature requires reverting the
code and rebuilding frontend and backend. Older versions ignore the key. No migration is needed.
