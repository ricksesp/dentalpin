<script setup lang="ts">
// Big Sí / No buttons for a tablet held at arm's length. Tapping the active one clears it.
const model = defineModel<boolean | null>({ default: null })
defineProps<{ label?: string }>()
const { t } = useI18n()
</script>

<template>
  <div
    class="flex gap-2"
    role="group"
    :aria-label="label"
  >
    <UButton
      size="xl"
      class="min-w-20 justify-center"
      :variant="model === true ? 'solid' : 'outline'"
      :color="model === true ? 'primary' : 'neutral'"
      :aria-pressed="model === true"
      @click="model = model === true ? null : true"
    >
      {{ t('patientIntake.tablet.yes') }}
    </UButton>
    <UButton
      size="xl"
      class="min-w-20 justify-center"
      :variant="model === false ? 'solid' : 'outline'"
      :color="model === false ? 'primary' : 'neutral'"
      :aria-pressed="model === false"
      @click="model = model === false ? null : false"
    >
      {{ t('patientIntake.tablet.no') }}
    </UButton>
  </div>
</template>
