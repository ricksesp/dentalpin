import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import BudgetItemEditModal from '#module-layers/budget/frontend/components/budget/BudgetItemEditModal.vue'
import BudgetDetailPage from '#module-layers/budget/frontend/pages/budgets/[id].vue'
import type { BudgetDetail, BudgetItem } from '~/types'

// #1699: Edit a quote line's unit price, line discount and notes from the UI.
// Covers:
// 1. Pencil edit action visible on draft standalone and plan-linked quotes (add/remove stay hidden on plan-linked).
// 2. Edit action hidden on sent / accepted / cancelled quotes and without budget.write permission.
// 3. Modal blocks percentage > 100 (and amount > line subtotal / negative price) and previews totals live.
// 4. Saving calls updateItem with the right payload and refreshes the quote and totals.

const budgetState = ref<BudgetDetail | null>(null)
const grantedPermissions = ref<Set<string>>(new Set(['budget.read', 'budget.write']))

const fetchBudgetSpy = vi.fn(async () => budgetState.value)
const updateItemSpy = vi.fn(async () => budgetState.value?.items[0])
const toastAddSpy = vi.fn()

mockNuxtImport('useRoute', () => () => ({
  params: { id: 'bud-1' },
  query: {},
  fullPath: '/budgets/bud-1'
}))
mockNuxtImport('useI18n', () => () => ({
  t: (key: string, params?: Record<string, unknown>) =>
    params ? `${key}:${JSON.stringify(params)}` : key,
  locale: ref('en')
}))
mockNuxtImport('useToast', () => () => ({
  add: toastAddSpy
}))
mockNuxtImport('usePermissions', () => () => ({
  can: (perm: string) => grantedPermissions.value.has(perm),
  isAdmin: ref(false)
}))
mockNuxtImport('useApi', () => () => ({
  get: vi.fn(async () => ({ data: [] })),
  post: vi.fn(),
  put: vi.fn(),
  del: vi.fn()
}))
mockNuxtImport('useCurrency', () => () => ({
  format: (v: number | string | null | undefined) => `${Number(v || 0).toFixed(2)} €`,
  symbol: () => '€'
}))

vi.stubGlobal('useClinicNotificationChannels', () => ({
  documentButtonsForPatient: () => [],
  preferredChannel: ref('email'),
  ensureLoaded: vi.fn()
}))

vi.stubGlobal('useBudgets', () => ({
  currentBudget: budgetState,
  isLoading: ref(false),
  fetchBudget: fetchBudgetSpy,
  updateBudget: vi.fn(),
  updateItem: updateItemSpy,
  removeItem: vi.fn(),
  sendBudget: vi.fn(),
  acceptBudget: vi.fn(),
  rejectBudget: vi.fn(),
  cancelBudget: vi.fn(),
  duplicateBudget: vi.fn(),
  resendBudget: vi.fn(),
  downloadPDF: vi.fn(),
  canEdit: (b: BudgetDetail) => b.status === 'draft',
  canSend: (b: BudgetDetail) => b.status === 'draft',
  canAccept: (b: BudgetDetail) => ['draft', 'sent'].includes(b.status),
  canCancel: (b: BudgetDetail) => !['completed', 'rejected', 'expired', 'cancelled'].includes(b.status),
  canResend: (b: BudgetDetail) => ['rejected', 'expired', 'cancelled'].includes(b.status)
}))

function makeItem(overrides: Partial<BudgetItem> = {}): BudgetItem {
  return {
    id: 'item-1',
    budget_id: 'bud-1',
    catalog_item_id: 'cat-1',
    unit_price: 120,
    quantity: 1,
    discount_type: undefined,
    discount_value: undefined,
    vat_type_id: undefined,
    vat_rate: 0,
    line_subtotal: 120,
    line_discount: 0,
    line_tax: 0,
    line_total: 120,
    global_discount_share: 0,
    net_line_total: 120,
    tooth_number: 16,
    surfaces: ['O'],
    invoiced_quantity: 0,
    display_order: 0,
    notes: undefined,
    created_at: '2026-12-10T10:00:00Z',
    updated_at: '2026-12-10T10:00:00Z',
    catalog_item: {
      id: 'cat-1',
      internal_code: 'OBT-01',
      names: { en: 'Composite filling', es: 'Obturación composite' },
      default_price: 120
    },
    ...overrides
  }
}

