<script setup lang="ts">
import SignatureCanvas from '~~/app/components/shared/SignatureCanvas.vue'
import {
  ALLERGY_KINDS,
  DISEASE_GROUPS,
  buildHealth,
  emptyQuestionnaire,
  type ItemAnswer
} from '../../../utils/questionnaire'

definePageMeta({ layout: 'public', publicChrome: false })
useHead({ meta: [{ name: 'referrer', content: 'no-referrer' }] })
const { t, locale, loadLocaleMessages } = useI18n()
const config = useRuntimeConfig()
const endpoint = `${config.public.apiBaseUrl}/api/v1/patient_intake/public/intakes/current`

interface Prefill {
  first_name?: string | null
  last_name?: string | null
  date_of_birth?: string | null
  phone?: string | null
  email?: string | null
  national_id?: string | null
  national_id_type?: string | null
  profession?: string | null
  address?: { street?: string | null, postal_code?: string | null, city?: string | null, province?: string | null } | null
}
interface PublicIntake {
  clinic: string
  logo?: string | null
  mode: 'full' | 'update'
  locale: string
  intro: string
  privacy_notice: string
  prefill: Prefill
  representative: { name: string, relationship: 'guardian' | 'representative' } | null
  expires_at: string
}

const token = ref('')
const view = ref<PublicIntake | null>(null)
const error = ref(false)
const submitFailed = ref(false)
const minorBlocked = ref(false)
const busy = ref(false)
const done = ref(false)
const step = ref(0)
const ack = ref(false)
const STEPS = ['welcome', 'personal', 'diseases', 'meds', 'allergies', 'habits', 'sign'] as const

const contact = reactive({
  first_name: '', last_name: '', date_of_birth: '', national_id: '', national_id_type: 'dni',
  profession: '', phone: '', email: '', street: '', postal_code: '', city: '', province: ''
})
const q = reactive(emptyQuestionnaire())
const signer = ref('')
const signature = ref<string | null>(null)
const canvas = ref<InstanceType<typeof SignatureCanvas> | null>(null)
let generation = 0

const original = computed(() => view.value?.prefill ?? {})
function changed(field: keyof typeof contact, before: string | null | undefined) {
  return view.value?.mode === 'update' && !!before && contact[field] !== before
}
const age = computed(() => {
  if (!contact.date_of_birth) return null
  const dob = new Date(contact.date_of_birth)
  const now = new Date()
  let years = now.getFullYear() - dob.getFullYear()
  if (now.getMonth() < dob.getMonth() || (now.getMonth() === dob.getMonth() && now.getDate() < dob.getDate())) years--
  return years
})
const showWomen = computed(() => age.value === null || age.value >= 12)

function load(prefill: Prefill) {
  Object.assign(contact, {
    first_name: prefill.first_name ?? '', last_name: prefill.last_name ?? '',
    date_of_birth: prefill.date_of_birth ?? '', national_id: prefill.national_id ?? '',
    national_id_type: prefill.national_id_type ?? 'dni', profession: prefill.profession ?? '',
    phone: prefill.phone ?? '', email: prefill.email ?? '',
    street: prefill.address?.street ?? '', postal_code: prefill.address?.postal_code ?? '',
    city: prefill.address?.city ?? '', province: prefill.address?.province ?? ''
  })
}

async function applyLanguage(lang?: string) {
  if (!lang || lang === locale.value) return
  try {
    await loadLocaleMessages(lang as never)
    locale.value = lang as never
  } catch {
    // keep the tablet's own language
  }
}

async function start() {
  const current = ++generation
  token.value = window.location.hash.slice(1)
  view.value = null
  error.value = false
  done.value = false
  step.value = 0
  if (!token.value) {
    error.value = true
    return
  }
  try {
    const result = await $fetch<{ data: PublicIntake }>(endpoint, { credentials: 'omit', headers: { Authorization: `Bearer ${token.value}` } })
    if (current !== generation) return
    await applyLanguage(result.data.locale)
    if (current !== generation) return
    view.value = result.data
    load(result.data.prefill)
    signer.value = result.data.representative?.name ?? ''
  } catch {
    if (current === generation) error.value = true
  }
}
function onHash() {
  if (window.location.hash.slice(1) !== token.value) void start()
}
onMounted(() => {
  window.addEventListener('hashchange', onHash)
  void start()
})
onUnmounted(() => {
  generation++
  window.removeEventListener('hashchange', onHash)
})

