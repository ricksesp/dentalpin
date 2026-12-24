<script setup lang="ts">
// Staff review of what a patient wrote on the tablet. Nothing reaches the record
// until the ticked rows are applied: reception for contact data, the dentist for health.
import { errorDetail } from '~~/app/utils/error'

const props = defineProps<{ intakeId: string | null, scope: 'admin' | 'clinical' }>()
const open = defineModel<boolean>('open', { default: false })
// ``changed`` is true when something was written to the record (so the file should reload).
const emit = defineEmits<{ done: [info: { changed: boolean, scope: 'admin' | 'clinical' }] }>()

const { t } = useI18n()
const api = useApi()
const toast = useToast()
const base = '/api/v1/patient_intake/intakes'

type Row = { field: string, current: string, received: string, state: 'same' | 'new' | 'changed' | 'empty', conflict: boolean }
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const header = reactive({ patient: '', signedBy: '', signedAt: '', mode: 'full', representative: '' })
const rows = ref<Row[]>([])
const picked = reactive<Record<string, boolean>>({})

const CONTACT_FIELDS = ['first_name', 'last_name', 'date_of_birth', 'national_id', 'phone', 'email', 'profession', 'address'] as const
const fieldKey = (f: string) => ({ first_name: 'firstName', last_name: 'lastName', date_of_birth: 'dob', national_id: 'nationalId', phone: 'phone', email: 'email', profession: 'profession', address: 'address' }[f] ?? f)

function show(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'object') {
    const a = value as Record<string, string | null>
    return [a.street, [a.postal_code, a.city].filter(Boolean).join(' '), a.province].filter(Boolean).join(', ') || '—'
  }
  return String(value)
}

// The server explains in English; the clinic gets the reason in Spanish.
function friendly(e: unknown, fallback: string): string {
  const status = (e as { statusCode?: number })?.statusCode
  const detail = (errorDetail(e) ?? '').toLowerCase()
  if (status === 409) {
    if (detail.includes('already been reviewed') || detail.includes('already reviewed')) return t('patientIntake.review.errAlready')
    if (detail.includes('changed since signing')) return t('patientIntake.review.errChanged')
    if (detail.includes('already matches')) return t('patientIntake.review.errDuplicate')
    return t('patientIntake.review.errConflict')
  }
  if (status === 403) return t('patientIntake.review.errForbidden')
  return fallback
}

// Clinical state
interface Health {
  context?: Record<string, unknown>
  allergies?: Array<{ name: string, type?: string, reaction?: string }>
  medications?: Array<{ name: string }>
  diseases?: Array<{ name: string, type?: string, treatment?: string }>
  surgeries?: Array<{ procedure: string }>
  extras?: Record<string, unknown>
}
const health = ref<Health>({})
const current = ref<Record<string, string[]>>({})
const ctxPick = reactive<Record<string, boolean>>({})
const allergyPick = reactive<Record<number, { on: boolean, severity: string }>>({})
const medPick = reactive<Record<number, boolean>>({})
const diseasePick = reactive<Record<number, { on: boolean, controlled: boolean, critical: boolean }>>({})
const surgeryPick = reactive<Record<number, boolean>>({})

const contextEntries = computed(() => Object.entries(health.value.context ?? {}).filter(([, v]) => v !== null && v !== undefined && v !== '' && v !== 'unknown' && v !== 'prefer_not_to_answer'))
const extrasEntries = computed(() => Object.entries(health.value.extras ?? {}).filter(([k, v]) => k !== 'answered_no' && k !== 'not_answered' && v !== null && v !== undefined && v !== ''))
const extraList = (key: string) => (health.value.extras?.[key] as string[] | undefined) ?? []
const camel = (s: string) => s.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase())
const yesNo = (v: unknown) => v === true ? t('patientIntake.tablet.yes') : v === false ? t('patientIntake.tablet.no') : String(v)
const held = (list: string[] | undefined, name: string) => !!list?.some(x => x.trim().toLowerCase() === name.trim().toLowerCase())

interface AdminDetail {
  patient_name: string
  mode: string
  signed_at: string | null
  evidence?: { signer_name?: string | null }
  representative?: { name: string } | null
  contact?: Record<string, unknown> | null
  current?: Record<string, unknown>
}
interface ClinicalDetail {
  patient_name: string
  health?: Health | null
  current?: Record<string, string[]>
}

