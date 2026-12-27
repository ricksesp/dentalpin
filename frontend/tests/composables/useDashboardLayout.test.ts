import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { PERMISSIONS } from '~/config/permissions'
import { useDashboardLayout } from '~/composables/useDashboardLayout'
import { clearSlots, registerSlot } from '~/composables/useModuleSlots'
import {
  buildDashboardLayout,
  dashboardCards,
  effectiveWidth,
  heightFromDrag,
  nearestWidth,
  readDashboardLayout,
  serializeDashboardLayout,
  widthFromDrag,
  widthSteps
} from '~/utils/dashboardLayout'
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

let observedWidth = 1152
const originalResizeObserver = globalThis.ResizeObserver

class MockResizeObserver {
  private cb: ResizeObserverCallback
  constructor(cb: ResizeObserverCallback) {
    this.cb = cb
  }

  observe(target: Element) {
    this.cb([{ contentRect: { width: observedWidth } as DOMRectReadOnly, target } as ResizeObserverEntry], this)
  }

  unobserve() {}
  disconnect() {}
}

beforeEach(() => {
  vi.clearAllMocks()
  clearSlots()
  observedWidth = 1152
  globalThis.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver
  currentClinic.value.settings.ui.home_layout = null
  can.mockImplementation((p: string) => p === PERMISSIONS.admin.clinicWrite)
  put.mockImplementation(async (_, body) => ({ data: body }))
  del.mockResolvedValue({ data: null })
})

afterEach(() => {
  globalThis.ResizeObserver = originalResizeObserver
})

it.each([null, 'bad', 1, {}, { version: 1, order: {}, hidden: [] },
  { version: 1, order: [], hidden: 'a' }, { ...layout(['B']), version: 2 },
  layout(['B', 'B']), layout(['B'], ['bad id']), { version: 3, items: [], hidden: [] },
  ...[
    [null],
    [{ id: 'a', w: 0 }],
    [{ id: 'a', w: 5 }],
    [{ id: 'a', w: 10 }],
    [{ id: 'a', w: 4, h: 0 }],
    [{ id: 'a', w: 4, h: 3 }],
    [{ id: 'a', w: 4, h: null }],
    [{ id: 'a', w: 4, h: '1' }],
    [{ id: '?', w: 4 }],
    [{ id: 'a', w: 4 }, { id: 'a', w: 6 }],
    Array.from({ length: 61 }, (_, i) => ({ id: String(i), w: 4 }))
  ].map(items => ({ version: 2, items, hidden: [] }))
])('rejects the entire corrupt preference (%j)', (value) => {
  expect(readDashboardLayout(value)).toBeUndefined()
})

it('reads v1, legacy EW2 v2 and new EP v2 with widths 3/9 and heights 1/2', () => {
  expect(readDashboardLayout(layout(['a', 'B'], ['a']))?.version).toBe(1)
  expect(readDashboardLayout({ version: 2, items: [{ id: 'a', w: 4 }, { id: 'today', w: 8 }], hidden: [] })?.version).toBe(2)
  const ep = { version: 2 as const, items: [{ id: 'a', w: 3 as const }, { id: 'today', w: 9 as const, h: 2 as const }], hidden: [] }
  expect(readDashboardLayout(ep)).toEqual(ep)
})

it('upgrades v1 with block order, case-sensitive ids and default widths', () => {
  const saved = readDashboardLayout(layout(['today', 'B', 'a', 'missing'], ['b', fixed]))
  expect(buildDashboardLayout(sample, saved)).toEqual({
    version: 2, hidden: ['b'],
    items: [{ id: 'B', w: 4 }, { id: 'a', w: 4 }, { id: 'today', w: 12 },
      { id: 'new', w: 6 }, { id: 'custom', w: 8 }, { id: 'missing', w: 6 }]
  })
})

it('applies block minimums (hero 3, timeline 4, others 4), clamps, excludes onboarding and appends new cards', () => {
  expect(sample.find(c => c.id === 'a')?.minWidth).toBe(3)
  expect(sample.find(c => c.id === 'today')?.minWidth).toBe(4)
  expect(sample.find(c => c.id === 'new')?.minWidth).toBe(4)
  const saved = readDashboardLayout({
    version: 2,
    items: [
      { id: 'today', w: 3, h: 1 },
      { id: 'custom', w: 6, h: 2 },
      { id: fixed, w: 4 }
    ],
    hidden: [fixed]
  })
  expect(buildDashboardLayout(sample, saved).items).toEqual([
    { id: 'today', w: 4, h: 1 },
    { id: 'custom', w: 8, h: 2 },
    { id: 'a', w: 4 },
    { id: 'B', w: 4 },
    { id: 'new', w: 6 }
  ])
})