watch(() => [contact.first_name, contact.last_name], () => {
  if (view.value && !view.value.representative) signer.value = `${contact.first_name} ${contact.last_name}`.trim()
})

const stepName = computed(() => STEPS[step.value])
const canNext = computed(() => {
  if (stepName.value === 'welcome') return ack.value
  if (stepName.value === 'personal') return !!contact.first_name.trim() && !!contact.last_name.trim()
  if (stepName.value === 'sign') return !!signature.value && !!signer.value.trim() && !busy.value
  return true
})
const yesCount = computed(() => Object.values(q.diseases).filter(a => a.value === true).length)
const allergyCount = computed(() => ALLERGY_KINDS.filter(k => q.allergies[k].value === true).length)

function label(key: string) {
  if (key.startsWith('allergy.')) return t(`patientIntake.${key}`)
  if (['surgery', 'anesthesia', 'smoker'].includes(key)) return t(`patientIntake.review.q.${key}`)
  return t(`patientIntake.items.${key}`)
}
function next() {
  if (step.value < STEPS.length - 1) {
    step.value++
    window.scrollTo(0, 0)
  } else void submit()
}
function back() {
  if (step.value > 0) {
    step.value--
    window.scrollTo(0, 0)
  }
}

function contactPayload() {
  const out: Record<string, unknown> = {
    first_name: contact.first_name.trim(), last_name: contact.last_name.trim()
  }
  const text = (key: string, value: string) => {
    if (value.trim()) out[key] = value.trim()
  }
  text('phone', contact.phone)
  text('email', contact.email)
  text('profession', contact.profession)
  text('national_id', contact.national_id)
  if (contact.national_id.trim()) out.national_id_type = contact.national_id_type
  if (contact.date_of_birth) out.date_of_birth = contact.date_of_birth
  const address = { street: contact.street.trim(), postal_code: contact.postal_code.trim(), city: contact.city.trim(), province: contact.province.trim() }
  if (Object.values(address).some(Boolean)) {
    out.address = Object.fromEntries(Object.entries(address).filter(([, value]) => value)) as Record<string, string>
  }
  return out
}

async function submit() {
  if (!signature.value || !signer.value.trim()) return
  const current = generation
  busy.value = true
  submitFailed.value = false
  minorBlocked.value = false
  try {
    await $fetch(`${endpoint}/submit`, {
      method: 'POST',
      credentials: 'omit',
      headers: { Authorization: `Bearer ${token.value}` },
      body: {
        answers: { contact: contactPayload(), health: buildHealth(q, label), acknowledged_notice: true },
        signer_name: signer.value.trim(),
        signature: signature.value
      }
    })
    if (current === generation) {
      done.value = true
      view.value = null
    }
  } catch (e: unknown) {
    if (current !== generation) return
    const status = (e as { statusCode?: number }).statusCode
    if (status === 404 || status === 409) error.value = true
    else if (status === 422 && age.value !== null && age.value < 18 && !view.value?.representative) minorBlocked.value = true
    else submitFailed.value = true
  } finally {
    busy.value = false
  }
}

function detailOf(answer: ItemAnswer) {
  return answer.value === true
}
</script>

