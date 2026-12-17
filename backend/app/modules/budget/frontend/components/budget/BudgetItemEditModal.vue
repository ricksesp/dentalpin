<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import type { BudgetItem, BudgetItemUpdate, DiscountType } from '~~/app/types'
import { errorMessage } from '~~/app/utils/error'
import { budgetLineAmounts } from '../../utils/budgetLineAmounts'

type DiscountSelection = 'none' | DiscountType

const props = defineProps<{
  open: boolean
  budgetId: string
  item: DeepReadonly<BudgetItem> | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  'updated': []
}>()

const { t, locale } = useI18n()
const toast = useToast()
const { format: formatMoney, symbol: currencySymbol } = useCurrency()
const { updateItem } = useBudgets()

const form = reactive<{
  unit_price: string
  discount_type: DiscountSelection
  discount_value: string
  notes: string
}>({
  unit_price: '',
  discount_type: 'none',
  discount_value: '',
  notes: ''
})

const isSubmitting = ref(false)

function parseNumericInput(raw: string | number | null | undefined): number | null {
  if (raw === null || raw === undefined) return null
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null
  const trimmed = raw.trim()
  if (!trimmed) return null
  const parsed = Number(trimmed)
  return Number.isFinite(parsed) ? parsed : null
}

function syncFromItem(item: DeepReadonly<BudgetItem> | null) {
  if (!item) return
  form.unit_price = String(Number(item.unit_price))
  form.discount_type = item.discount_type ?? 'none'
  form.discount_value = item.discount_type && item.discount_value != null
    ? String(Number(item.discount_value))
    : ''
  form.notes = item.notes ?? ''
}

watch(
  [() => props.open, () => props.item],
  ([isOpen, item]) => {
    if (isOpen && item) {
      syncFromItem(item)
    }
  },
  { immediate: true }
)

watch(() => form.discount_type, (nextType) => {
  if (nextType === 'none') {
    form.discount_value = ''
  }
})

const itemName = computed(() => {
  const item = props.item
  if (!item?.catalog_item) return '-'
  return item.catalog_item.names[locale.value]
    || item.catalog_item.names.es
    || item.catalog_item.names.en
    || item.catalog_item.internal_code
})

const parsedUnitPrice = computed(() => parseNumericInput(form.unit_price))
const parsedDiscountValue = computed(() => parseNumericInput(form.discount_value))

const lineSubtotal = computed(() => {
  if (!props.item || parsedUnitPrice.value === null || parsedUnitPrice.value < 0) return 0
  return budgetLineAmounts({
    unit_price: parsedUnitPrice.value,
    quantity: props.item.quantity
  }, 0).subtotal
})

const unitPriceError = computed<string | undefined>(() => {
  if (parsedUnitPrice.value === null || parsedUnitPrice.value < 0) {
    return t('budget.items.unitPriceMin')
  }
  return undefined
})

const discountError = computed<string | undefined>(() => {
  if (form.discount_type === 'none') return undefined
  const value = parsedDiscountValue.value
  if (value === null) return undefined
  if (value < 0) {
    return t('budget.items.discountNegative')
  }
  if (form.discount_type === 'percentage' && value > 100) {
    return t('budget.items.discountPercentageMax')
  }
  if (form.discount_type === 'absolute' && value > lineSubtotal.value) {
    return t('budget.items.discountAmountMax', { max: formatMoney(lineSubtotal.value) })
  }
  return undefined
})

const hasValidationError = computed(() => Boolean(unitPriceError.value || discountError.value))

const previewAmounts = computed(() => {
  if (!props.item) {
    return { subtotal: 0, discount: 0, tax: 0, total: 0 }
  }
  const safePrice = parsedUnitPrice.value !== null && parsedUnitPrice.value >= 0
    ? parsedUnitPrice.value
    : 0
  const rawDiscount = parsedDiscountValue.value
  let previewDiscountType: DiscountType | null = null
  let previewDiscountValue: number | null = null
  if (form.discount_type !== 'none' && rawDiscount !== null && rawDiscount > 0) {
    previewDiscountType = form.discount_type
    previewDiscountValue = form.discount_type === 'percentage'
      ? Math.min(rawDiscount, 100)
      : Math.min(rawDiscount, lineSubtotal.value)
  }
  return budgetLineAmounts({
    unit_price: safePrice,
    quantity: props.item.quantity,
    discount_type: previewDiscountType,
    discount_value: previewDiscountValue
  }, Number(props.item.vat_rate || 0))
})

const discountTypeOptions = computed(() => [
  { label: t('budget.items.noDiscount'), value: 'none' as DiscountSelection },
  { label: t('budget.absolute'), value: 'absolute' as DiscountSelection },
  { label: t('budget.percentage'), value: 'percentage' as DiscountSelection }
])

