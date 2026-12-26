<script setup lang="ts">
const { t } = useI18n()
const { resolve } = useModuleSlots()
const { layout, editable, save, reset } = useDashboardLayout()
const { currentClinic } = useClinicState()
const open = ref(false)
const busy = ref(false)
const hidden = ref(new Set<string>())
const blocks = ['hero', 'timeline', 'attention', 'activity', 'widgets'] as const
const groups = ref<{ name: typeof blocks[number], cards: { id: string, label: string }[] }[]>([])

watch(() => currentClinic.value?.id, () => {
  open.value = false
})

function start() {
  hidden.value = new Set(layout.value?.hidden)
  groups.value = blocks.map(name => ({
    name,
    cards: editable(resolve(`dashboard.${name}`, {})).map(({ id, labelKey }) => ({
      // Some titles end with a dynamic date after a middle dot. Omit it here.
      id, label: labelKey ? t(labelKey, { day: '' }).replace(/\s*·\s*$/u, '') : id
    }))
  })).filter(group => group.cards.length)
  open.value = true
}

function move<T>(cards: T[], from: number, to: number) {
  if (to < 0 || to >= cards.length) return
  cards.splice(to, 0, ...cards.splice(from, 1))
}

async function submit(original = false) {
  if (busy.value || (original && !window.confirm(t('dashboard.layout.confirm')))) return
  busy.value = true
  try {
    const order = groups.value.flatMap(group => group.cards.map(card => card.id))
    if (original) await reset()
    else await save({ order, hidden: order.filter(id => hidden.value.has(id)) })
    open.value = false
  } catch {
    // useApi reports the error. Keep the draft open for retry.
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UButton
    color="neutral"
    variant="outline"
    icon="i-lucide-sliders-horizontal"
    :aria-label="t('dashboard.layout.customize')"
    :disabled="!currentClinic"
    @click="start"
  >
    <span class="hidden lg:inline">{{ t('dashboard.layout.customize') }}</span>
  </UButton>
  <UModal
    v-model:open="open"
    :title="t('dashboard.layout.title')"
    :description="t('dashboard.layout.description')"
    :dismissible="!busy"
    :close="!busy"
    :ui="{ body: 'space-y-4', footer: 'flex-wrap justify-end' }"
  >
    <template #body>
      <fieldset
        v-for="group in groups"
        :key="group.name"
        :disabled="busy"
      >
        <legend class="text-sm font-semibold text-muted">
          {{ t(`dashboard.layout.${group.name}`) }}
        </legend>
        <ol class="divide-y divide-default">
          <li
            v-for="(card, i) in group.cards"
            :key="card.id"
            class="flex items-center gap-1 min-h-11"
          >
            <USwitch
              class="flex-1"
              :label="card.label"
              :model-value="!hidden.has(card.id)"
              @update:model-value="$event ? hidden.delete(card.id) : hidden.add(card.id)"
            />
            <UButton
              v-for="step in [-1, 1]"
              :key="step"
              :icon="step < 0 ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'"
              :aria-label="t(step < 0 ? 'dashboard.layout.up' : 'dashboard.layout.down', { name: card.label })"
              :aria-disabled="!group.cards[i + step]"
              color="neutral"
              variant="ghost"
              class="size-10 justify-center aria-disabled:opacity-30 focus-visible:outline-2"
              @click="move(group.cards, i, i + step)"
            />
          </li>
        </ol>
      </fieldset>
    </template>
    <template #footer>
      <UButton
        class="me-auto"
        color="neutral"
        variant="link"
        :disabled="busy"
        @click="submit(true)"
      >
        {{ t('dashboard.layout.reset') }}
      </UButton>
      <UButton
        color="neutral"
        variant="outline"
        :disabled="busy"
        @click="open = false"
      >
        {{ t('common.cancel') }}
      </UButton>
      <UButton
        :loading="busy"
        @click="submit()"
      >
        {{ t('common.save') }}
      </UButton>
    </template>
  </UModal>
</template>