function loadAdmin(data: AdminDetail) {
  header.patient = data.patient_name
  header.signedBy = data.evidence?.signer_name ?? ''
  header.signedAt = data.signed_at ? new Date(data.signed_at).toLocaleString() : ''
  header.mode = data.mode
  header.representative = data.representative?.name ?? ''
  const received = data.contact ?? {}
  rows.value = CONTACT_FIELDS.flatMap((field) => {
    const value = received[field]
    if (value === undefined || value === null || value === '') {
      picked[field] = false
      return [{ field, current: show(data.current?.[field]), received: '—', state: 'empty', conflict: false } as Row]
    }
    const before = show(data.current?.[field])
    const after = show(value)
    const state = before === '—' ? 'new' : before === after ? 'same' : 'changed'
    // Identity data that would be overwritten is never ticked by default (a shorter
    // surname would silently drop the second one).
    const conflict = ['national_id', 'first_name', 'last_name'].includes(field) && state === 'changed'
    picked[field] = state !== 'same' && !conflict
    return [{ field, current: before, received: after, state, conflict } as Row]
  })
}

function loadClinical(data: ClinicalDetail) {
  header.patient = data.patient_name
  health.value = data.health ?? {}
  current.value = data.current ?? {}
  for (const [key] of contextEntries.value) ctxPick[key] = true
  health.value.allergies?.forEach((a, i) => {
    allergyPick[i] = { on: !held(current.value.allergies, a.name), severity: 'medium' }
  })
  health.value.medications?.forEach((m, i) => {
    medPick[i] = !held(current.value.medications, m.name)
  })
  health.value.diseases?.forEach((d, i) => {
    diseasePick[i] = { on: !held(current.value.diseases, d.name), controlled: true, critical: false }
  })
  health.value.surgeries?.forEach((s, i) => {
    surgeryPick[i] = !held(current.value.surgeries, s.procedure)
  })
}

async function load() {
  if (!props.intakeId) return
  loading.value = true
  error.value = ''
  rows.value = []
  try {
    if (props.scope === 'admin') {
      loadAdmin((await api.get<{ data: AdminDetail }>(`${base}/${props.intakeId}/admin`)).data)
    } else {
      loadClinical((await api.get<{ data: ClinicalDetail }>(`${base}/${props.intakeId}/clinical`)).data)
    }
  } catch (e) {
    error.value = friendly(e, t('patientIntake.review.applyFailed'))
  } finally {
    loading.value = false
  }
}
watch(() => [open.value, props.intakeId], () => {
  if (open.value) void load()
}, { immediate: true })

const anyPicked = computed(() => props.scope === 'admin'
  ? Object.entries(picked).some(([f, on]) => on && rows.value.some(r => r.field === f && r.state !== 'empty'))
  : Object.values(ctxPick).some(Boolean) || Object.values(allergyPick).some(a => a.on) || Object.values(medPick).some(Boolean)
    || Object.values(diseasePick).some(d => d.on) || Object.values(surgeryPick).some(Boolean))

function pick<T>(o: Record<number, T>, on: (v: T) => boolean) {
  return Object.entries(o).filter(([, v]) => on(v)).map(([i]) => Number(i))
}

async function apply() {
  if (!props.intakeId) return
  saving.value = true
  error.value = ''
  try {
    if (props.scope === 'admin') {
      await api.post(`${base}/${props.intakeId}/admin`, {
        fields: rows.value.filter(r => picked[r.field] && r.state !== 'empty').map(r => r.field), apply_choices: false
      })
    } else {
      await api.post(`${base}/${props.intakeId}/clinical`, {
        fields: Object.entries(ctxPick).filter(([, on]) => on).map(([k]) => k),
        allergies: Object.fromEntries(pick(allergyPick, v => v.on).map(i => [i, allergyPick[i]!.severity])),
        medications: pick(medPick, v => v),
        diseases: Object.fromEntries(pick(diseasePick, v => v.on).map(i => [i, { is_controlled: diseasePick[i]!.controlled, is_critical: diseasePick[i]!.critical }])),
        surgeries: pick(surgeryPick, v => v)
      })
    }
    toast.add({ title: anyPicked.value ? t('patientIntake.review.applied') : t('patientIntake.review.markedReviewed'), color: 'success' })
    open.value = false
    emit('done', { changed: anyPicked.value, scope: props.scope })
  } catch (e) {
    error.value = friendly(e, t('patientIntake.review.applyFailed'))
  } finally {
    saving.value = false
  }
}

