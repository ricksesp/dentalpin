import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PERMISSIONS } from '../../app/config/permissions'
import ProfessionalRatesSettingsPage from '../../../backend/app/modules/reports/frontend/components/settings/ProfessionalRatesSettingsPage.vue'
import ProductionByProfessionalPage from '../../../backend/app/modules/reports/frontend/pages/reports/payments/production-by-professional.vue'

const registered = vi.hoisted(() => [] as Array<Record<string, unknown>>)
vi.mock('~~/app/composables/useSettingsRegistry', () => ({
  registerSettingsPage: (entry: Record<string, unknown>) => { registered.push(entry) }
}))

const granted = vi.hoisted(() => ({ current: new Set<string>() }))
mockNuxtImport('usePermissions', () => () => ({
  can: (perm: string) => granted.current.has(perm),
  canAny: (perms: string[]) => perms.some(p => granted.current.has(p))
}))

const professionalsData = [
  {
    professional_id: 'prof-1',
    professional_name: 'Dra. Elena Ejemplo',
    can_add: true,
    rates: [
      { id: 'rate-2', percent: '45.00', effective_from: '2026-02-01' },
      { id: 'rate-1', percent: '40.00', effective_from: '2025-09-01' }
    ]
  },
  {
    professional_id: 'prof-2',
    professional_name: 'Dr. Marcos Prueba',
    can_add: true,
    rates: []
  }
]

const get = vi.fn(async (url: string) => {
  if (url.endsWith('/rates')) return { data: professionalsData }
  return {
    data: {
      date_from: '2026-01-01',
      date_to: '2026-01-31',
      total: '100.00',
      payable: '45.00',
      missing_rate_count: 0,
      professionals: []
    }
  }
})
const post = vi.fn(async () => ({ data: { id: 'rate-new', percent: '50.00', effective_from: '2026-03-01' } }))
const patch = vi.fn(async () => ({ data: { id: 'rate-2', percent: '46.00', effective_from: '2026-02-01' } }))

mockNuxtImport('useApi', () => () => ({ get, post, patch, raw: vi.fn() }))
mockNuxtImport('useClinic', () => () => ({
  currentClinic: ref({ id: 'clinic-1', timezone: 'Europe/Madrid' })
}))
mockNuxtImport('useAuth', () => () => ({
  user: ref({ id: 'user-1' })
}))
mockNuxtImport('useCurrency', () => () => ({
  format: (value: string | number) => `${value} €`
}))

beforeEach(() => {
  granted.current = new Set()
  get.mockClear()
  post.mockClear()
  patch.mockClear()
})

afterEach(() => {
  registered.length = 0
})

describe('reports settings plugin', () => {
  it('registers professional-rates under Settings → People gated by reports.production.read', async () => {
    const plugin = (await import('../../../backend/app/modules/reports/frontend/plugins/settings.client')).default as unknown as (app: unknown) => void
    plugin(useNuxtApp())
    const entry = registered.find(e => e.path === 'professional-rates')
    expect(entry).toBeDefined()
    expect(entry).toMatchObject({
      category: 'people',
      path: 'professional-rates',
      permission: PERMISSIONS.reports.productionRead
    })
  })
})

describe('ProfessionalRatesSettingsPage', () => {
  it('blocks access and skips API calls without reports.production.read', async () => {
    const wrapper = await mountSuspended(ProfessionalRatesSettingsPage)
    await flushPromises()
    try {
      expect(get).not.toHaveBeenCalled()
      expect(wrapper.text()).not.toContain('Dra. Elena Ejemplo')
      expect(wrapper.find('[data-testid="professional-rate-history"]').exists()).toBe(false)
    } finally {
      wrapper.unmount()
    }
  })

  it('shows summary table, Not set status, and read-only history with only reports.production.read', async () => {
    granted.current = new Set([PERMISSIONS.reports.productionRead])
    const wrapper = await mountSuspended(ProfessionalRatesSettingsPage)
    await flushPromises()
    try {
      expect(get).toHaveBeenCalledWith('/api/v1/reports/payments/production-by-professional/rates', { errorToast: false })
      const text = wrapper.text()
      expect(text).toContain('Dra. Elena Ejemplo')
      expect(text).toContain('Dr. Marcos Prueba')
      expect(text).toMatch(/45\s?%/)
      expect(text).toMatch(/Not set|Sin definir|productionReport\.rateNotSet/)
      expect(wrapper.find('[data-testid="professional-rate-history"]').exists()).toBe(true)
      // No write buttons for read-only user
      const buttons = wrapper.findAll('button').map(b => b.text())
      expect(buttons.some(label => /New percentage|Nuevo porcentaje/.test(label))).toBe(false)
      expect(buttons.some(label => /Correct|Corregir/.test(label))).toBe(false)
    } finally {
      wrapper.unmount()
    }
  })

  it('allows creating a rate and correcting a typo with warning when user has reports.production.manage', async () => {
    granted.current = new Set([PERMISSIONS.reports.productionRead, PERMISSIONS.reports.productionManage])
    const wrapper = await mountSuspended(ProfessionalRatesSettingsPage)
    await flushPromises()
    try {
      expect(wrapper.text()).toMatch(/only for typos|solo para erratas|correctOnlyTyposHint/i)

      const newBtn = wrapper.findAll('button').find(b => /New percentage|Nuevo porcentaje|addRate/.test(b.text()))!
      await newBtn.trigger('click')
      await flushPromises()

      await wrapper.get('input[type="date"]').setValue('2026-03-01')
      await wrapper.get('input[type="number"]').setValue('50')
      await wrapper.get('form').trigger('submit.prevent')
      await flushPromises()

      expect(post).toHaveBeenCalledWith(
        '/api/v1/reports/payments/production-by-professional/rates',
        { professional_id: 'prof-1', effective_from: '2026-03-01', percent: '50' },
        { errorToast: false }
      )

      const correctBtn = wrapper.findAll('button').find(b => /Correct|Corregir|correctRate/.test(b.text()))!
      await correctBtn.trigger('click')
      await flushPromises()

      expect(wrapper.text()).toMatch(/only for typos|solo para erratas|correctRateWarning/i)
      await wrapper.get('input[type="number"]').setValue('46')
      await wrapper.get('form').trigger('submit.prevent')
      await flushPromises()

      expect(patch).toHaveBeenCalledWith(
        '/api/v1/reports/payments/production-by-professional/rates/rate-2',
        { percent: '46' },
        { errorToast: false }
      )
    } finally {
      wrapper.unmount()
    }
  })
})

describe('ProductionByProfessionalPage manage percentages link', () => {
  it('hides the Manage percentages link without reports.production.read', async () => {
    const wrapper = await mountSuspended(ProductionByProfessionalPage)
    await flushPromises()
    try {
      const links = wrapper.findAll('a')
      expect(links.some(a => a.attributes('href') === '/settings/people/professional-rates')).toBe(false)
    } finally {
      wrapper.unmount()
    }
  })

  it('shows the Manage percentages link to /settings/people/professional-rates with reports.production.read', async () => {
    granted.current = new Set([PERMISSIONS.reports.productionRead])
    const wrapper = await mountSuspended(ProductionByProfessionalPage)
    await flushPromises()
    try {
      const link = wrapper.findAll('a').find(a => a.attributes('href') === '/settings/people/professional-rates')
      expect(link).toBeDefined()
      expect(link!.text()).toMatch(/Manage percentages|Gestionar porcentajes|manageRates/)
    } finally {
      wrapper.unmount()
    }
  })
})
