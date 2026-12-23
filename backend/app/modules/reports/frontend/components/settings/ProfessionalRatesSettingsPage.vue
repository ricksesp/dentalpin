<script setup lang="ts">
import { PERMISSIONS } from '~~/app/config/permissions'
import type { ApiResponse } from '~~/app/types'
import { intlLocale } from '~~/app/utils/intlLocale'
import { clinicNow, parseDateOnly, toISODate } from '~~/app/utils/wallClock'

interface Rate {
  id: string
  percent: string
  effective_from: string
}

interface Professional {
  professional_id: string
  professional_name: string
  can_add: boolean
  rates: Rate[]
}

const endpoint = '/api/v1/reports/payments/production-by-professional/rates'

const { t, locale } = useI18n()
const api = useApi()
const { currentClinic } = useClinic()
const { can } = usePermissions()

const permitted = computed(() => can(PERMISSIONS.reports.productionRead))
const canManage = computed(() => can(PERMISSIONS.reports.productionManage))
const today = computed(() => toISODate(clinicNow(currentClinic.value?.timezone)))

const professionals = shallowRef<Professional[]>()
const selectedId = ref('')
const selected = computed(() => professionals.value?.find(person => person.professional_id === selectedId.value))
const editor = ref<'new' | Rate>()
const effectiveFrom = ref(today.value)
const percent = ref('')
const busy = ref(false)
const error = ref<'changeError' | 'duplicateRate'>()

function currentRate(person: Professional): Rate | undefined {
  return person.rates.find(rate => rate.effective_from <= today.value)
}

function rateStatus(person: Professional, rate: Rate): 'active' | 'scheduled' | 'past' {
  if (rate.effective_from > today.value) return 'scheduled'
  if (currentRate(person)?.id === rate.id) return 'active'
  return 'past'
}

function formatDay(value: string): string {
  return parseDateOnly(value).toLocaleDateString(intlLocale(locale.value), { dateStyle: 'medium' })
}

function formatPercent(value: string): string {
  return new Intl.NumberFormat(intlLocale(locale.value), { style: 'percent', maximumFractionDigits: 2 })
    .format(Number(value) / 100)
}

function selectProfessional(professionalId: string) {
  selectedId.value = professionalId
  editor.value = undefined
  error.value = undefined
}

function openEditor(rate: 'new' | Rate, professionalId?: string) {
  if (!canManage.value) return
  if (professionalId && professionalId !== selectedId.value) {
    selectedId.value = professionalId
  }
  editor.value = rate
  effectiveFrom.value = rate === 'new' ? today.value : rate.effective_from
  percent.value = rate === 'new' ? '' : rate.percent
  error.value = undefined
}

async function run(action: () => Promise<void>) {
  busy.value = true
  error.value = undefined
  try {
    await action()
  } catch (reason) {
    error.value = (reason as { statusCode?: number } | null)?.statusCode === 409 ? 'duplicateRate' : 'changeError'
  } finally {
    busy.value = false
  }
}

async function load() {
  if (!permitted.value) return
  const { data } = await api.get<ApiResponse<Professional[]>>(endpoint, { errorToast: false })
  professionals.value = data
  if (!data.some(person => person.professional_id === selectedId.value)) {
    selectedId.value = data.find(person => person.rates.length > 0)?.professional_id ?? data[0]?.professional_id ?? ''
  }
}

async function save() {
  const rate = editor.value
  if (!rate || busy.value || !canManage.value) return
  await run(async () => {
    const body = { percent: String(percent.value) }
    if (rate === 'new') {
      await api.post(endpoint, {
        ...body,
        professional_id: selectedId.value,
        effective_from: effectiveFrom.value
      }, { errorToast: false })
    } else {
      await api.patch(`${endpoint}/${rate.id}`, body, { errorToast: false })
    }
    editor.value = undefined
    professionals.value = undefined
    await load()
  })
}

onMounted(() => {
  if (permitted.value) void run(load)
})
</script>

