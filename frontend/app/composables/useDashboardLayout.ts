import type { ApiResponse, Clinic } from '~/types'

interface Preferences {
  order: string[]
  hidden: string[]
}

interface Layout extends Preferences {
  version: 1
}

const endpoint = '/api/v1/clinic/ui-layout/home'
const fixed = 'host.dashboard.onboarding'

function validIds(value: unknown): value is string[] {
  return Array.isArray(value) && value.length <= 60
    && value.every(id => typeof id === 'string' && /^[a-zA-Z0-9_.-]{1,100}$/.test(id))
    && new Set(value).size === value.length
}

export function useDashboardLayout() {
  const { currentClinic, patchSettings } = useClinic()
  const api = useApi()
  const ui = computed(() => {
    const settings = currentClinic.value?.settings as { ui?: Record<string, unknown> } | undefined
    const value = settings?.ui
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  })
  const layout = computed(() => {
    const value = ui.value.home_layout as Partial<Layout> | undefined
    return value?.version === 1 && validIds(value.order) && validIds(value.hidden)
      ? { order: value.order, hidden: value.hidden }
      : undefined
  })

  // Only process a single block already filtered by the slot registry.
  function editable<T extends { id: string }>(entries: T[]) {
    const order = layout.value?.order ?? []
    const rank = (id: string) => order.includes(id) ? order.indexOf(id) : order.length
    return entries.filter(e => e.id !== fixed).sort((a, b) => rank(a.id) - rank(b.id))
  }

  function apply<T extends { id: string }>(entries: T[]) {
    if (!layout.value) return entries
    const { hidden } = layout.value
    return [
      ...entries.filter(e => e.id === fixed),
      ...editable(entries).filter(e => !hidden.includes(e.id))
    ]
  }

  async function write(preferences?: Preferences) {
    const clinicId = currentClinic.value?.id
    if (!clinicId) return
    const options = { query: { clinic_id: clinicId } }
    const { data } = preferences
      ? await api.put<ApiResponse<Layout>>(endpoint, preferences, options)
      : await api.del<ApiResponse<null>>(endpoint, options)
    if (currentClinic.value?.id !== clinicId) return
    const next = { ...ui.value }
    if (data) next.home_layout = data
    else delete next.home_layout
    patchSettings({ ui: Object.keys(next).length ? next : undefined } as Partial<Clinic['settings']>)
  }

  function save({ order, hidden }: Preferences) {
    // Replace editable positions in place, keeping absent cards at their previous ranks.
    const known = new Set(order)
    let index = 0
    const merged = (layout.value?.order ?? []).map(id => known.has(id) ? order[index++]! : id)
    return write({
      order: [...merged, ...order.slice(index)],
      hidden: [...(layout.value?.hidden ?? []).filter(id => !known.has(id)), ...hidden]
    })
  }

  return { apply, editable, layout, save, reset: () => write() }
}