it('snaps widths from raw drag values on desktop and tablet', () => {
  expect(widthSteps(1152, 3)).toEqual([3, 4, 6, 8, 9, 12])
  expect(widthSteps(1152, 4)).toEqual([4, 6, 8, 9, 12])
  expect(widthSteps(736, 3)).toEqual([6, 12])
  expect(widthSteps(736, 8)).toEqual([12])
  expect(effectiveWidth(366, 4)).toBe(12)
  expect(effectiveWidth(736, 3)).toBe(6)
  expect(effectiveWidth(736, 8)).toBe(12)
  expect(effectiveWidth(1152, 9)).toBe(9)

  const desktopSteps = widthSteps(1152, 3)
  expect(nearestWidth(desktopSteps, 2.1)).toBe(3)
  expect(nearestWidth(desktopSteps, 3.6)).toBe(4)
  expect(nearestWidth(desktopSteps, 5.5)).toBe(6)
  expect(nearestWidth(desktopSteps, 7.6)).toBe(8)
  expect(nearestWidth(desktopSteps, 9.4)).toBe(9)
  expect(nearestWidth(desktopSteps, 11.2)).toBe(12)

  // Drag from actual rendered width (e.g. stretched 1152px card shrunk left)
  expect(widthFromDrag(1152, -576, 1152, desktopSteps).w).toBe(6)
  expect(widthFromDrag(384, -300, 1152, widthSteps(1152, 4))).toMatchObject({ w: 4, minimum: true })
  expect(widthFromDrag(368, 250, 736, widthSteps(736, 4)).w).toBe(12)
})

it('computes height step from vertical drag dy', () => {
  expect(heightFromDrag(0, 0)).toBe(0)
  expect(heightFromDrag(0, 39)).toBe(0)
  expect(heightFromDrag(0, 41)).toBe(1)
  expect(heightFromDrag(0, 120)).toBe(2)
  expect(heightFromDrag(0, 400)).toBe(2)
  expect(heightFromDrag(2, -80)).toBe(1)
  expect(heightFromDrag(1, -200)).toBe(0)
})

it('serializes h only when non-automatic', () => {
  expect(serializeDashboardLayout({
    version: 2,
    items: [
      { id: 'a', w: 3 },
      { id: 'b', w: 6, h: undefined },
      { id: 'c', w: 8, h: 1 },
      { id: 'd', w: 12, h: 2 }
    ],
    hidden: []
  })).toEqual({
    version: 2,
    items: [
      { id: 'a', w: 3 },
      { id: 'b', w: 6 },
      { id: 'c', w: 8, h: 1 },
      { id: 'd', w: 12, h: 2 }
    ],
    hidden: []
  })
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
    VueDraggable: { template: '<div class="home-grid"><slot /></div>' },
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
  currentClinic.value.settings.ui.home_layout = { version: 2, items: [{ id: 'B', w: 5 }], hidden: ['today'] }
  const page = await home()
  expect(page.findAll('section').map(section => section.text())).toEqual(['aB', 'today', 'pendingrecent', 'other'])
  expect(page.find('[data-home-card]').exists()).toBe(false)
  page.unmount()
})

it('never renders unavailable cards or customize button and orders across blocks', async () => {
  can.mockReturnValue(false)
  currentClinic.value.settings.ui.home_layout = {
    version: 2, hidden: ['a'], items: ['billing', 'missing', 'recent', 'B'].map(id => ({ id, w: 4 }))
  }
  const page = await home()
  expect(page.findAll('[data-home-card]').map(el => el.text())).toEqual(['recent', 'B', 'today', 'pending', 'other'])
  expect(page.find('button').exists()).toBe(false)
  page.unmount()
})

