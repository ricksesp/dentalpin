import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { afterAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import TreatmentBar from '#module-layers/odontogram/frontend/components/odontogram/TreatmentBar.vue'
import { useTreatmentCatalog } from '#module-layers/catalog/frontend/composables/useTreatmentCatalog'

// #1612: walk-in visits. The bar offers "Registrar como realizado" (done today,
// ready to charge, no plan) to users who can write treatments, and then also
// exposes the whole-mouth items, creating them through the performed path.

const { get, createGlobalTreatment, granted, perfToast } = vi.hoisted(() => ({
  get: vi.fn(),
  createGlobalTreatment: vi.fn(),
  granted: { value: new Set<string>() },
  perfToast: vi.fn()
}))
mockNuxtImport('useApi', () => () => ({ get, post: vi.fn(), put: vi.fn(), patch: vi.fn(), del: vi.fn() }))
mockNuxtImport('usePermissions', () => () => ({
  can: (p: string) => granted.value.has(p),
  canAny: (ps: string[]) => ps.some(p => granted.value.has(p)),
  isAdmin: ref(false)
}))

vi.stubGlobal('useTreatmentCatalog', useTreatmentCatalog)
vi.stubGlobal('useTreatments', () => ({ createGlobalTreatment }))
vi.stubGlobal('useTreatmentPlans', () => ({ addItem: vi.fn() }))
vi.stubGlobal('usePerformedToast', () => ({ show: perfToast }))
afterAll(() => vi.unstubAllGlobals())

const WRITE = 'odontogram.treatments.write'
const PRICE_OVERRIDE = 'odontogram.treatments.price_override'
const PATIENT = '00000000-0000-4000-8000-000000000001'

const composite = {
  id: '11111111-1111-4111-8111-111111111111',
  internal_code: 'OBT-C',
  names: { en: 'Composite', es: 'Composite' },
  default_price: '90.00',
  treatment_scope: 'tooth',
  requires_surfaces: true,
  is_diagnostic: false,
  pricing_strategy: 'flat',
  odontogram_treatment_type: 'filling_composite',
  visualization_rules: [],
  visualization_config: {},
  clinical_category: 'restauradora',
  category_key: 'restorative',
  category_names: { en: 'Restorative' }
}
const checkup = {
  ...composite,
  id: '22222222-2222-4222-8222-222222222222',
  internal_code: 'GLB-CHECKUP',
  names: { en: 'Synthetic checkup', es: 'Revisión sintética' },
  treatment_scope: 'global_mouth',
  requires_surfaces: false,
  odontogram_treatment_type: null,
  clinical_category: 'diagnostico',
  category_key: 'diagnostico',
  category_names: { en: 'Diagnosis' }
}

const toggle = '[data-testid="record-performed-toggle"]'
const priceInput = '[data-testid="performed-price-input"]'
const confirmGlobal = '[data-testid="confirm-global-performed"]'

async function mountBar(props: Record<string, unknown>) {
  const wrapper = await mountSuspended(TreatmentBar, {
    props: { selectedStatus: 'existing', patientId: PATIENT, ...props }
  })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  granted.value = new Set()
  get.mockReset()
  get.mockResolvedValue({ data: [composite, checkup] })
  createGlobalTreatment.mockReset()
  perfToast.mockReset()
})

describe('TreatmentBar record-as-performed (#1612)', () => {
  it('shows the switch only to users with odontogram.treatments.write', async () => {
    const without = await mountBar({ mode: 'diagnosis' })
    expect(without.find(toggle).exists()).toBe(false)

    granted.value = new Set([WRITE])
    const withWrite = await mountBar({ mode: 'diagnosis' })
    expect(withWrite.find(toggle).exists()).toBe(true)
    const full = await mountBar({ mode: 'full' })
    expect(full.find(toggle).exists()).toBe(true)
  })

  it('does not show it in planning mode (a plan records planned work)', async () => {
    granted.value = new Set([WRITE])
    const wrapper = await mountBar({ mode: 'planning', selectedStatus: 'planned' })
    expect(wrapper.find(toggle).exists()).toBe(false)
  })

  it('emits update:recordPerformed when toggled', async () => {
    granted.value = new Set([WRITE])
    const wrapper = await mountBar({ mode: 'diagnosis', recordPerformed: false })
    await wrapper.find(toggle).trigger('click')
    expect(wrapper.emitted('update:recordPerformed')).toEqual([[true]])
  })

  it('offers whole-mouth items only while the switch is on, and creates them performed', async () => {
    granted.value = new Set([WRITE])
    const off = await mountBar({ mode: 'diagnosis', recordPerformed: false })
    expect(off.text()).not.toContain('Whole mouth')

    // Diagnostic conditions cannot be performed: their tab is gone too.
    expect(off.findAll('button.category-tab').map(b => b.text())).toContain('Diagnosis')

    createGlobalTreatment.mockResolvedValue({
      id: 't1',
      status: 'existing',
      clinical_type: 'other',
      catalog_item: { names: { en: 'Synthetic checkup' } }
    })
    const on = await mountBar({ mode: 'diagnosis', recordPerformed: true })
    const tab = on.findAll('button.category-tab').find(b => /Whole mouth|Boca completa/.test(b.text()))
    expect(tab).toBeTruthy()
    expect(on.findAll('button.category-tab').map(b => b.text())).not.toContain('Diagnosis')
    await tab!.trigger('click')
    await flushPromises()
    const item = on.findAll('button').find(b => b.text().includes('Synthetic checkup') || b.attributes('title')?.includes('Synthetic checkup'))
    expect(item).toBeTruthy()
    await item!.trigger('click')
    await flushPromises()

    expect(createGlobalTreatment).toHaveBeenCalledWith(PATIENT, expect.objectContaining({
      catalogItemId: checkup.id,
      scope: 'global_mouth',
      performed: true
    }))
    expect(perfToast).toHaveBeenCalledWith(expect.objectContaining({ patientId: PATIENT }))
    expect(on.emitted('treatmentApplied')).toHaveLength(1)
  })

  it('does not celebrate when the perform step failed (treatment stayed planned)', async () => {
    granted.value = new Set([WRITE])
    createGlobalTreatment.mockResolvedValue({ id: 't2', status: 'planned', clinical_type: 'other' })
    const on = await mountBar({ mode: 'diagnosis', recordPerformed: true })
    const tab = on.findAll('button.category-tab').find(b => /Whole mouth|Boca completa/.test(b.text()))
    await tab!.trigger('click')
    await flushPromises()
    const item = on.findAll('button').find(b => b.attributes('title')?.includes('Synthetic checkup') || b.text().includes('Synthetic checkup'))
    await item!.trigger('click')
    await flushPromises()
    expect(perfToast).not.toHaveBeenCalled()
  })
})