async function handleSubmit() {
  if (!props.item || hasValidationError.value || parsedUnitPrice.value === null) return

  const hasDiscount = form.discount_type !== 'none'
    && parsedDiscountValue.value !== null
    && parsedDiscountValue.value > 0

  const payload: BudgetItemUpdate = {
    unit_price: parsedUnitPrice.value,
    discount_type: hasDiscount ? (form.discount_type as DiscountType) : null,
    discount_value: hasDiscount ? parsedDiscountValue.value : null,
    notes: form.notes.trim() ? form.notes : null
  }

  isSubmitting.value = true
  try {
    await updateItem(props.budgetId, props.item.id, payload)

    toast.add({
      title: t('common.success'),
      description: t('budget.messages.itemUpdated'),
      color: 'success'
    })

    emit('updated')
    emit('update:open', false)
  } catch (e) {
    toast.add({
      title: t('common.error'),
      description: errorMessage(e, t('budget.errors.update')),
      color: 'error'
    })
  } finally {
    isSubmitting.value = false
  }
}

function close() {
  emit('update:open', false)
}
</script>

<template>
  <UModal
    :open="open"
    @update:open="emit('update:open', $event)"
  >
    <template #content>
      <UCard class="w-full max-w-lg">
        <template #header>
          <div class="flex items-center justify-between">
            <h2 class="text-h1 text-default">
              {{ t('budget.items.edit') }}
            </h2>
            <UButton
              variant="ghost"
              color="neutral"
              icon="i-lucide-x"
              :aria-label="t('common.close')"
              @click="close"
            />
          </div>
        </template>

        <form
          v-if="item"
          class="space-y-4"
          @submit.prevent="handleSubmit"
        >
          <!-- Item summary -->
          <div class="flex items-center justify-between gap-2 text-sm text-muted">
            <div class="flex items-center gap-2 flex-wrap min-w-0">
              <span class="font-medium text-default">{{ itemName }}</span>
              <span
                v-if="item.tooth_number"
                class="inline-flex items-center px-1.5 py-0.5 rounded bg-[var(--ui-bg-elevated)] text-caption font-medium text-default"
              >
                #{{ item.tooth_number }}
                <span
                  v-if="item.surfaces?.length"
                  class="ms-1 text-subtle font-normal"
                >
                  {{ item.surfaces.join(', ') }}
                </span>
              </span>
            </div>
            <span class="text-caption text-subtle shrink-0 tabular-nums">
              {{ t('budget.items.quantity') }}: {{ item.quantity }}
            </span>
          </div>

          <!-- Unit price -->
          <UFormField
            :label="t('budget.items.unitPrice')"
            :error="unitPriceError"
            required
          >
            <UInput
              v-model="form.unit_price"
              type="number"
              step="0.01"
              min="0"
              data-testid="budget-item-unit-price"
              required
            >
              <template #trailing>
                <span class="text-muted text-sm">{{ currencySymbol() }}</span>
              </template>
            </UInput>
          </UFormField>

          <!-- Line discount -->
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <UFormField :label="t('budget.discountType')">
              <USelect
                v-model="form.discount_type"
                :items="discountTypeOptions"
                data-testid="budget-item-discount-type"
              />
            </UFormField>

            <UFormField
              v-if="form.discount_type !== 'none'"
              :label="t('budget.discountValue')"
              :error="discountError"
            >
              <UInput
                v-model="form.discount_value"
                type="number"
                step="0.01"
                min="0"
                :max="form.discount_type === 'percentage' ? 100 : lineSubtotal"
                data-testid="budget-item-discount-value"
              >
                <template #trailing>
                  <span class="text-muted text-sm">
                    {{ form.discount_type === 'percentage' ? '%' : currencySymbol() }}
                  </span>
                </template>
              </UInput>
            </UFormField>
          </div>

          <!-- Notes -->
          <UFormField :label="t('budget.items.notes')">
            <UTextarea
              v-model="form.notes"
              :placeholder="t('budget.items.notesPlaceholder')"
              :rows="2"
              data-testid="budget-item-notes"
            />
          </UFormField>

          <!-- Live preview total -->
          <div class="flex justify-between items-center p-3 bg-surface-muted rounded-lg">
            <div>
              <span class="text-muted">{{ t('budget.items.lineTotal') }}</span>
              <p
                v-if="previewAmounts.discount > 0"
                class="text-caption text-success-accent tabular-nums"
              >
                -{{ formatMoney(previewAmounts.discount) }}
              </p>
            </div>
            <span
              class="text-h1 tnum text-default"
              data-testid="budget-item-preview-total"
            >
              {{ formatMoney(previewAmounts.total) }}
            </span>
          </div>
        </form>

        <template #footer>
          <div class="flex justify-end gap-3">
            <UButton
              variant="outline"
              color="neutral"
              @click="close"
            >
              {{ t('common.cancel') }}
            </UButton>
            <UButton
              color="primary"
              icon="i-lucide-check"
              data-testid="budget-item-save"
              :disabled="!item || hasValidationError || isSubmitting"
              :loading="isSubmitting"
              @click="handleSubmit"
            >
              {{ t('common.save') }}
            </UButton>
          </div>
        </template>
      </UCard>
    </template>
  </UModal>
</template>