<template>
  <div class="professional-rates-settings space-y-6">
    <UAlert
      v-if="!permitted"
      color="warning"
      variant="subtle"
      :title="t('common.forbidden')"
    />

    <template v-else>
      <UAlert
        v-if="error"
        color="error"
        variant="subtle"
        :title="t(`productionReport.${error}`)"
      />

      <div
        v-if="busy && !professionals"
        class="space-y-3"
      >
        <USkeleton class="h-32 w-full" />
        <USkeleton class="h-40 w-full" />
      </div>

      <UButton
        v-if="error && !professionals"
        variant="outline"
        @click="run(load)"
      >
        {{ t('productionReport.retry') }}
      </UButton>

      <EmptyState
        v-else-if="professionals && !professionals.length"
        icon="i-lucide-users"
        :title="t('productionReport.noProfessionals')"
      />

      <template v-else-if="professionals">
        <section class="overflow-hidden rounded-lg border border-default bg-surface">
          <table class="rates-summary-table w-full text-start text-sm">
            <thead>
              <tr class="bg-elevated text-xs text-muted">
                <th scope="col">
                  {{ t('productionReport.professional') }}
                </th>
                <th
                  scope="col"
                  class="text-end"
                >
                  {{ t('productionReport.currentRate') }}
                </th>
                <th scope="col">
                  {{ t('productionReport.activeSince') }}
                </th>
                <th
                  scope="col"
                  class="text-end"
                >
                  {{ t('productionReport.changesCount') }}
                </th>
                <th
                  scope="col"
                  class="text-end"
                >
                  <span class="sr-only">{{ t('common.actions') }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="person in professionals"
                :key="person.professional_id"
                class="border-t border-default transition-colors"
                :class="selectedId === person.professional_id ? 'bg-elevated/60' : ''"
                :data-professional-id="person.professional_id"
              >
                <td class="font-medium text-default">
                  <span class="rates-cell-label">{{ t('productionReport.professional') }}</span>
                  {{ person.professional_name }}
                </td>
                <td class="text-end">
                  <span class="rates-cell-label">{{ t('productionReport.currentRate') }}</span>
                  <span
                    v-if="currentRate(person)"
                    class="tnum font-semibold text-default"
                  >
                    {{ formatPercent(currentRate(person)!.percent) }}
                  </span>
                  <UBadge
                    v-else
                    color="warning"
                    variant="subtle"
                    size="sm"
                  >
                    {{ t('productionReport.rateNotSet') }}
                  </UBadge>
                </td>
                <td>
                  <span class="rates-cell-label">{{ t('productionReport.activeSince') }}</span>
                  <time
                    v-if="currentRate(person)"
                    :datetime="currentRate(person)!.effective_from"
                  >
                    {{ formatDay(currentRate(person)!.effective_from) }}
                  </time>
                  <span
                    v-else
                    class="text-muted"
                  >—</span>
                </td>
                <td class="tnum text-end">
                  <span class="rates-cell-label">{{ t('productionReport.changesCount') }}</span>
                  {{ person.rates.length }}
                </td>
                <td class="text-end">
                  <div class="flex flex-wrap items-center justify-start gap-2 sm:justify-end">
                    <UButton
                      :color="selectedId === person.professional_id ? 'primary' : 'neutral'"
                      :variant="selectedId === person.professional_id ? 'soft' : 'ghost'"
                      size="xs"
                      icon="i-lucide-history"
                      :disabled="busy"
                      @click="selectProfessional(person.professional_id)"
                    >
                      {{ t('productionReport.viewHistory') }}
                    </UButton>
                    <UButton
                      v-if="canManage && person.can_add"
                      color="neutral"
                      variant="outline"
                      size="xs"
                      icon="i-lucide-plus"
                      :disabled="busy"
                      @click="openEditor('new', person.professional_id)"
                    >
                      {{ t('productionReport.addRate') }}
                    </UButton>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </section>

        <section
          v-if="selected"
          class="space-y-4 rounded-lg border border-default bg-surface p-4 md:p-5"
          data-testid="professional-rate-history"
        >
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="space-y-1">
              <h2 class="text-h3 font-semibold text-default">
                {{ t('productionReport.rateHistory') }} · {{ selected.professional_name }}
              </h2>
              <p
                v-if="canManage"
                class="text-sm text-muted"
              >
                {{ t('productionReport.correctOnlyTyposHint') }}
              </p>
            </div>
            <UButton
              v-if="canManage && selected.can_add && !editor"
              icon="i-lucide-plus"
              size="sm"
              :disabled="busy"
              @click="openEditor('new')"
            >
              {{ t('productionReport.addRate') }}
            </UButton>
          </div>

          <form
            v-if="canManage && editor"
            class="space-y-3 rounded-md border border-default bg-elevated p-4"
            @submit.prevent="save"
          >
            <h3 class="font-medium text-default">
              {{ t(editor === 'new' ? 'productionReport.addRate' : 'productionReport.correctRate') }}
            </h3>
            <UAlert
              v-if="editor !== 'new'"
              color="warning"
              variant="subtle"
              :title="t('productionReport.correctRateWarning', { date: formatDay(effectiveFrom) })"
            />
            <div class="grid gap-3 sm:grid-cols-2">
              <UFormField
                v-if="editor === 'new'"
                :label="t('productionReport.effectiveFrom')"
              >
                <UInput
                  v-model="effectiveFrom"
                  type="date"
                  required
                  :disabled="busy"
                  class="w-full"
                />
              </UFormField>
              <UFormField
                v-else
                :label="t('productionReport.effectiveFrom')"
              >
                <p class="py-2 text-sm text-default">
                  <time :datetime="effectiveFrom">{{ formatDay(effectiveFrom) }}</time>
                </p>
              </UFormField>
              <UFormField :label="t('productionReport.percent')">
                <UInput
                  v-model="percent"
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
                  required
                  :disabled="busy"
                  class="w-full"
                />
              </UFormField>
            </div>
            <div class="flex flex-wrap gap-2">
              <UButton
                type="submit"
                :loading="busy"
              >
                {{ t('common.save') }}
              </UButton>
              <UButton
                color="neutral"
                variant="outline"
                :disabled="busy"
                @click="editor = undefined"
              >
                {{ t('common.cancel') }}
              </UButton>
            </div>
          </form>

          <p
            v-if="!selected.rates.length"
            class="text-sm text-muted"
          >
            {{ t('productionReport.noRates') }}
          </p>

          <table
            v-else
            class="w-full text-start text-sm"
          >
            <thead>
              <tr class="bg-elevated text-xs text-muted">
                <th
                  scope="col"
                  class="p-2.5 text-start"
                >
                  {{ t('productionReport.effectiveFrom') }}
                </th>
                <th
                  scope="col"
                  class="p-2.5 text-start"
                >
                  {{ t('productionReport.percent') }}
                </th>
                <th
                  v-if="canManage"
                  scope="col"
                  class="p-2.5 text-end"
                >
                  <span class="sr-only">{{ t('common.edit') }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="rate in selected.rates"
                :key="rate.id"
                class="border-t border-default"
              >
                <td class="p-2.5">
                  <div class="flex flex-wrap items-center gap-2">
                    <time :datetime="rate.effective_from">{{ formatDay(rate.effective_from) }}</time>
                    <UBadge
                      v-if="rateStatus(selected, rate) === 'active'"
                      color="success"
                      variant="subtle"
                      size="xs"
                    >
                      {{ t('productionReport.activeRateBadge') }}
                    </UBadge>
                    <UBadge
                      v-else-if="rateStatus(selected, rate) === 'scheduled'"
                      color="info"
                      variant="subtle"
                      size="xs"
                    >
                      {{ t('productionReport.scheduledRateBadge') }}
                    </UBadge>
                  </div>
                </td>
                <td class="tnum p-2.5 font-medium">
                  {{ formatPercent(rate.percent) }}
                </td>
                <td
                  v-if="canManage"
                  class="p-2.5 text-end"
                >
                  <UButton
                    color="neutral"
                    variant="ghost"
                    size="xs"
                    :disabled="busy"
                    @click="openEditor(rate)"
                  >
                    {{ t('productionReport.correctRate') }}
                  </UButton>
                </td>
              </tr>
            </tbody>
          </table>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.rates-summary-table th,
.rates-summary-table td {
  padding: 0.75rem 0.875rem;
  overflow-wrap: anywhere;
}

.rates-summary-table th:not(.text-end) {
  text-align: start;
}

.rates-cell-label {
  display: none;
}

@media screen and (max-width: 639px) {
  .rates-summary-table,
  .rates-summary-table tbody {
    display: block;
  }

  .rates-summary-table thead {
    position: absolute;
    clip-path: inset(50%);
    width: 1px;
    height: 1px;
    overflow: hidden;
  }

  .rates-summary-table tbody tr {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.5rem 0.75rem;
    padding: 0.875rem;
  }

  .rates-summary-table td {
    padding: 0;
    text-align: start;
  }

  .rates-summary-table td:first-child,
  .rates-summary-table td:last-child {
    grid-column: 1 / -1;
  }

  .rates-cell-label {
    display: block;
    font-size: 0.75rem;
    font-weight: 400;
    color: var(--ui-text-muted);
  }
}
</style>
