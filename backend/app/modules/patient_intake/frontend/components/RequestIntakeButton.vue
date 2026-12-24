<script setup lang="ts">
// Slot entry in ``patient.summary.actions``: reception hands the tablet to the patient.
import { PERMISSIONS } from '~~/app/config/permissions'
import { errorMessage } from '~~/app/utils/error'

const props = defineProps<{
  ctx: { patient: { id: string, status?: string, date_of_birth?: string | null } }
}>()

const { t } = useI18n()
const api = useApi()
const toast = useToast()
const { can } = usePermissions()

const open = ref(false)
const loading = ref(false)
const forms = ref<Array<{ id: string, locale: string }> | null>(null)
const mode = ref<'full' | 'update'>('full')
const representative = reactive({ name: '', relationship: 'guardian' as 'guardian' | 'representative', checked: false })
const link = ref<{ id: string, url: string, qr_data_url: string, expires_at: string } | null>(null)

const { bump, afterReview } = usePatientIntakeRefresh(() => props.ctx?.patient?.id)

// Submissions that arrived since the link was issued (see ``startPolling``).
type Scope = 'admin' | 'clinical'
const received = ref<Array<{ id: string, scope: Scope }>>([])
const reviewOpen = ref(false)
const reviewTarget = ref<{ id: string, scope: Scope } | null>(null)
let timer: ReturnType<typeof setInterval> | null = null
let baseline = new Set<string>()

async function pendingRows(scope: Scope): Promise<Array<{ id: string }>> {
  const allowed = scope === 'admin' ? can(PERMISSIONS.patientIntake.reviewAdmin) : can(PERMISSIONS.patientIntake.reviewClinical)
  const id = props.ctx?.patient?.id
  if (!allowed || !id) return []
  try {
    return (await api.get<{ data: Array<{ id: string }> }>(`/api/v1/patient_intake/patients/${id}/pending/${scope}`, { errorToast: false })).data
  } catch {
    return []
  }
}

async function snapshot() {
  const keys = new Set<string>()
  for (const scope of ['admin', 'clinical'] as const) {
    for (const row of await pendingRows(scope)) keys.add(`${scope}:${row.id}`)
  }
  baseline = keys
}

function stopPolling() {
  if (timer) clearInterval(timer)
  timer = null
}

// Only while a link is valid: a few light requests every 5 s, paused in a hidden tab.
function startPolling(expiresAt: string) {
  stopPolling()
  const until = new Date(expiresAt).getTime() + 60_000
  timer = setInterval(async () => {
    if (Date.now() > until) return stopPolling()
    if (typeof document !== 'undefined' && document.hidden) return
    const found: Array<{ id: string, scope: Scope }> = []
    for (const scope of ['admin', 'clinical'] as const) {
      for (const row of await pendingRows(scope)) {
        if (!baseline.has(`${scope}:${row.id}`)) found.push({ id: row.id, scope })
      }
    }
    if (!found.length) return
    stopPolling()
    link.value = null
    received.value = found
    bump()
    toast.add({
      title: t('patientIntake.request.receivedTitle'),
      description: t('patientIntake.request.receivedBody'),
      color: 'success',
      duration: 20000,
      actions: [{ label: t('patientIntake.page.review'), onClick: () => openReview(found[0]!) }]
    })
  }, 5000)
}

function openReview(target: { id: string, scope: Scope }) {
  reviewTarget.value = target
  reviewOpen.value = true
}

async function reviewed(info: { changed: boolean, scope: Scope }) {
  received.value = received.value.filter(r => !(r.scope === info.scope && r.id === reviewTarget.value?.id))
  await afterReview(info)
}

onBeforeUnmount(stopPolling)
watch(() => props.ctx?.patient?.id, () => {
  stopPolling()
  received.value = []
})

