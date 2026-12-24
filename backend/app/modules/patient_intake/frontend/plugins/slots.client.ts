import { defineAsyncComponent } from 'vue'
import { registerSlot } from '~~/app/composables/useModuleSlots'
import { PERMISSIONS } from '~~/app/config/permissions'

export default defineNuxtPlugin(() => {
  const active = useActiveModulesState()
  const installed = () => !!active.value?.some(module => module.name === 'patient_intake')

  registerSlot('patient.summary.actions', {
    id: 'patient_intake.patient.summary.actions',
    component: defineAsyncComponent(() => import('../components/RequestIntakeButton.vue')),
    permission: PERMISSIONS.patientIntake.issue,
    condition: installed,
    order: 25
  })

  registerSlot('patient.summary.cards', {
    id: 'patient_intake.patient.pending',
    component: defineAsyncComponent(() => import('../components/PendingIntakeCard.vue')),
    condition: installed,
    order: 5
  })
})