<template>
  <main class="intake-page mx-auto max-w-3xl px-4 py-6 sm:px-6 sm:py-10 space-y-6">
    <header
      v-if="done || error"
      class="space-y-3"
    >
      <img
        v-if="view?.logo"
        :src="view.logo"
        alt=""
        class="intake-logo"
      >
      <p
        v-else-if="view?.clinic"
        class="intake-clinic"
      >
        {{ view.clinic }}
      </p>
    </header>
    <section
      v-if="done"
      role="status"
      class="space-y-4 py-8"
    >
      <h1 class="intake-title">
        {{ t('patientIntake.tablet.doneTitle') }}
      </h1>
      <p class="intake-note text-lg">
        {{ t('patientIntake.tablet.doneBody') }}
      </p>
    </section>
    <section
      v-else-if="error"
      role="alert"
      class="space-y-4 py-8"
    >
      <h1 class="intake-title">
        {{ t('patientIntake.tablet.linkErrorTitle') }}
      </h1>
      <p class="intake-note text-lg">
        {{ t('patientIntake.tablet.linkError') }}
      </p>
    </section>
    <p
      v-else-if="!view"
      class="intake-note text-center"
    >
      {{ t('patientIntake.tablet.loading') }}
    </p>
    <template v-else>
      <header class="space-y-3">
        <div>
          <img
            v-if="view.logo"
            :src="view.logo"
            alt=""
            class="intake-logo"
          >
          <p
            v-if="!view.logo"
            class="intake-clinic"
          >
            {{ view.clinic }}
          </p>
          <p class="intake-kicker">
            {{ t('patientIntake.tablet.clinicSubtitle') }}
          </p>
        </div>
        <div
          class="flex gap-1.5"
          aria-hidden="true"
        >
          <span
            v-for="(name, index) in STEPS"
            :key="name"
            class="h-1.5 flex-1 rounded-full"
            :class="index < step ? 'bg-primary' : index === step ? 'bg-primary/50' : 'intake-step-todo'"
          />
        </div>
        <p class="text-xs uppercase tracking-wide text-muted">
          {{ t('patientIntake.tablet.stepOf', { n: step + 1, total: STEPS.length }) }}
        </p>
      </header>

      <!-- Welcome -->
      <section
        v-if="stepName === 'welcome'"
        class="space-y-4"
      >
        <h1 class="intake-title">
          {{ view.mode === 'update' ? t('patientIntake.tablet.updateTitle') : t('patientIntake.tablet.welcomeTitle') }}
        </h1>
        <p>{{ view.mode === 'update' ? t('patientIntake.tablet.updateBody') : t('patientIntake.tablet.welcomeBody') }}</p>
        <p
          v-if="view.representative"
          class="intake-note"
        >
          {{ t('patientIntake.tablet.filledBy', { name: view.representative.name, relationship: t(`patientIntake.tablet.${view.representative.relationship}`) }) }}
        </p>
        <div class="intake-note">
          <h2 class="intake-section">
            {{ t('patientIntake.tablet.privacyTitle') }}
          </h2>
          <p class="whitespace-pre-line">
            {{ view.privacy_notice }}
          </p>
        </div>
        <label class="flex items-start gap-3 intake-card text-lg">
          <input
            v-model="ack"
            type="checkbox"
            class="mt-1 size-6"
          >
          <span>{{ t('patientIntake.tablet.ackNotice') }}</span>
        </label>
      </section>

      <!-- Personal data -->
      <section
        v-else-if="stepName === 'personal'"
        class="space-y-4"
      >
        <h1 class="intake-title">
          {{ t('patientIntake.tablet.personalTitle') }}
        </h1>
        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField :label="t('patientIntake.tablet.firstName')">
            <UInput
              v-model="contact.first_name"
              size="xl"
              class="w-full"
              autocomplete="off"
            />
            <p
              v-if="changed('first_name', original.first_name)"
              class="text-xs text-warning mt-1"
            >
              {{ t('patientIntake.tablet.before', { value: original.first_name }) }}
            </p>
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.lastName')">
            <UInput
              v-model="contact.last_name"
              size="xl"
              class="w-full"
              autocomplete="off"
            />
            <p
              v-if="changed('last_name', original.last_name)"
              class="text-xs text-warning mt-1"
            >
              {{ t('patientIntake.tablet.before', { value: original.last_name }) }}
            </p>
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.dob')">
            <UInput
              v-model="contact.date_of_birth"
              type="date"
              size="xl"
              class="w-full"
            />
            <p
              v-if="changed('date_of_birth', original.date_of_birth)"
              class="text-xs text-warning mt-1"
            >
              {{ t('patientIntake.tablet.before', { value: original.date_of_birth }) }}
            </p>
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.nationalId')">
            <UInput
              v-model="contact.national_id"
              size="xl"
              class="w-full"
              autocomplete="off"
              autocapitalize="characters"
              spellcheck="false"
            />
            <p
              v-if="changed('national_id', original.national_id)"
              class="text-xs text-warning mt-1"
            >
              {{ t('patientIntake.tablet.before', { value: original.national_id }) }}
            </p>
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.phone')">
            <UInput
              v-model="contact.phone"
              type="tel"
              size="xl"
              class="w-full"
              autocomplete="off"
            />
            <p
              v-if="changed('phone', original.phone)"
              class="text-xs text-warning mt-1"
            >
              {{ t('patientIntake.tablet.before', { value: original.phone }) }}
            </p>
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.email')">
            <UInput
              v-model="contact.email"
              type="email"
              size="xl"
              class="w-full"
              autocomplete="off"
            />
            <p
              v-if="changed('email', original.email)"
              class="text-xs text-warning mt-1"
            >
              {{ t('patientIntake.tablet.before', { value: original.email }) }}
            </p>
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.profession')">
            <UInput
              v-model="contact.profession"
              size="xl"
              class="w-full"
              autocomplete="off"
            />
          </UFormField>
        </div>
        <UFormField :label="t('patientIntake.tablet.street')">
          <UInput
            v-model="contact.street"
            size="xl"
            class="w-full"
            autocomplete="off"
          />
          <p
            v-if="changed('street', original.address?.street)"
            class="text-xs text-warning mt-1"
          >
            {{ t('patientIntake.tablet.before', { value: original.address?.street }) }}
          </p>
        </UFormField>
        <div class="grid gap-4 sm:grid-cols-3">
          <UFormField :label="t('patientIntake.tablet.postalCode')">
            <UInput
              v-model="contact.postal_code"
              size="xl"
              class="w-full"
              inputmode="numeric"
              autocomplete="off"
            />
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.city')">
            <UInput
              v-model="contact.city"
              size="xl"
              class="w-full"
              autocomplete="off"
            />
          </UFormField>
          <UFormField :label="t('patientIntake.tablet.province')">
            <UInput
              v-model="contact.province"
              size="xl"
              class="w-full"
              autocomplete="off"
            />
          </UFormField>
        </div>
      </section>

      <!-- Diseases -->
      <section
        v-else-if="stepName === 'diseases'"
        class="space-y-5"
      >
        <h1 class="intake-title">
          {{ t('patientIntake.tablet.healthTitle') }}
        </h1>
        <div class="flex items-center justify-between gap-4">
          <p class="text-lg">
            {{ t('patientIntake.tablet.checkups') }}
          </p>
          <YesNo
            v-model="q.checkups"
            :label="t('patientIntake.tablet.checkups')"
          />
        </div>
        <h2 class="text-xl font-semibold pt-2">
          {{ t('patientIntake.tablet.diseasesTitle') }}
        </h2>
        <p class="text-sm text-muted">
          {{ t('patientIntake.tablet.diseasesHint') }}
        </p>
        <div
          v-for="group in DISEASE_GROUPS"
          :key="group.key"
          class="intake-card !p-0 overflow-hidden"
        >
          <h3 class="px-4 py-2 font-semibold intake-group">
            {{ t(`patientIntake.groups.${group.key}`) }}
          </h3>
          <div
            v-for="item in group.items"
            :key="item.key"
            class="px-4 py-3 intake-row"
          >
            <div class="flex items-center justify-between gap-4">
              <span class="text-lg">{{ label(item.key) }}</span>
              <YesNo
                v-model="q.diseases[item.key]!.value"
                :label="label(item.key)"
              />
            </div>
            <UInput
              v-if="detailOf(q.diseases[item.key]!)"
              v-model="q.diseases[item.key]!.detail"
              class="w-full mt-2"
              size="lg"
              :placeholder="item.other ? t('patientIntake.tablet.specify') : t('patientIntake.tablet.treatment')"
              :aria-label="item.other ? t('patientIntake.tablet.specify') : t('patientIntake.tablet.treatment')"
              autocomplete="off"
            />
          </div>
        </div>
      </section>

      <!-- Medication and surgery -->
      <section
        v-else-if="stepName === 'meds'"
        class="space-y-5"
      >
        <h1 class="intake-title">
          {{ t('patientIntake.tablet.medicationsTitle') }}
        </h1>
        <UFormField :label="t('patientIntake.tablet.medications')">
          <UTextarea
            v-model="q.medications"
            :rows="5"
            size="xl"
            class="w-full"
          />
        </UFormField>
        <div class="flex items-center justify-between gap-4">
          <p class="text-lg">
            {{ t('patientIntake.tablet.surgery') }}
          </p>
          <YesNo
            v-model="q.surgery.value"
            :label="t('patientIntake.tablet.surgery')"
          />
        </div>
        <UFormField
          v-if="q.surgery.value === true"
          :label="t('patientIntake.tablet.surgeryDetail')"
        >
          <UTextarea
            v-model="q.surgery.detail"
            :rows="3"
            size="xl"
            class="w-full"
          />
        </UFormField>
      </section>

      <!-- Allergies -->
      <section
        v-else-if="stepName === 'allergies'"
        class="space-y-4"
      >
        <h1 class="intake-title">
          {{ t('patientIntake.tablet.allergiesTitle') }}
        </h1>
        <div
          v-for="kind in ALLERGY_KINDS"
          :key="kind"
          class="intake-card"
        >
          <div class="flex items-center justify-between gap-4">
            <span class="text-lg">{{ t(`patientIntake.allergy.${kind}`) }}</span>
            <YesNo
              v-model="q.allergies[kind].value"
              :label="t(`patientIntake.allergy.${kind}`)"
            />
          </div>
          <UInput
            v-if="q.allergies[kind].value === true"
            v-model="q.allergies[kind].detail"
            class="w-full mt-2"
            size="lg"
            :placeholder="t('patientIntake.tablet.specify')"
            :aria-label="t('patientIntake.tablet.specify')"
            autocomplete="off"
          />
        </div>
        <div class="intake-card">
          <div class="flex items-center justify-between gap-4">
            <span class="text-lg">{{ t('patientIntake.tablet.anesthesia') }}</span>
            <YesNo
              v-model="q.anesthesia.value"
              :label="t('patientIntake.tablet.anesthesia')"
            />
          </div>
          <UInput
            v-if="q.anesthesia.value === true"
            v-model="q.anesthesia.detail"
            class="w-full mt-2"
            size="lg"
            :placeholder="t('patientIntake.tablet.specify')"
            :aria-label="t('patientIntake.tablet.specify')"
            autocomplete="off"
          />
        </div>
      </section>

      <!-- Habits -->
      <section
        v-else-if="stepName === 'habits'"
        class="space-y-4"
      >
        <h1 class="intake-title">
          {{ t('patientIntake.tablet.habitsTitle') }}
        </h1>
        <div class="intake-card">
          <div class="flex items-center justify-between gap-4">
            <span class="text-lg">{{ t('patientIntake.tablet.smoker') }}</span>
            <YesNo
              v-model="q.smoker.value"
              :label="t('patientIntake.tablet.smoker')"
            />
          </div>
          <UInput
            v-if="q.smoker.value === true"
            v-model="q.smoker.detail"
            class="w-full mt-2"
            size="lg"
            :placeholder="t('patientIntake.tablet.specify')"
            :aria-label="t('patientIntake.tablet.specify')"
            autocomplete="off"
          />
        </div>
        <div
          v-for="habit in (['alcohol', 'substances', 'exercise', 'mouthguard'] as const)"
          :key="habit"
          class="flex items-center justify-between gap-4 intake-card"
        >
          <span class="text-lg">{{ t(`patientIntake.tablet.${habit}`) }}</span>
          <YesNo
            v-model="q[habit]"
            :label="t(`patientIntake.tablet.${habit}`)"
          />
        </div>
        <template v-if="showWomen">
          <h2 class="text-xl font-semibold pt-2">
            {{ t('patientIntake.tablet.womenTitle') }}
          </h2>
          <div
            v-for="woman in (['pregnant', 'lactating'] as const)"
            :key="woman"
            class="flex items-center justify-between gap-4 intake-card"
          >
            <span class="text-lg">{{ t(`patientIntake.tablet.${woman}`) }}</span>
            <YesNo
              v-model="q[woman]"
              :label="t(`patientIntake.tablet.${woman}`)"
            />
          </div>
        </template>
      </section>

      <!-- Sign -->
      <section
        v-else
        class="space-y-4"
      >
        <h1 class="intake-title">
          {{ t('patientIntake.tablet.signTitle') }}
        </h1>
        <p class="intake-note">
          {{ t('patientIntake.tablet.summary', { count: t('patientIntake.tablet.conditionsCount', { n: yesCount }, yesCount), allergies: t('patientIntake.tablet.allergiesCount', { n: allergyCount }, allergyCount) }) }}
        </p>
        <p>{{ t('patientIntake.tablet.declaration') }}</p>
        <UFormField :label="t('patientIntake.tablet.signerName')">
          <UInput
            v-model="signer"
            size="xl"
            class="w-full"
            :readonly="!!view.representative"
            autocomplete="off"
          />
        </UFormField>
        <div>
          <p class="mb-1">
            {{ t('patientIntake.tablet.drawSignature') }}
          </p>
          <SignatureCanvas
            ref="canvas"
            v-model="signature"
          />
          <UButton
            variant="ghost"
            @click="canvas?.clear()"
          >
            {{ t('patientIntake.tablet.clear') }}
          </UButton>
        </div>
        <p
          v-if="minorBlocked"
          role="alert"
          class="text-error"
        >
          {{ t('patientIntake.tablet.minorNeedsRep') }}
        </p>
        <p
          v-if="submitFailed"
          role="alert"
          class="text-error"
        >
          {{ t('patientIntake.tablet.submitFailed') }}
        </p>
      </section>

      <footer class="flex justify-between gap-3 pt-2">
        <UButton
          size="xl"
          color="neutral"
          variant="outline"
          class="intake-btn"
          :disabled="step === 0"
          @click="back"
        >
          {{ t('patientIntake.tablet.back') }}
        </UButton>
        <UButton
          size="xl"
          class="intake-btn intake-btn-main"
          :disabled="!canNext"
          :loading="busy"
          @click="next"
        >
          {{ stepName === 'sign' ? t('patientIntake.tablet.send') : t('patientIntake.tablet.next') }}
        </UButton>
      </footer>
    </template>
  </main>
