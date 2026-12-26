import type { ApiResponse, Clinic } from '~/types'

import type { DashboardLayout } from '~/utils/dashboardLayout'
import { readDashboardLayout } from '~/utils/dashboardLayout'

const endpoint = '/api/v1/clinic/ui-layout/home'

export function useDashboardLayout() {
  const { currentClinic, patchSettings } = useClinic()
  const api = useApi()
  const ui = computed(() => {
    const settings = currentClinic.value?.settings as { ui?: Record<string, unknown> } | undefined
    const value = settings?.ui
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  })
  const layout = computed(() => readDashboardLayout(ui.value.home_layout))

  async function write(preferences?: DashboardLayout) {
    const clinicId = currentClinic.value?.id
    if (!clinicId) return
    const options = { query: { clinic_id: clinicId } }
    const { data } = preferences
      ? await api.put<ApiResponse<DashboardLayout>>(endpoint, preferences, options)
      : await api.del<ApiResponse<null>>(endpoint, options)
    if (currentClinic.value?.id !== clinicId) return
    const next = { ...ui.value }
    if (data) next.home_layout = data
    else delete next.home_layout
    patchSettings({ ui: Object.keys(next).length ? next : undefined } as Partial<Clinic['settings']>)
  }

  return { layout, save: (data: DashboardLayout) => write(data), reset: () => write() }
}