async function discard() {
  if (!props.intakeId || !window.confirm(t('patientIntake.review.confirmDiscard'))) return
  try {
    await api.post(`${base}/${props.intakeId}/${props.scope === 'admin' ? 'discard' : 'discard-clinical'}`, {}, { errorToast: false })
    toast.add({ title: t('patientIntake.review.discarded'), color: 'neutral' })
    open.value = false
    emit('done', { changed: false, scope: props.scope })
  } catch (e) {
    error.value = friendly(e, t('patientIntake.review.discardFailed'))
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    :title="scope === 'admin' ? t('patientIntake.review.dataTitle') : t('patientIntake.review.healthTitle')"
    :description="header.patient"
    :ui="{ content: 'max-w-4xl' }"
  >
    <template #body>
      <p
        v-if="loading"
        class="text-muted"
      >
        {{ t('patientIntake.tablet.loading') }}
      </p>
      <p
        v-if="error"
        role="alert"
        class="text-error mb-3"
      >
        {{ error }}
      </p>

      <div
        v-if="scope === 'admin' && !loading"
        class="space-y-3"
      >
        <p
          v-if="header.signedBy"
          class="text-sm text-muted"
        >
          {{ t('patientIntake.review.signedAt', { date: header.signedAt, name: header.signedBy }) }}
          <span v-if="header.representative"> · {{ t('patientIntake.review.minor', { name: header.representative }) }}</span>
        </p>
        <table class="w-full text-sm">
          <thead>
            <tr class="text-left text-xs uppercase text-muted">
              <th class="py-2">
                {{ t('patientIntake.review.field') }}
              </th>
              <th>{{ t('patientIntake.review.current') }}</th>
              <th>{{ t('patientIntake.review.received') }}</th>
              <th />
              <th>{{ t('patientIntake.review.accept') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in rows"
              :key="row.field"
              class="border-t"
              :class="row.conflict ? 'bg-error/10' : row.state === 'same' || row.state === 'empty' ? 'text-muted' : ''"
            >
              <td class="py-2 font-medium">
                {{ t(`patientIntake.tablet.${fieldKey(row.field)}`) }}
              </td>
              <td>{{ row.current }}</td>
              <td :class="row.state === 'same' ? '' : 'font-semibold'">
                {{ row.received }}
              </td>
              <td>
                <UBadge
                  :color="row.conflict ? 'error' : row.state === 'changed' ? 'warning' : row.state === 'new' ? 'success' : 'neutral'"
                  variant="subtle"
                >
                  {{ row.state === 'same' ? t('patientIntake.review.same') : row.state === 'empty' ? t('patientIntake.review.empty') : row.state === 'new' ? t('patientIntake.review.newValue') : t('patientIntake.review.changes') }}
                </UBadge>
              </td>
              <td>
                <input
                  v-if="row.state !== 'same' && row.state !== 'empty'"
                  v-model="picked[row.field]"
                  type="checkbox"
                  class="size-5"
                  :aria-label="t('patientIntake.review.accept')"
                >
              </td>
            </tr>
          </tbody>
        </table>
        <p
          v-if="rows.some(r => r.conflict)"
          class="text-sm text-error"
        >
          {{ t('patientIntake.review.conflict') }}
        </p>
        <p class="text-xs text-muted">
          {{ t('patientIntake.review.blankNote') }}
        </p>
        <p
          v-if="!anyPicked"
          class="rounded border p-3 bg-elevated/50"
        >
          {{ t('patientIntake.review.nothingToApply') }}
        </p>
      </div>

      <div
        v-if="scope === 'clinical' && !loading"
        class="space-y-5 text-sm"
      >
        <section v-if="contextEntries.length">
          <h3 class="font-semibold mb-1">
            {{ t('patientIntake.review.context') }}
          </h3>
          <label
            v-for="[key, value] in contextEntries"
            :key="key"
            class="flex items-center gap-2 py-1"
          >
            <input
              v-model="ctxPick[key]"
              type="checkbox"
              class="size-5"
            >
            <span>{{ t(`patientIntake.ctx.${camel(key)}`) }}: <b>{{ yesNo(value) }}</b></span>
          </label>
        </section>
        <section v-if="health.allergies?.length">
          <h3 class="font-semibold mb-1">
            {{ t('patientIntake.review.allergies') }}
          </h3>
          <div
            v-for="(a, i) in health.allergies"
            :key="i"
            class="flex flex-wrap items-center gap-3 py-1"
          >
            <input
              v-model="allergyPick[i]!.on"
              type="checkbox"
              class="size-5"
            >
            <span class="font-medium">{{ a.name }}</span>
            <span
              v-if="held(current.allergies, a.name)"
              class="text-xs text-warning"
            >{{ t('patientIntake.review.alreadyHeld') }}</span>
            <USelect
              v-model="allergyPick[i]!.severity"
              :items="['low', 'medium', 'high', 'critical'].map(v => ({ label: t(`patientIntake.review.${v}`), value: v }))"
              size="sm"
            />
          </div>
        </section>
        <section v-if="health.diseases?.length">
          <h3 class="font-semibold mb-1">
            {{ t('patientIntake.review.diseases') }}
          </h3>
          <div
            v-for="(d, i) in health.diseases"
            :key="i"
            class="flex flex-wrap items-center gap-3 py-1"
          >
            <input
              v-model="diseasePick[i]!.on"
              type="checkbox"
              class="size-5"
            >
            <span class="font-medium">{{ d.name }}</span>
            <span
              v-if="d.treatment"
              class="text-muted"
            >({{ d.treatment }})</span>
            <span
              v-if="held(current.diseases, d.name)"
              class="text-xs text-warning"
            >{{ t('patientIntake.review.alreadyHeld') }}</span>
            <UCheckbox
              v-model="diseasePick[i]!.controlled"
              :label="t('patientIntake.review.controlled')"
            />
            <UCheckbox
              v-model="diseasePick[i]!.critical"
              :label="t('patientIntake.review.criticalDisease')"
            />
          </div>
        </section>
        <section v-if="health.medications?.length">
          <h3 class="font-semibold mb-1">
            {{ t('patientIntake.review.medications') }}
          </h3>
          <label
            v-for="(m, i) in health.medications"
            :key="i"
            class="flex items-center gap-2 py-1"
          >
            <input
              v-model="medPick[i]"
              type="checkbox"
              class="size-5"
            >
            <span>{{ m.name }}</span>
            <span
              v-if="held(current.medications, m.name)"
              class="text-xs text-warning"
            >{{ t('patientIntake.review.alreadyHeld') }}</span>
          </label>
        </section>
        <section v-if="health.surgeries?.length">
          <h3 class="font-semibold mb-1">
            {{ t('patientIntake.review.surgeries') }}
          </h3>
          <label
            v-for="(s, i) in health.surgeries"
            :key="i"
            class="flex items-center gap-2 py-1"
          >
            <input
              v-model="surgeryPick[i]"
              type="checkbox"
              class="size-5"
            >
            <span>{{ s.procedure }}</span>
          </label>
        </section>
        <section v-if="extraList('answered_no').length || extraList('not_answered').length">
          <p
            v-if="extraList('answered_no').length"
            class="text-muted"
          >
            <b>{{ t('patientIntake.review.answeredNo') }}:</b> {{ extraList('answered_no').join(', ') }}
          </p>
          <p
            v-if="extraList('not_answered').length"
            class="text-muted"
          >
            <b>{{ t('patientIntake.review.notAnswered') }}:</b> {{ extraList('not_answered').join(', ') }}
          </p>
        </section>
        <section v-if="extrasEntries.length">
          <h3 class="font-semibold mb-1">
            {{ t('patientIntake.review.extras') }}
          </h3>
          <p
            v-for="[key, value] in extrasEntries"
            :key="key"
            class="text-muted"
          >
            {{ t(`patientIntake.extras.${camel(key)}`) }}: {{ yesNo(value) }}
          </p>
        </section>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full justify-between gap-2">
        <UButton
          color="neutral"
          variant="outline"
          @click="discard"
        >
          {{ t('patientIntake.review.discard') }}
        </UButton>
        <UButton
          :disabled="loading"
          color="primary"
          variant="solid"
          :loading="saving"
          @click="apply"
        >
          {{ !anyPicked ? t('patientIntake.review.markReviewed') : scope === 'admin' ? t('patientIntake.review.apply') : t('patientIntake.review.applyHealth') }}
        </UButton>
      </div>
    </template>
  </UModal>
</template>
