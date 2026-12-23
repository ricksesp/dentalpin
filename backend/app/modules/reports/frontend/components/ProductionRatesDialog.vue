<script setup lang="ts">
import { PERMISSIONS } from '~~/app/config/permissions'
import type { ApiResponse } from '~~/app/types'
import { intlLocale } from '~~/app/utils/intlLocale'
import { parseDateOnly } from '~~/app/utils/wallClock'

const props = defineProps<{ endpoint: string, today: string }>()
const emit = defineEmits<{ changed: [] }>()
const open = defineModel<boolean>('open', { required: true })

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

const { t, locale } = useI18n()
const api = useApi()
const { can } = usePermissions()
const canManage = computed(() => can(PERMISSIONS.reports.productionManage))
const professionals = shallowRef<Professional[]>()
const selectedId = ref('')
const selected = computed(() => professionals.value?.find(person => person.professional_id === selectedId.value))
const editor = ref<'new' | Rate>()
const effectiveFrom = ref(props.today)
const percent = ref('')
const busy = ref(false)
const error = ref<'changeError' | 'duplicateRate'>()

const options = computed(() => (professionals.value ?? []).map(person => ({
  label: person.professional_name,
  value: person.professional_id
})))

function edit(rate: 'new' | Rate) {
  if (!canManage.value) return
  editor.value = rate
  effectiveFrom.value = rate === 'new' ? props.today : rate.effective_from
  percent.value = rate === 'new' ? '' : rate.percent
  error.value = undefined
}

function formatDay(value: string) {
  return parseDateOnly(value).toLocaleDateString(intlLocale(locale.value), { dateStyle: 'medium' })
}

function formatPercent(value: string) {
  return new Intl.NumberFormat(intlLocale(locale.value), { style: 'percent', maximumFractionDigits: 2 })
    .format(Number(value) / 100)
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
  const { data } = await api.get<ApiResponse<Professional[]>>(props.endpoint, { errorToast: false })
  professionals.value = data
  if (!data.some(person => person.professional_id === selectedId.value)) {
    selectedId.value = data[0]?.professional_id ?? ''
  }
}

async function save() {
  const rate = editor.value
  if (!rate || busy.value || !canManage.value) return
  await run(async () => {
    const body = { percent: String(percent.value) }
    if (rate === 'new') {
      await api.post(props.endpoint, {
        ...body, professional_id: selectedId.value, effective_from: effectiveFrom.value
      }, { errorToast: false })
    } else {
      await api.patch(`${props.endpoint}/${rate.id}`, body, { errorToast: false })
    }
    editor.value = undefined
    emit('changed')
    professionals.value = undefined
    await load()
  })
}

onMounted(() => run(load))
</script>

<template>
  <UModal
    v-model:open="open"
    :title="t('productionReport.rates')"
    :dismissible="!busy"
    :close="!busy"
  >
    <template #body>
      <div class="space-y-4">
        <UAlert
          v-if="error"
          color="error"
          :title="t(`productionReport.${error}`)"
        />
        <USkeleton
          v-if="busy && !professionals"
          class="h-24"
        />
        <UButton
          v-if="error && !professionals"
          variant="outline"
          @click="run(load)"
        >
          {{ t('productionReport.retry') }}
        </UButton>
        <UFormField
          v-if="options.length"
          :label="t('productionReport.professional')"
        >
          <USelect
            v-model="selectedId"
            :items="options"
            :disabled="busy"
            class="w-full"
            @update:model-value="editor = undefined; error = undefined"
          />
        </UFormField>
        <p
          v-else-if="professionals"
          class="text-sm text-muted"
        >
          {{ t('productionReport.noProfessionals') }}
        </p>

        <template v-if="selected">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h3 class="font-medium">
              {{ t('productionReport.rateHistory') }}
            </h3>
            <UButton
              v-if="canManage && selected.can_add && !editor"
              icon="i-lucide-plus"
              :disabled="busy"
              @click="edit('new')"
            >
              {{ t('productionReport.addRate') }}
            </UButton>
          </div>
          <p
            v-if="!selected.rates.length"
            class="text-sm text-muted"
          >
            {{ t('productionReport.noRates') }}
          </p>
          <table
            v-else
            class="w-full text-sm"
          >
            <thead class="bg-elevated text-start text-muted">
              <tr>
                <th
                  scope="col"
                  class="p-2 text-start"
                >
                  {{ t('productionReport.effectiveFrom') }}
                </th>
                <th
                  scope="col"
                  class="p-2 text-start"
                >
                  {{ t('productionReport.percent') }}
                </th>
                <th
                  v-if="canManage"
                  scope="col"
                  class="p-2"
                >
                  <span class="sr-only">{{ t('common.edit') }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="rate in selected.rates"
                :key="rate.id"
                class="border-b border-default"
              >
                <td class="p-2">
                  <time :datetime="rate.effective_from">{{ formatDay(rate.effective_from) }}</time>
                </td>
                <td class="p-2">
                  {{ formatPercent(rate.percent) }}
                </td>
                <td
                  v-if="canManage"
                  class="p-2 text-end"
                >
                  <UButton
                    color="neutral"
                    variant="ghost"
                    size="xs"
                    :disabled="busy"
                    @click="edit(rate)"
                  >
                    {{ t('productionReport.correctRate') }}
                  </UButton>
                </td>
              </tr>
            </tbody>
          </table>
          <form
            v-if="canManage && editor"
            class="space-y-3 rounded-md border border-default bg-elevated p-3"
            @submit.prevent="save"
          >
            <h3 class="font-medium">
              {{ t(editor === 'new' ? 'productionReport.addRate' : 'productionReport.correctRate') }}
            </h3>
            <UAlert
              v-if="editor !== 'new'"
              color="warning"
              variant="subtle"
              :title="t('productionReport.correctRateWarning', { date: formatDay(effectiveFrom) })"
            />
            <UFormField
              v-else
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
            <div class="flex gap-2">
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
        </template>
      </div>
    </template>
  </UModal>
</template>
