import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { PERMISSIONS } from '~/config/permissions'
import { useDashboardLayout } from '~/composables/useDashboardLayout'
import { clearSlots, registerSlot } from '~/composables/useModuleSlots'
import Home from '~/pages/index.vue'

const { put, del, can, patchSettings } = vi.hoisted(() => ({
  put: vi.fn(), del: vi.fn(), can: vi.fn(), patchSettings: vi.fn()
}))
const currentClinic = ref({ id: 'demo', settings: { ui: { other: true, home_layout: null as unknown } } })
mockNuxtImport('useApi', () => () => ({ put, del }))
mockNuxtImport('usePermissions', () => () => ({ can }))
mockNuxtImport('useClinic', () => () => ({ currentClinic, patchSettings }))
mockNuxtImport('useClinicState', () => () => ({ currentClinic }))

const fixed = 'host.dashboard.onboarding'
const entries = [fixed, 'a', 'B', 'new', 'last'].map(id => ({ id }))
const layout = (order: string[], hidden: string[] = []) => ({ version: 1, order, hidden })

beforeEach(() => {
  vi.clearAllMocks()
  clearSlots()
  currentClinic.value.settings.ui.home_layout = null
  can.mockImplementation((p: string) => p === PERMISSIONS.admin.clinicWrite)
  put.mockImplementation(async (_, body) => ({ data: { version: 1, ...body } }))
  del.mockResolvedValue({ data: null })
})

it.each([null, 'bad', 1, {}, { version: 1, order: {}, hidden: [] },
  { version: 1, order: [], hidden: 'a' }, { ...layout(['B']), version: 2 },
  layout(['B', 'B']), layout(['B'], ['bad id'])
])('keeps the original array without a valid layout (%j)', (value) => {
  currentClinic.value.settings.ui.home_layout = value
  expect(useDashboardLayout().apply(entries)).toBe(entries)
})

it('pins onboarding, matches case, ignores unknown ids and appends new cards in slot order', () => {
  currentClinic.value.settings.ui.home_layout = layout(['missing', 'B', fixed, 'a'], ['b', fixed])
  const { apply, editable } = useDashboardLayout()
  expect(apply(entries).map(e => e.id)).toEqual([fixed, 'B', 'a', 'new', 'last'])
  expect(editable(entries).map(e => e.id)).toEqual(['B', 'a', 'new', 'last'])
  expect(apply([{ id: 'a' }])).toEqual([{ id: 'a' }])
  currentClinic.value.settings.ui.home_layout = layout(['B'], ['B'])
  expect(apply(entries).map(e => e.id)).toEqual([fixed, 'a', 'new', 'last'])
})

it('patches just ui on reset and preserves its other keys', async () => {
  currentClinic.value.settings.ui.home_layout = layout(['a'])
  await useDashboardLayout().reset()
  expect(del).toHaveBeenCalledWith('/api/v1/clinic/ui-layout/home', { query: { clinic_id: 'demo' } })
  expect(patchSettings).toHaveBeenCalledWith({ ui: { other: true } })
})

function card(block: string, id: string, permission?: typeof PERMISSIONS.reports.billingRead) {
  registerSlot('dashboard.' + block, {
    id, permission, component: defineComponent({ render: () => h('b', id) })
  })
}

async function home() {
  card('hero', 'a')
  card('hero', 'B')
  card('hero', 'billing', PERMISSIONS.reports.billingRead)
  card('timeline', 'today')
  card('attention', 'pending')
  card('activity', 'recent')
  card('widgets', 'other')
  return mountSuspended(Home, { global: { stubs: {
    ClientOnly: { template: '<div><slot /></div>' },
    UModal: { props: ['open'], template: '<div v-if="open"><slot name="body" /><slot name="footer" /></div>' },
    UButton: { template: '<button><slot /></button>' },
    USwitch: { props: ['label'], template: '<span>{{ label }}</span>' },
    GlobalSearchBox: true
  } } })
}

it('renders the original four sections with both columns and filters unauthorized cards', async () => {
  const page = await home()
  expect(page.findAll('section').map(section => section.text())).toEqual(['aB', 'today', 'pendingrecent', 'other'])
  expect(page.findAll('section')[2]!.findAll('div')).toHaveLength(2)
  expect(page.find('button').exists()).toBe(true)
  page.unmount()
})

it('hides empty sections and the editor, and cannot restore forbidden cards by id', async () => {
  can.mockReturnValue(false)
  currentClinic.value.settings.ui.home_layout = layout(['billing', 'B', 'a'], ['today', 'pending', 'recent'])
  const page = await home()
  expect(page.findAll('section').map(section => section.text())).toEqual(['Ba', 'other'])
  expect(page.find('button').exists()).toBe(false)
  page.unmount()
})

it('the modal omits onboarding, includes hidden cards and preserves unseen ids and their ranks', async () => {
  card('hero', fixed)
  currentClinic.value.settings.ui.home_layout = layout(['a', 'billing', 'B'], ['a', 'missing'])
  const page = await home()
  await page.get('button').trigger('click')
  expect(page.findAll('li').map(row => row.text())).toEqual(['a', 'B', 'today', 'pending', 'recent', 'other'])
  await page.get('li').findAll('button')[1]!.trigger('click')
  await page.findAll('button').at(-1)!.trigger('click')
  await flushPromises()
  const order = ['B', 'billing', 'a', 'today', 'pending', 'recent', 'other']
  const hidden = ['missing', 'a']
  expect(put).toHaveBeenCalledWith('/api/v1/clinic/ui-layout/home', { order, hidden }, { query: { clinic_id: 'demo' } })
  expect(patchSettings).toHaveBeenCalledWith({ ui: { other: true, home_layout: layout(order, hidden) } })
  page.unmount()
})