describe('TreatmentBar price override on perform (#1621)', () => {
  it('shows the price input only with the switch on AND odontogram.treatments.price_override', async () => {
    granted.value = new Set([WRITE, PRICE_OVERRIDE])
    const switchOff = await mountBar({ mode: 'diagnosis', recordPerformed: false })
    expect(switchOff.find(priceInput).exists()).toBe(false)

    granted.value = new Set([WRITE])
    const noPerm = await mountBar({ mode: 'diagnosis', recordPerformed: true })
    expect(noPerm.find(priceInput).exists()).toBe(false)

    granted.value = new Set([WRITE, PRICE_OVERRIDE])
    const allowed = await mountBar({ mode: 'diagnosis', recordPerformed: true })
    expect(allowed.find(priceInput).exists()).toBe(true)
  })

  it('prefills catalog price for a selected tooth treatment and emits override only when changed', async () => {
    granted.value = new Set([WRITE, PRICE_OVERRIDE])
    const wrapper = await mountBar({
      mode: 'diagnosis',
      recordPerformed: true,
      selectedCatalogItemId: composite.id,
      selectedTreatment: 'filling_composite'
    })

    const input = wrapper.find(priceInput)
    expect((input.element as HTMLInputElement).value).toBe('90.00')

    await input.setValue('75.50')
    await flushPromises()
    expect(wrapper.emitted('update:performedPrice')?.at(-1)).toEqual([75.5])

    await input.setValue('90')
    await flushPromises()
    expect(wrapper.emitted('update:performedPrice')?.at(-1)).toEqual([null])
  })

  it('prefills and sends price on Boca completa only when changed', async () => {
    granted.value = new Set([WRITE, PRICE_OVERRIDE])
    createGlobalTreatment.mockResolvedValue({
      id: 't3',
      status: 'existing',
      clinical_type: 'other',
      catalog_item: { names: { en: 'Synthetic checkup' } }
    })

    const wrapper = await mountBar({ mode: 'diagnosis', recordPerformed: true })
    const tab = wrapper.findAll('button.category-tab').find(b => /Whole mouth|Boca completa/.test(b.text()))
    await tab!.trigger('click')
    await flushPromises()

    const item = wrapper.findAll('button').find(b => b.text().includes('Synthetic checkup') || b.attributes('title')?.includes('Synthetic checkup'))
    await item!.trigger('click')
    await flushPromises()

    // Pauses on confirm bar with prefilled catalog price (90.00), does not fire yet.
    expect(createGlobalTreatment).not.toHaveBeenCalled()
    const input = wrapper.find(priceInput)
    expect((input.element as HTMLInputElement).value).toBe('90.00')

    // Confirm without changing -> no `price` key sent.
    await wrapper.find(confirmGlobal).trigger('click')
    await flushPromises()
    expect(createGlobalTreatment).toHaveBeenCalledTimes(1)
    expect(createGlobalTreatment.mock.calls[0]![1]).not.toHaveProperty('price')

    // Select again, change price to 45 -> sends `price: 45`.
    await item!.trigger('click')
    await flushPromises()
    await input.setValue('45')
    await flushPromises()
    await wrapper.find(confirmGlobal).trigger('click')
    await flushPromises()
    expect(createGlobalTreatment).toHaveBeenCalledTimes(2)
    expect(createGlobalTreatment.mock.calls[1]![1]).toMatchObject({
      catalogItemId: checkup.id,
      scope: 'global_mouth',
      performed: true,
      price: 45
    })
  })
})