</template>

<style scoped>
/* Same palette as the clinic's signed-consent page and PDFs. */
.intake-page {
  color: #172332;
  --ui-primary: #126d77;
}
.intake-logo { max-height: 3.5rem; max-width: 70%; object-fit: contain; margin-bottom: 1rem; }
.intake-clinic { font-size: 1rem; font-weight: 600; color: #126d77; margin-bottom: 0.25rem; }
.intake-kicker { font-size: 0.8125rem; letter-spacing: 0.08em; text-transform: uppercase; color: #516875; }
.intake-step-todo { background: #cfe2e5; }
.intake-title {
  display: inline-block;
  padding-bottom: 0.4rem;
  font-size: 1.75rem;
  line-height: 1.2;
  font-weight: 700;
  color: #126d77;
  border-bottom: 3px solid #e8896a;
}
.intake-section { font-size: 1.125rem; font-weight: 700; color: #126d77; margin-bottom: 0.25rem; }
.intake-note { padding: 0.75rem 1rem; border-radius: 0.5rem; background: #eaf8fa; border: 1px solid #cfe2e5; }
.intake-group { background: #eaf8fa; color: #126d77; }
.intake-row { border-top: 1px solid #cfe2e5; }
.intake-page :deep(.intake-btn) { min-height: 3.25rem; min-width: 7rem; justify-content: center; font-size: 1.0625rem; }
.intake-page :deep(.intake-btn-main:not(:disabled)) { background: #126d77; color: #fff; }
.intake-page :deep(.intake-btn-main:not(:disabled):hover) { background: #0f5a63; }
.intake-page :deep(.intake-btn-main:disabled) { opacity: 0.45; }
.intake-card { padding: 0.75rem 1rem; border-radius: 0.5rem; border: 1px solid #cfe2e5; }
.intake-page :deep(h2) { color: #126d77; }
.intake-page :deep(.text-muted) { color: #516875; }
</style>
