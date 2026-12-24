<script setup lang="ts">
// Slot entry in ``patient.summary.cards``: what this patient wrote and still awaits review.
import { PERMISSIONS } from '~~/app/config/permissions'

const props = defineProps<{ ctx: { patient: { id: string } } }>()
const { t } = useI18n()
const api = useApi()
const { can } = usePermissions()

interface Row { id: string, signed_at: string, mode: string }
const admin = ref<Row[]>([])
const clinical = ref<Row[]>([])
const selected = ref<{ id: string, scope: 'admin' | 'clinical' } | null>(null)
const open = ref(false)

async function load() {
  const id = props.ctx?.patient?.id
  if (!id) return
  const get = async (scope: string) => (await api.get<{ data: Row[] }>(`/api/v1/patient_intake/patients/${id}/pending/${scope}`, { errorToast: false })).data
  try {
    admin.value = can(PERMISSIONS.patientIntake.reviewAdmin) ? await get('admin') : []
    clinical.value = can(PERMISSIONS.patientIntake.reviewClinical) ? await get('clinical') : []
  } catch {
    admin.value = []
    clinical.value = []
  }
}
const { version, afterReview } = usePatientIntakeRefresh(() => props.ctx?.patient?.id)
onMounted(load)
watch(() => props.ctx?.patient?.id, load)
// A new submission was detected (or one was reviewed) elsewhere on the page.
watch(version, load)
const when = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })
function review(id: string, scope: 'admin' | 'clinical') {
  selected.value = { id, scope }
  open.value = true
}
</script>

<template>
  <UCard v-if="admin.length || clinical.length">
    <template #header>
      <h3 class="font-semibold">
        {{ t('patientIntake.card.title') }}
      </h3>
    </template>
    <div class="space-y-2">
      <div
        v-for="(row, index) in admin"
        :key="`a-${row.id}`"
        class="flex items-center justify-between gap-3"
      >
        <span class="text-sm">{{ t('patientIntake.card.admin') }} · {{ when(row.signed_at) }}</span>
        <UBadge
          v-if="admin.length > 1 && index === 0"
          color="success"
          variant="subtle"
        >
          {{ t('patientIntake.card.latest') }}
        </UBadge>
        <UButton
          size="sm"
          color="primary"
          variant="solid"
          @click="review(row.id, 'admin')"
        >
          {{ t('patientIntake.page.review') }}
        </UButton>
      </div>
      <div
        v-for="(row, index) in clinical"
        :key="`c-${row.id}`"
        class="flex items-center justify-between gap-3"
      >
        <span class="text-sm">{{ t('patientIntake.card.clinical') }} · {{ when(row.signed_at) }}</span>
        <UBadge
          v-if="clinical.length > 1 && index === 0"
          color="success"
          variant="subtle"
        >
          {{ t('patientIntake.card.latest') }}
        </UBadge>
        <UButton
          size="sm"
          color="primary"
          variant="solid"
          @click="review(row.id, 'clinical')"
        >
          {{ t('patientIntake.page.review') }}
        </UButton>
      </div>
    </div>
    <IntakeReviewModal
      v-model:open="open"
      :intake-id="selected?.id ?? null"
      :scope="selected?.scope ?? 'admin'"
      @done="afterReview"
    />
  </UCard>
</template>
