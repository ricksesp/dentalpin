import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { Appointment } from '~/types'
import TodayTimelineStrip from '#module-layers/agenda/frontend/components/home/TodayTimelineStrip.vue'
import UnconfirmedPanel from '#module-layers/agenda/frontend/components/home/UnconfirmedPanel.vue'

const { get, server } = vi.hoisted(() => ({
  get: vi.fn(),
  server: { today: [] as Appointment[], unconfirmed: [] as Appointment[] }
}))

mockNuxtImport('useApi', () => () => ({ get, post: vi.fn(), put: vi.fn(), patch: vi.fn(), del: vi.fn() }))
mockNuxtImport('useClinic', () => () => ({
  currentClinic: ref({ id: 'demo', timezone: 'Europe/Madrid' })
}))
mockNuxtImport('useClinicState', () => () => ({
  currentClinic: ref({ id: 'demo', timezone: 'Europe/Madrid' })
}))
mockNuxtImport('usePermissions', () => () => ({ can: () => false }))
mockNuxtImport('useToast', () => () => ({ add: vi.fn() }))

vi.stubGlobal('useProfessionals', () => ({
  professionals: ref([{ id: 'prof-1', first_name: 'Dra.', last_name: 'Araque' }]),
  fetchProfessionals: vi.fn().mockResolvedValue([]),
  getProfessionalColor: () => '#126d77',
  getProfessionalFullName: () => 'Dra. Araque'
}))
vi.stubGlobal('useScheduleAvailability', () => ({
  fetchOpenRanges: vi.fn().mockResolvedValue([])
}))
vi.stubGlobal('useAppointments', () => ({
  transition: vi.fn().mockResolvedValue(undefined)
}))

function makeAppt(idx: number, hour: number, treatment?: string): Appointment {
  const hh = String(hour).padStart(2, '0')
  const hhEnd = String(hour + 1).padStart(2, '0')
  const day = '2099-05-10'
  return {
    id: `appt-${idx}`,
    clinic_id: 'demo',
    professional_id: 'prof-1',
    cabinet: 'Gabinete 1',
    cabinet_id: null,
    cabinet_assigned_at: null,
    cabinet_assigned_by: null,
    start_time: `${day}T${hh}:00:00`,
    end_time: `${day}T${hhEnd}:00:00`,
    treatment_type: treatment,
    status: 'confirmed',
    current_status_since: `${day}T08:00:00`,
    created_at: `${day}T08:00:00`,
    updated_at: `${day}T08:00:00`,
    patient: {
      id: `pat-${idx}`,
      clinic_id: 'demo',
      first_name: `Paciente${idx}`,
      last_name: 'Ejemplo',
      created_at: `${day}T08:00:00`,
      updated_at: `${day}T08:00:00`
    } as Appointment['patient']
  }
}

beforeEach(() => {
  server.today = []
  server.unconfirmed = []
  useState('agenda.home:today-loaded').value = false
  useState('agenda.home:today').value = []
  useState('agenda.home:next-day-loaded').value = false
  useState('agenda.home:tomorrow-loaded').value = false
  get.mockReset()
  get.mockImplementation((url: string) => {
    if (url.includes('status=scheduled')) {
      return Promise.resolve({ data: server.unconfirmed, total: server.unconfirmed.length })
    }
    return Promise.resolve({ data: server.today, total: server.today.length })
  })
})

it('renders a compact one-line empty state in Today and Unconfirmed without EmptyState', async () => {
  const today = await mountSuspended(TodayTimelineStrip)
  const unconfirmed = await mountSuspended(UnconfirmedPanel)
  await flushPromises()

  expect(today.find('.timeline-full').exists()).toBe(false)
  expect(today.find('.timeline-compact').exists()).toBe(false)
  expect(today.find('.py-12').exists()).toBe(false)
  expect(today.find('.py-3').exists()).toBe(true)

  expect(unconfirmed.find('.py-12').exists()).toBe(false)
  expect(unconfirmed.find('.py-3').exists()).toBe(true)

  today.unmount()
  unconfirmed.unmount()
})

it('renders compact list (max 5 + overflow link) alongside timeline using existing appointments', async () => {
  server.today = [
    makeAppt(1, 9, 'Revisión'),
    makeAppt(2, 10, 'Limpieza'),
    makeAppt(3, 11, 'Empaste'),
    makeAppt(4, 12, 'Endodoncia'),
    makeAppt(5, 16, 'Ortodoncia'),
    makeAppt(6, 17, 'Implante'),
    makeAppt(7, 18, 'Corona')
  ]
  const wrapper = await mountSuspended(TodayTimelineStrip)
  await flushPromises()

  expect(wrapper.find('.today-timeline-card').exists()).toBe(true)
  expect(wrapper.find('.timeline-full').exists()).toBe(true)

  const compact = wrapper.get('.timeline-compact')
  const items = compact.findAll('li')
  expect(items).toHaveLength(5)
  expect(items[0]!.text()).toContain('09:00')
  expect(items[0]!.text()).toContain('Paciente1 Ejemplo')
  expect(items[0]!.text()).toContain('Revisión')
  const link = compact.get('a[href="/appointments"]')
  expect(link.text()).toContain('+2')
  // Uses the single existing fetchToday() appointments request, no extra request for compact mode.
  const apptCalls = get.mock.calls.filter(([url]) => String(url).includes('/appointments'))
  expect(apptCalls).toHaveLength(1)
  wrapper.unmount()
})