function makeBudget(overrides: Partial<BudgetDetail> = {}): BudgetDetail {
  return {
    id: 'bud-1',
    clinic_id: 'clinic-1',
    patient_id: 'pat-1',
    budget_number: 'PRES-2026-0001',
    version: 1,
    status: 'draft',
    valid_from: '2026-12-10',
    valid_until: '2027-01-09',
    created_by: 'user-1',
    subtotal: 120,
    total_discount: 0,
    total_tax: 0,
    total: 120,
    created_at: '2026-12-10T10:00:00Z',
    updated_at: '2026-12-10T10:00:00Z',
    patient: {
      id: 'pat-1',
      first_name: 'Elena',
      last_name: 'Demo',
      email: 'elena@example.test'
    },
    items: [makeItem()],
    signatures: [],
    ...overrides
  }
}

const modalStub = {
  props: ['open'],
  emits: ['update:open'],
  template: '<div v-if="open"><slot name="content" /></div>'
}

describe('budget line item editing (#1699)', () => {
  let wrapper: VueWrapper | undefined

  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    budgetState.value = null
    grantedPermissions.value = new Set(['budget.read', 'budget.write'])
    vi.clearAllMocks()
  })

  async function mountDetail(budget: BudgetDetail) {
    budgetState.value = budget
    wrapper = await mountSuspended(BudgetDetailPage, {
      global: {
        stubs: {
          BudgetItemModal: true,
          PublicBudgetLinkCard: true,
          BudgetSignatureCard: true,
          ModuleSlot: true,
          UModal: modalStub
        }
      }
    })
    await flushPromises()
    return wrapper
  }

  it('shows edit action on draft standalone quote alongside add and delete', async () => {
    const w = await mountDetail(makeBudget({ status: 'draft', treatment_plan: undefined }))

    expect(w.find('[data-testid="edit-budget-item-item-1"]').exists()).toBe(true)
    expect(w.find('button[aria-label="common.delete"]').exists()).toBe(true)
    expect(w.text()).toContain('budget.items.add')
  })

  it('shows edit action on draft plan-linked quote while keeping add and delete hidden', async () => {
    const w = await mountDetail(makeBudget({
      status: 'draft',
      treatment_plan: {
        id: 'plan-1',
        plan_number: 'PLAN-2026-0001',
        title: 'Rehabilitation',
        status: 'pending'
      }
    }))

    expect(w.find('[data-testid="edit-budget-item-item-1"]').exists()).toBe(true)
    expect(w.find('button[aria-label="common.delete"]').exists()).toBe(false)
    expect(w.text()).not.toContain('budget.items.add')
  })

  it.each(['sent', 'accepted', 'cancelled'] as const)(
    'hides edit action on %s quotes',
    async (status) => {
      const w = await mountDetail(makeBudget({ status }))

      expect(w.find('[data-testid="edit-budget-item-item-1"]').exists()).toBe(false)
    }
  )

  it('hides edit action on draft quotes when user lacks budget.write permission', async () => {
    grantedPermissions.value = new Set(['budget.read'])
    const w = await mountDetail(makeBudget({ status: 'draft' }))

    expect(w.find('[data-testid="edit-budget-item-item-1"]').exists()).toBe(false)
  })

  it('blocks percentage discounts above 100 and amount discounts above the line subtotal', async () => {
    wrapper = await mountSuspended(BudgetItemEditModal, {
      props: {
        open: true,
        budgetId: 'bud-1',
        item: makeItem({ unit_price: 100, quantity: 2, vat_rate: 10 })
      },
      global: {
        stubs: { UModal: modalStub }
      }
    })
    await flushPromises()

    const vm = wrapper.vm as unknown as {
      form: { unit_price: string, discount_type: string, discount_value: string, notes: string }
    }

    // Initial live preview: 2 * 100 + 10% VAT = 220.00 €
    expect(wrapper.find('[data-testid="budget-item-preview-total"]').text()).toContain('220.00 €')

    // Percentage > 100 is blocked
    vm.form.discount_type = 'percentage'
    vm.form.discount_value = '105'
    await flushPromises()

    expect(wrapper.text()).toContain('budget.items.discountPercentageMax')
    const saveBtn = wrapper.find('[data-testid="budget-item-save"]')
    expect(saveBtn.attributes('disabled')).toBeDefined()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(updateItemSpy).not.toHaveBeenCalled()

    // Absolute > line subtotal (200) is blocked
    vm.form.discount_type = 'absolute'
    vm.form.discount_value = '250'
    await flushPromises()

    expect(wrapper.text()).toContain('budget.items.discountAmountMax')
    expect(saveBtn.attributes('disabled')).toBeDefined()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(updateItemSpy).not.toHaveBeenCalled()

    // Negative unit price is blocked
    vm.form.discount_type = 'none'
    vm.form.unit_price = '-5'
    await flushPromises()

    expect(wrapper.text()).toContain('budget.items.unitPriceMin')
    expect(saveBtn.attributes('disabled')).toBeDefined()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(updateItemSpy).not.toHaveBeenCalled()
  })

  it('calls updateItem with the right payload and refreshes the quote and totals on save', async () => {
    const initialBudget = makeBudget({
      status: 'draft',
      subtotal: 120,
      total_discount: 0,
      total: 120,
      items: [makeItem({ unit_price: 120, quantity: 1, line_subtotal: 120, line_total: 120, net_line_total: 120 })]
    })

    const updatedBudget = makeBudget({
      status: 'draft',
      subtotal: 100,
      total_discount: 10,
      total: 90,
      items: [makeItem({
        unit_price: 100,
        quantity: 1,
        discount_type: 'percentage',
        discount_value: 10,
        line_subtotal: 100,
        line_discount: 10,
        line_total: 90,
        net_line_total: 90,
        notes: 'Courtesy discount'
      })]
    })

    updateItemSpy.mockImplementationOnce(async () => {
      budgetState.value = updatedBudget
      return updatedBudget.items[0]
    })

    const w = await mountDetail(initialBudget)
    fetchBudgetSpy.mockClear()

    // Open edit modal from the line's pencil button
    await w.find('[data-testid="edit-budget-item-item-1"]').trigger('click')
    await flushPromises()

    const modal = w.findComponent(BudgetItemEditModal)
    expect(modal.props('open')).toBe(true)

    const modalVm = modal.vm as unknown as {
      form: { unit_price: string, discount_type: string, discount_value: string, notes: string }
    }
    modalVm.form.unit_price = '100'
    modalVm.form.discount_type = 'percentage'
    modalVm.form.discount_value = '10'
    modalVm.form.notes = 'Courtesy discount'
    await flushPromises()

    // Live preview reflects updated price & 10% discount -> 90.00 €
    expect(w.find('[data-testid="budget-item-preview-total"]').text()).toContain('90.00 €')

    // Save
    await w.find('[data-testid="budget-item-save"]').trigger('click')
    await flushPromises()

    expect(updateItemSpy).toHaveBeenCalledTimes(1)
    expect(updateItemSpy).toHaveBeenCalledWith('bud-1', 'item-1', {
      unit_price: 100,
      discount_type: 'percentage',
      discount_value: 10,
      notes: 'Courtesy discount'
    })
    // Quote refreshed and totals updated on screen
    expect(fetchBudgetSpy).toHaveBeenCalledWith('bud-1')
    expect(w.text()).toContain('90.00 €')
    expect(w.text()).toContain('-10.00 €')
    expect(w.text()).toContain('Courtesy discount')
  })

  it('sends null discount and notes when clearing an existing line discount', async () => {
    wrapper = await mountSuspended(BudgetItemEditModal, {
      props: {
        open: true,
        budgetId: 'bud-1',
        item: makeItem({
          unit_price: 80,
          discount_type: 'absolute',
          discount_value: 15,
          notes: 'Old note'
        })
      },
      global: {
        stubs: { UModal: modalStub }
      }
    })
    await flushPromises()

    const vm = wrapper.vm as unknown as {
      form: { unit_price: string, discount_type: string, discount_value: string, notes: string }
    }
    vm.form.discount_type = 'none'
    vm.form.notes = '   '
    await flushPromises()

    await wrapper.find('[data-testid="budget-item-save"]').trigger('click')
    await flushPromises()

    expect(updateItemSpy).toHaveBeenCalledWith('bud-1', 'item-1', {
      unit_price: 80,
      discount_type: null,
      discount_value: null,
      notes: null
    })
  })
})