const archived = computed(() => props.ctx?.patient?.status === 'archived')
const isMinor = computed(() => {
  const dob = props.ctx?.patient?.date_of_birth
  if (!dob) return false
  const birth = new Date(dob)
  const now = new Date()
  let years = now.getFullYear() - birth.getFullYear()
  if (now.getMonth() < birth.getMonth() || (now.getMonth() === birth.getMonth() && now.getDate() < birth.getDate())) years--
  return years < 18
})
const hasSpanishForm = computed(() => !!forms.value?.some(form => form.locale === 'es'))
const canGenerate = computed(() => hasSpanishForm.value && !loading.value && (!isMinor.value || (representative.name.trim() && representative.checked)))
const expiresAt = computed(() => link.value ? new Date(link.value.expires_at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : '')

async function openModal() {
  // Reopening shows the state of the current link: waiting, or data received.
  if (link.value && new Date(link.value.expires_at).getTime() < Date.now() && !received.value.length) link.value = null
  if (link.value || received.value.length) {
    open.value = true
    return
  }
  link.value = null
  mode.value = 'full'
  representative.name = ''
  representative.checked = false
  open.value = true
  try {
    forms.value = (await api.get<{ data: Array<{ id: string, locale: string }> }>('/api/v1/patient_intake/forms')).data
    if (!forms.value.some(form => form.locale === 'es')) await loadSuggestion()
  } catch (e) {
    forms.value = []
    toast.add({ title: errorMessage(e, t('patientIntake.review.applyFailed')), color: 'error' })
  }
}

const identity = reactive({ controller: '', contact: '', dpo: '' })

async function loadSuggestion() {
  if (!can(PERMISSIONS.patientIntake.configure)) return
  try {
    const result = await api.get<{ data: typeof identity }>('/api/v1/patient_intake/forms/default-suggestion')
    Object.assign(identity, result.data)
  } catch {
    // The administrator can type the lines by hand.
  }
}

async function publishDefault() {
  loading.value = true
  try {
    await api.post('/api/v1/patient_intake/forms/default', { locale: 'es', ...identity })
    forms.value = (await api.get<{ data: Array<{ id: string, locale: string }> }>('/api/v1/patient_intake/forms')).data
  } finally {
    loading.value = false
  }
}

async function generate() {
  loading.value = true
  try {
    received.value = []
    await snapshot()
    const result = await api.post<{ data: NonNullable<typeof link.value> }>('/api/v1/patient_intake/intakes/request', {
      patient_id: props.ctx.patient.id,
      locale: 'es',
      mode: mode.value,
      verified_representative: isMinor.value ? { name: representative.name.trim(), relationship: representative.relationship } : null
    })
    link.value = result.data
    startPolling(result.data.expires_at)
  } finally {
    loading.value = false
  }
}

async function copy() {
  if (!link.value) return
  try {
    await navigator.clipboard.writeText(link.value.url)
    toast.add({ title: t('patientIntake.request.copied'), color: 'success' })
  } catch {
    // The link stays visible in the field.
  }
}
</script>

<template>
  <div v-if="ctx?.patient?.id && !archived">
    <UButton
      icon="i-lucide-tablet"
      color="neutral"
      variant="soft"
      size="sm"
      block
      @click="openModal"
    >
      {{ t('patientIntake.request.button') }}
    </UButton>
    <div
      v-if="received.length"
      class="mt-2 rounded-lg border border-success/40 bg-success/10 p-2 space-y-1.5"
      role="status"
    >
      <p class="text-sm font-semibold">
        {{ t('patientIntake.request.receivedTitle') }}
      </p>
      <UButton
        v-for="row in received"
        :key="`${row.scope}-${row.id}`"
        size="xs"
        color="primary"
        variant="solid"
        block
        @click="openReview(row)"
      >
        {{ row.scope === 'admin' ? t('patientIntake.request.reviewData') : t('patientIntake.request.reviewHealth') }}
      </UButton>
    </div>
    <IntakeReviewModal
      v-model:open="reviewOpen"
      :intake-id="reviewTarget?.id ?? null"
      :scope="reviewTarget?.scope ?? 'admin'"
      @done="reviewed"
    />
    <UModal
      v-model:open="open"
      :title="t('patientIntake.request.title')"
      :description="t('patientIntake.request.intro')"
    >
      <template #body>
        <div
          v-if="forms !== null && !hasSpanishForm"
          class="space-y-3"
        >
          <p>{{ t('patientIntake.request.noForm') }}</p>
          <template v-if="can(PERMISSIONS.patientIntake.configure)">
            <p class="text-sm text-muted">
              {{ t('patientIntake.request.identityHint') }}
            </p>
            <UFormField :label="t('patientIntake.request.controller')">
              <UTextarea
                v-model="identity.controller"
                :rows="2"
                class="w-full"
              />
            </UFormField>
            <UFormField :label="t('patientIntake.request.contact')">
              <UInput
                v-model="identity.contact"
                class="w-full"
              />
            </UFormField>
            <UFormField :label="t('patientIntake.request.dpo')">
              <UInput
                v-model="identity.dpo"
                class="w-full"
              />
            </UFormField>
            <UButton
              color="primary"
              variant="solid"
              :loading="loading"
              :disabled="!identity.controller.trim()"
              @click="publishDefault"
            >
              {{ t('patientIntake.request.publishDefault') }}
            </UButton>
          </template>
          <p
            v-else
            class="text-sm text-muted"
          >
            {{ t('patientIntake.request.askAdmin') }}
          </p>
        </div>
        <div
          v-else-if="received.length"
          class="space-y-3 text-center"
        >
          <UIcon
            name="i-lucide-circle-check"
            class="size-12 text-success mx-auto"
          />
          <p class="text-lg font-semibold">
            {{ t('patientIntake.request.receivedTitle') }}
          </p>
          <p class="text-sm text-muted">
            {{ t('patientIntake.request.receivedBody') }}
          </p>
          <div class="flex flex-col gap-2">
            <UButton
              v-for="row in received"
              :key="`m-${row.scope}-${row.id}`"
              color="primary"
              variant="solid"
              @click="open = false; openReview(row)"
            >
              {{ row.scope === 'admin' ? t('patientIntake.request.reviewData') : t('patientIntake.request.reviewHealth') }}
            </UButton>
          </div>
        </div>
        <div
          v-else-if="link"
          class="space-y-3 text-center"
        >
          <img
            :src="link.qr_data_url"
            alt=""
            class="mx-auto size-56"
          >
          <p class="text-sm">
            {{ t('patientIntake.request.scan', { time: expiresAt }) }}
          </p>
          <p class="text-xs text-muted">
            {{ t('patientIntake.request.waiting') }}
          </p>
          <UInput
            :model-value="link.url"
            readonly
            class="w-full"
          />
          <UButton
            variant="outline"
            @click="copy"
          >
            {{ t('patientIntake.request.copy') }}
          </UButton>
        </div>
        <div
          v-else
          class="space-y-4"
        >
          <UFormField :label="t('patientIntake.request.mode')">
            <USelect
              v-model="mode"
              :items="[
                { label: t('patientIntake.request.modeFull'), value: 'full' },
                { label: t('patientIntake.request.modeUpdate'), value: 'update' }
              ]"
              class="w-full"
            />
          </UFormField>
          <div
            v-if="isMinor"
            class="space-y-3 rounded-lg border p-3"
          >
            <p class="font-semibold">
              {{ t('patientIntake.request.minorTitle') }}
            </p>
            <UFormField :label="t('patientIntake.request.repName')">
              <UInput
                v-model="representative.name"
                class="w-full"
              />
            </UFormField>
            <UFormField :label="t('patientIntake.request.repRelationship')">
              <USelect
                v-model="representative.relationship"
                :items="[
                  { label: t('patientIntake.tablet.guardian'), value: 'guardian' },
                  { label: t('patientIntake.tablet.representative'), value: 'representative' }
                ]"
                class="w-full"
              />
            </UFormField>
            <UCheckbox
              v-model="representative.checked"
              :label="t('patientIntake.request.repChecked')"
            />
          </div>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton
            color="neutral"
            variant="outline"
            @click="open = false"
          >
            {{ t('patientIntake.request.close') }}
          </UButton>
          <UButton
            v-if="hasSpanishForm && !link && !received.length"
            color="primary"
            variant="solid"
            :disabled="!canGenerate"
            :loading="loading"
            @click="generate"
          >
            {{ t('patientIntake.request.generate') }}
          </UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
