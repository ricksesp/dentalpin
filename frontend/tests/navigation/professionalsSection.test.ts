import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DefaultLayout from '../../app/layouts/default.vue'
import { PERMISSIONS } from '../../app/config/permissions'
import type { ActiveModule } from '../../app/types'

const activeModules = vi.hoisted(() => ({ current: [] as ActiveModule[] }))

mockNuxtImport('useAuth', () => () => ({
  user: ref({ id: 'u1', first_name: 'Demo', last_name: 'User', email: 'demo@example.test' }),
  permissions: useState<string[]>('test:nav:permissions', () => []),
  isAuthenticated: ref(true),
  hasSession: ref(true),
  logout: vi.fn()
}))

mockNuxtImport('useClinic', () => () => ({
  clinicName: ref('Clínica Ejemplo')
}))

mockNuxtImport('useApi', () => () => ({
  get: vi.fn(async () => ({ data: activeModules.current }))
}))

mockNuxtImport('useNavigationBadges', () => () => ref({}))
mockNuxtImport('useDensity', () => () => ({
  density: ref('comfortable'),
  isCompact: ref(false),
  toggle: vi.fn(),
  init: vi.fn()
}))
mockNuxtImport('useBreakpoint', () => () => ({ isTablet: ref(false) }))

function buildActiveModules(): ActiveModule[] {
  return [
    {
      name: 'patients',
      version: '0.1.0',
      category: 'official',
      summary: 'Patients',
      navigation: [
        {
          label: 'nav.patients',
          section: 'clinical',
          icon: 'i-lucide-users',
          to: '/patients',
          permission: PERMISSIONS.patients.read,
          order: 10
        }
      ],
      permissions: [PERMISSIONS.patients.read]
    },
    {
      name: 'odontogram',
      version: '0.3.0',
      category: 'official',
      summary: 'Odontogram',
      navigation: [
        {
          label: 'odontogram.reassignPerformer.nav',
          section: 'professionals',
          icon: 'i-lucide-user-cog',
          to: '/odontogram/reassign-performer',
          permission: PERMISSIONS.clinical.performerReassign,
          order: 35
        }
      ],
      permissions: []
    },
    {
      name: 'reports',
      version: '0.2.0',
      category: 'official',
      summary: 'Reports',
      navigation: [
        {
          label: 'nav.reports',
          section: 'practice',
          icon: 'i-lucide-bar-chart-3',
          to: '/reports',
          permission: PERMISSIONS.reports.billingRead,
          order: 60
        },
        {
          label: 'nav.productionAndPayout',
          section: 'professionals',
          icon: 'i-lucide-coins',
          to: '/reports/payments/production-by-professional',
          permission: PERMISSIONS.reports.productionRead,
          order: 36
        }
      ],
      permissions: [PERMISSIONS.reports.billingRead, PERMISSIONS.reports.productionRead]
    }
  ]
}

function setPermissions(perms: string[]) {
  useState<string[]>('test:nav:permissions', () => []).value = perms
}

beforeEach(() => {
  setPermissions([PERMISSIONS.patients.read])
  activeModules.current = buildActiveModules()
  const state = useState<ActiveModule[] | null>('modules:active', () => null)
  state.value = activeModules.current
})

describe('professionals navigation section', () => {
  it('shows the Professionals header with both entries when user has both permissions (admin)', async () => {
    setPermissions([
      PERMISSIONS.patients.read,
      PERMISSIONS.clinical.performerReassign,
      PERMISSIONS.reports.productionRead
    ])
    const wrapper = await mountSuspended(DefaultLayout)
    try {
      const header = wrapper.find('#nav-section-professionals-label')
      expect(header.exists()).toBe(true)
      expect(header.text()).toMatch(/Professionals|Profesionales/)
      const region = wrapper.get('#nav-section-professionals')
      const hrefs = region.findAll('a').map(a => a.attributes('href'))
      expect(hrefs).toEqual([
        '/odontogram/reassign-performer',
        '/reports/payments/production-by-professional'
      ])
    } finally {
      wrapper.unmount()
    }
  })

  it('shows the Professionals header with only Reassign professional when user only has clinical.performer.reassign', async () => {
    setPermissions([
      PERMISSIONS.patients.read,
      PERMISSIONS.clinical.performerReassign
    ])
    const wrapper = await mountSuspended(DefaultLayout)
    try {
      const header = wrapper.find('#nav-section-professionals-label')
      expect(header.exists()).toBe(true)
      const region = wrapper.get('#nav-section-professionals')
      const hrefs = region.findAll('a').map(a => a.attributes('href'))
      expect(hrefs).toEqual(['/odontogram/reassign-performer'])
    } finally {
      wrapper.unmount()
    }
  })

  it('omits the Professionals header completely when user holds neither permission', async () => {
    setPermissions([PERMISSIONS.patients.read])
    const wrapper = await mountSuspended(DefaultLayout)
    try {
      expect(wrapper.find('#nav-section-professionals-label').exists()).toBe(false)
      expect(wrapper.find('#nav-section-professionals').exists()).toBe(false)
      expect(wrapper.find('#nav-section-clinical-label').exists()).toBe(true)
    } finally {
      wrapper.unmount()
    }
  })
})
