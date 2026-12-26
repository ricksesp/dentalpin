import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { PERMISSIONS } from '~/config/permissions'
import { useDashboardLayout } from '~/composables/useDashboardLayout'
import { clearSlots, registerSlot } from '~/composables/useModuleSlots'
import { buildDashboardLayout, dashboardCards, nearestWidth, readDashboardLayout, widthSteps } from '~/utils/dashboardLayout'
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
const sample = dashboardCards({
  hero: [fixed, 'a', 'B'].map(id => ({ id, component: {} })),
  timeline: [{ id: 'today', component: {} }],
  activity: [{ id: 'new', component: {} }, { id: 'custom', component: {}, minWidth: 8, defaultWidth: 4 }]
})
const layout = (order: string[], hidden: string[] = []) => ({ version: 1, order, hidden })

beforeEach(() => {
  vi.clearAllMocks()
  clearSlots()
  currentClinic.value.settings.ui.home_layout = null
  can.mockImplementation((p: string) => p === PERMISSIONS.admin.clinicWrite)
  put.mockImplementation(async (_, body) => ({ data: body }))
  del.mockResolvedValue({ data: null })
})

it.each([null, 'bad', 1, {}, { version: 1, order: {}, hidden: [] },
  { version: 1, order: [], hidden: 'a' }, { ...layout(['B']), version: 2 },
  layout(['B', 'B']), layout(['B'], ['bad id']), { version: 3, items: [], hidden: [] },
  ...[[null], [{ id: 'a', w: 0 }], [{ id: '?', w: 4 }], [{ id: 'a', w: 4 }, { id: 'a', w: 6 }],
    Array.from({ length: 61 }, (_, i) => ({ id: String(i), w: 4 }))
  ].map(items => ({ version: 2, items, hidden: [] }))
])('rejects the entire corrupt preference (%j)', (value) => {
  expect(readDashboardLayout(value)).toBeUndefined()
})

it('upgrades v1 with block order, case-sensitive ids and default widths', () => {
  const saved = readDashboardLayout(layout(['today', 'B', 'a', 'missing'], ['b', fixed]))
  expect(buildDashboardLayout(sample, saved)).toEqual({
    version: 2, hidden: ['b'],
    items: [{ id: 'B', w: 4 }, { id: 'a', w: 4 }, { id: 'today', w: 12 },
      { id: 'new', w: 6 }, { id: 'custom', w: 8 }, { id: 'missing', w: 6 }]
  })
})

it('clamps a narrow timeline, excludes onboarding and appends new cards', () => {
  const saved = readDashboardLayout({ version: 2, items: [{ id: 'today', w: 4 }, { id: fixed, w: 4 }], hidden: [fixed] })
  expect(buildDashboardLayout(sample, saved).items).toEqual([
    { id: 'today', w: 8 }, { id: 'a', w: 4 }, { id: 'B', w: 4 },
    { id: 'new', w: 6 }, { id: 'custom', w: 8 }
  ])
})

it('snaps to allowed widths for the actual container', () => {
  expect(widthSteps(1152, 4)).toEqual([4, 6, 8, 12])
  expect(widthSteps(1152, 8)).toEqual([8, 12])
  expect(widthSteps(736, 4)).toEqual([6, 12])
  expect(widthSteps(736, 8)).toEqual([12])
  expect(nearestWidth(widthSteps(736, 4), 8)).toBe(6)
  expect(nearestWidth(widthSteps(1152, 8), 3)).toBe(8)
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
    VueDraggable: { template: '<div><slot /></div>' },
    GlobalSearchBox: true
  } } })
}

it('renders the original four sections with both columns and filters unauthorized cards', async () => {
  const page = await home()
  expect(page.findAll('section').map(section => section.text())).toEqual(['aB', 'today', 'pendingrecent', 'other'])
  expect(page.findAll('section')[2]!.element.children).toHaveLength(2)
  expect(page.find('button').exists()).toBe(true)
  page.unmount()
})

it('renders original sections on invalid v2, including both middle columns', async () => {
  currentClinic.value.settings.ui.home_layout = { version: 2, items: [{ id: 'B', w: 3 }], hidden: ['today'] }
  const page = await home()
  expect(page.findAll('section').map(section => section.text())).toEqual(['aB', 'today', 'pendingrecent', 'other'])
  expect(page.find('[data-home-card]').exists()).toBe(false)
  page.unmount()
})

it('never renders unavailable cards or controls and orders across blocks', async () => {
  can.mockReturnValue(false)
  currentClinic.value.settings.ui.home_layout = {
    version: 2, hidden: ['a'], items: ['billing', 'missing', 'recent', 'B'].map(id => ({ id, w: 4 }))
  }
  const page = await home()
  expect(page.findAll('[data-home-card]').map(el => el.text())).toEqual(['recent', 'B', 'today', 'pending', 'other'])
  expect(page.find('button').exists()).toBe(false)
  page.unmount()
})

it('saves one v2 request with unseen widths and hidden ids after keyboard moves and resizing', async () => {
  card('hero', fixed)
  const saved = {
    version: 2, items: [{ id: 'a', w: 4 }, { id: 'billing', w: 8 }, { id: 'today', w: 12 }],
    hidden: ['billing', 'missing', fixed]
  }
  currentClinic.value.settings.ui.home_layout = saved
  const page = await home()
  await page.get('button').trigger('click')
  expect(page.findAll('.home-tools')).toHaveLength(6)
  expect(page.find('[data-home-card="host.dashboard.onboarding"]').exists()).toBe(false)
  expect(page.get('.home-content').attributes()).toHaveProperty('inert')
  const controls = page.get('[data-home-card="a"]').findAll('button')
  await controls[1]!.trigger('click')
  await controls[3]!.trigger('click')
  await controls[4]!.trigger('click')
  expect(page.findAll('[data-home-card]').map(el => el.attributes('data-home-card'))).not.toContain('a')
  await page.get('.fixed button').trigger('click')
  await flushPromises()
  const items = [{ id: 'today', w: 12 }, { id: 'billing', w: 8 }, { id: 'a', w: 6 },
    { id: 'B', w: 4 }, { id: 'pending', w: 6 }, { id: 'recent', w: 6 }, { id: 'other', w: 6 }]
  const body = { version: 2, items, hidden: ['billing', 'missing', 'a'] }
  expect(put).toHaveBeenCalledTimes(1)
  expect(put).toHaveBeenCalledWith('/api/v1/clinic/ui-layout/home', body, { query: { clinic_id: 'demo' } })
  expect(patchSettings).toHaveBeenCalledWith({ ui: { other: true, home_layout: body } })
  expect(saved.items[0]!.w).toBe(4)
  page.unmount()
})

it('discards the draft and restores the default only after confirmation', async () => {
  const page = await home()
  await page.get('button').trigger('click')
  await page.get('.home-tools').findAll('button')[4]!.trigger('click')
  await page.findAll('.fixed button')[1]!.trigger('click')
  expect(page.findAll('section')[0]!.text()).toBe('aB')
  expect(put).not.toHaveBeenCalled()
  await page.get('button').trigger('click')
  await page.findAll('.fixed button')[2]!.trigger('click')
  expect(del).not.toHaveBeenCalled()
  await page.findAll('button').at(-1)!.trigger('click')
  await flushPromises()
  expect(del).toHaveBeenCalledTimes(1)
  expect(page.find('.home-tools').exists()).toBe(false)
  page.unmount()
})