it('supports full keyboard editing (grip, width slider, height slider, tray) and saves one v2 request', async () => {
  card('hero', fixed)
  const saved = {
    version: 2,
    items: [
      { id: 'a', w: 4 },
      { id: 'billing', w: 9, h: 2 },
      { id: 'today', w: 12 }
    ],
    hidden: ['billing', 'missing', fixed]
  }
  currentClinic.value.settings.ui.home_layout = saved
  const page = await home()
  await page.get('button').trigger('click')
  expect(page.findAll('.home-edit-bar')).toHaveLength(6)
  expect(page.find('[data-home-card="host.dashboard.onboarding"]').exists()).toBe(false)
  expect(page.get('.home-content').attributes()).toHaveProperty('inert')

  // Move 'a' after 'today' via grip ArrowRight
  const gripA = () => page.get('[data-home-card="a"] .home-grip')
  await gripA().trigger('keydown', { key: 'ArrowRight' })
  expect(page.findAll('[data-home-card]').map(el => el.attributes('data-home-card')).slice(0, 2)).toEqual(['today', 'a'])
  expect(page.get('[aria-live="polite"]').text()).toContain('a')

  // Resize 'a' wider via right edge ArrowRight (4 -> 6)
  await page.get('[data-home-card="a"] .home-edge-r').trigger('keydown', { key: 'ArrowRight' })
  expect(page.get('[data-home-card="a"]').attributes('data-w')).toBe('6')
  expect(page.get('[aria-live="polite"]').text()).toContain('a')

  // Resize 'a' taller via bottom edge ArrowDown (0 -> 1)
  await page.get('[data-home-card="a"] .home-edge-b').trigger('keydown', { key: 'ArrowDown' })
  expect(page.get('[data-home-card="a"]').attributes('data-h')).toBe('1')

  // Hide 'B' via grip Delete and verify it lands in tray
  await page.get('[data-home-card="B"] .home-grip').trigger('keydown', { key: 'Delete' })
  expect(page.findAll('[data-home-card]').map(el => el.attributes('data-home-card'))).not.toContain('B')
  expect(page.find('[data-tray-card="B"]').exists()).toBe(true)

  // Restore 'B' from tray by clicking chip, then hide 'a' via grip Backspace
  await page.get('[data-tray-card="B"]').trigger('click')
  expect(page.find('[data-home-card="B"]').exists()).toBe(true)
  await gripA().trigger('keydown', { key: 'Backspace' })
  expect(page.find('[data-tray-card="a"]').exists()).toBe(true)

  // Save: single PUT request, preserves billing (with w:9, h:2) and missing, omits h when automatic
  await page.get('.fixed button').trigger('click')
  await flushPromises()

  const items = [
    { id: 'today', w: 12 },
    { id: 'billing', w: 9, h: 2 },
    { id: 'a', w: 6, h: 1 },
    { id: 'B', w: 4 },
    { id: 'pending', w: 6 },
    { id: 'recent', w: 6 },
    { id: 'other', w: 6 }
  ]
  const body = { version: 2, items, hidden: ['billing', 'missing', 'a'] }
  expect(put).toHaveBeenCalledTimes(1)
  expect(put).toHaveBeenCalledWith('/api/v1/clinic/ui-layout/home', body, { query: { clinic_id: 'demo' } })
  expect(patchSettings).toHaveBeenCalledWith({ ui: { other: true, home_layout: body } })
  expect(saved.items[0]!.w).toBe(4)
  page.unmount()
})

it('hides right-edge and corner handles on mobile (< 680px) while keeping bottom height handle', async () => {
  observedWidth = 366
  const page = await home()
  await page.get('button').trigger('click')
  expect(page.find('.home-edge-r').exists()).toBe(false)
  expect(page.find('.home-edge-c').exists()).toBe(false)
  expect(page.find('.home-edge-b').exists()).toBe(true)
  await page.get('[data-home-card="a"] .home-edge-b').trigger('keydown', { key: 'ArrowDown' })
  expect(page.get('[data-home-card="a"]').attributes('data-h')).toBe('1')
  page.unmount()
})

it('discards the draft on cancel and restores the default only after confirmation', async () => {
  const page = await home()
  await page.get('button').trigger('click')
  await page.get('[data-home-card="a"] .home-hide-btn').trigger('click')
  await page.findAll('.fixed button')[1]!.trigger('click')
  expect(page.findAll('section')[0]!.text()).toBe('aB')
  expect(put).not.toHaveBeenCalled()

  await page.get('button').trigger('click')
  await page.findAll('.fixed button')[2]!.trigger('click')
  expect(del).not.toHaveBeenCalled()
  await page.findAll('button').at(-1)!.trigger('click')
  await flushPromises()
  expect(del).toHaveBeenCalledTimes(1)
  expect(page.find('.home-edit-bar').exists()).toBe(false)
  page.unmount()
})
