import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, type VueWrapper } from '@vue/test-utils'
import NewInvoicePage from '#module-layers/billing/frontend/pages/invoices/new.vue'

const { get, toastAdd, query } = vi.hoisted(() => ({
  get: vi.fn(),
  toastAdd: vi.fn(),
  query: { value: {} as Record<string, string | string[]> }
}))
mockNuxtImport('useApi', () => () => ({ get, post: vi.fn() }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))
mockNuxtImport('useRoute', () => () => ({ query: query.value, fullPath: '/invoices/new' }))
mockNuxtImport('useI18n', () => () => ({ t: (key: string) => key, locale: ref('en') }))
mockNuxtImport('useClinic', () => () => ({
  currentClinic: ref({ id: 'clinic-1' }),
  fetchClinic: vi.fn(),
  defaultPaymentTermDays: ref(30)
}))
mockNuxtImport('useCurrency', () => () => ({ format: (n: number) => `€${Number(n).toFixed(2)}` }))
// Billing layer composables/helpers are not Nuxt auto-imports when CI runs without layers.
vi.stubGlobal('useInvoices', () => ({ createInvoice: vi.fn() }))

// Minimal selector: shows the selected patient and lets a test pick another.
const PatientVisualSelector = defineComponent({
  props: { modelValue: { type: Object, default: null } },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () => h('div', [
      h('span', { 'data-test': 'selected' }, (props.modelValue as { first_name?: string } | null)?.first_name ?? ''),
      h('button', {
        'type': 'button',
        'data-test': 'pick',
        'onClick': () => emit('update:modelValue', { id: 'p-2', first_name: 'Bea', has_complete_billing_info: true })
      })
    ])
  }
})

const mountPage = () => mountSuspended(NewInvoicePage, {
  global: {
    stubs: { PatientVisualSelector, NewInvoiceItemModal: true },
    mocks: { patientBillingEditPath: (patientId: string) => `/patients/${patientId}?editBilling=1` }
  }
})

const getFormPatientId = (wrapper: VueWrapper) =>
  (wrapper.vm as unknown as { form: { patient_id: string } }).form.patient_id

describe('New invoice page patient preselection (#1631)', () => {
  let wrapper: VueWrapper | undefined

  beforeEach(() => {
    get.mockReset()
    toastAdd.mockReset()
    query.value = {}
  })
  afterEach(() => wrapper?.unmount())

  it('preselects the patient from ?patient_id and updates form.patient_id and billing hint', async () => {
    query.value = { patient_id: 'p-1', from: 'patient' }
    get.mockImplementation((url: string) => {
      if (url === '/api/v1/patients/p-1') {
        return Promise.resolve({ data: { id: 'p-1', first_name: 'Ana', has_complete_billing_info: false } })
      }
      return Promise.resolve({ data: [] })
    })

    wrapper = await mountPage()
    await flushPromises()

    expect(get).toHaveBeenCalledWith('/api/v1/patients/p-1', { errorToast: false })
    expect(wrapper.get('[data-test="selected"]').text()).toBe('Ana')
    expect(getFormPatientId(wrapper)).toBe('p-1')
    expect(wrapper.text()).toContain('invoice.billingDataIncompleteHint')
  })

  it('does not fetch a patient without ?patient_id (or when non-string)', async () => {
    get.mockResolvedValue({ data: [] })

    wrapper = await mountPage()
    await flushPromises()

    expect(get).not.toHaveBeenCalledWith(expect.stringContaining('/api/v1/patients/'), expect.anything())
    expect(get).not.toHaveBeenCalledWith(expect.stringContaining('/api/v1/patients/'))
    expect(wrapper.get('[data-test="selected"]').text()).toBe('')
    expect(getFormPatientId(wrapper)).toBe('')

    wrapper.unmount()
    get.mockClear()
    query.value = { patient_id: ['p-1', 'p-2'] }

    wrapper = await mountPage()
    await flushPromises()

    expect(get).not.toHaveBeenCalledWith(expect.stringContaining('/api/v1/patients/'), expect.anything())
    expect(wrapper.get('[data-test="selected"]').text()).toBe('')
    expect(getFormPatientId(wrapper)).toBe('')
  })

  it('stays empty without an error toast when the patient fetch fails', async () => {
    query.value = { patient_id: 'p-1' }
    get.mockImplementation((url: string) => {
      if (url === '/api/v1/patients/p-1') return Promise.reject(new Error('404'))
      return Promise.resolve({ data: [] })
    })

    wrapper = await mountPage()
    await flushPromises()

    expect(wrapper.get('[data-test="selected"]').text()).toBe('')
    expect(getFormPatientId(wrapper)).toBe('')
    expect(toastAdd).not.toHaveBeenCalled()
  })

  it('does not overwrite a patient picked before the fetch resolves', async () => {
    query.value = { patient_id: 'p-1' }
    let resolvePatient!: (v: unknown) => void
    get.mockImplementation((url: string) => {
      if (url === '/api/v1/patients/p-1') {
        return new Promise((r) => {
          resolvePatient = r
        })
      }
      return Promise.resolve({ data: [] })
    })

    wrapper = await mountPage()
    await wrapper.get('[data-test="pick"]').trigger('click')
    resolvePatient({ data: { id: 'p-1', first_name: 'Ana', has_complete_billing_info: true } })
    await flushPromises()

    expect(wrapper.get('[data-test="selected"]').text()).toBe('Bea')
    expect(getFormPatientId(wrapper)).toBe('p-2')
  })
})
