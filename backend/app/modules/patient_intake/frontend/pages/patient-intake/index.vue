<script setup lang="ts">
import { PERMISSIONS } from '~~/app/config/permissions'

definePageMeta({ middleware: ['auth'] })
const { t } = useI18n()
const api = useApi()
const route = useRoute()
const { can } = usePermissions()

interface Row { id: string, patient_id: string, patient_name: string, signed_at: string, mode: string }
const scope = ref<'admin' | 'clinical'>(route.query.scope === 'clinical' ? 'clinical' : 'admin')
const rows = ref<Row[]>([])
const loading = ref(false)
const selected = ref<string | null>(null)
const open = ref(false)

const tabs = computed(() => [
  ...(can(PERMISSIONS.patientIntake.reviewAdmin) ? [{ label: t('patientIntake.page.tabAdmin'), value: 'admin' }] : []),
  ...(can(PERMISSIONS.patientIntake.reviewClinical) ? [{ label: t('patientIntake.page.tabClinical'), value: 'clinical' }] : [])
])

async function load() {
  loading.value = true
  try {
    rows.value = (await api.get<{ data: Row[] }>(`/api/v1/patient_intake/pending/${scope.value}`)).data
  } finally {
    loading.value = false
  }
}
watch(scope, () => void load())
onMounted(() => {
  if (!tabs.value.some(tab => tab.value === scope.value) && tabs.value[0]) scope.value = tabs.value[0].value as 'admin' | 'clinical'
  void load()
})
function review(id: string) {
  selected.value = id
  open.value = true
}
</script>

<template>
  <div class="p-6 space-y-4 max-w-5xl">
    <header>
      <h1 class="text-2xl font-semibold">
        {{ t('patientIntake.page.title') }}
      </h1>
      <p class="text-muted">
        {{ t('patientIntake.page.subtitle') }}
      </p>
    </header>
    <UTabs
      v-if="tabs.length > 1"
      v-model="scope"
      :items="tabs"
      :content="false"
    />
    <p v-if="loading">
      {{ t('patientIntake.tablet.loading') }}
    </p>
    <p
      v-else-if="!rows.length"
      class="text-muted"
    >
      {{ t('patientIntake.page.empty') }}
    </p>
    <table
      v-else
      class="w-full text-sm"
    >
      <thead>
        <tr class="text-left text-xs uppercase text-muted">
          <th class="py-2">
            {{ t('patientIntake.page.patient') }}
          </th>
          <th>{{ t('patientIntake.page.type') }}</th>
          <th>{{ t('patientIntake.page.signed') }}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="row.id"
          class="border-t"
        >
          <td class="py-3 font-medium">
            <NuxtLink
              :to="`/patients/${row.patient_id}`"
              class="hover:underline"
            >
              {{ row.patient_name }}
            </NuxtLink>
          </td>
          <td>{{ row.mode === 'update' ? t('patientIntake.page.modeUpdate') : t('patientIntake.page.modeFull') }}</td>
          <td>{{ new Date(row.signed_at).toLocaleString() }}</td>
          <td class="text-right">
            <UButton
              size="sm"
              @click="review(row.id)"
            >
              {{ t('patientIntake.page.review') }}
            </UButton>
          </td>
        </tr>
      </tbody>
    </table>
    <IntakeReviewModal
      v-model:open="open"
      :intake-id="selected"
      :scope="scope"
      @done="load"
    />
  </div>
</template>
