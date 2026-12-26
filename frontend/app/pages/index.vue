<script setup lang="ts">
const { resolve } = useModuleSlots()
const { apply } = useDashboardLayout()
const cards = (name: string) => apply(resolve(name, {}))

const heroEntries = computed(() => cards('dashboard.hero'))
const timelineEntries = computed(() => cards('dashboard.timeline'))
const attentionEntries = computed(() => cards('dashboard.attention'))
const activityEntries = computed(() => cards('dashboard.activity'))
const widgetEntries = computed(() => cards('dashboard.widgets'))

const hasAnyContent = computed(() =>
  heroEntries.value.length
  + timelineEntries.value.length
  + attentionEntries.value.length
  + activityEntries.value.length
  + widgetEntries.value.length > 0
)

const { t } = useI18n()
useHead({ title: () => t('nav.dashboard') })
</script>

<template>
  <div class="space-y-8">
    <HomeGreeting />

    <!--
      Everything below the greeting comes from module slots, which are
      registered by ``*.client.ts`` plugins: the server resolves none and
      renders the welcome card, the client resolves all and renders the
      sections (#424). Rendering that pair on both sides is four
      hydration mismatches on every dashboard load, so the whole
      slot-driven region is client-only.
    -->
    <ClientOnly>
      <section
        v-if="heroEntries.length > 0"
        class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 empty:hidden"
      >
        <component
          :is="entry.component"
          v-for="entry in heroEntries"
          :key="entry.id"
          :ctx="{}"
        />
      </section>

      <section v-if="timelineEntries.length > 0">
        <component
          :is="entry.component"
          v-for="entry in timelineEntries"
          :key="entry.id"
          :ctx="{}"
        />
      </section>

      <section
        v-if="attentionEntries.length > 0 || activityEntries.length > 0"
        class="grid grid-cols-1 lg:grid-cols-2 gap-6"
      >
        <div
          v-if="attentionEntries.length > 0"
          class="space-y-6"
        >
          <component
            :is="entry.component"
            v-for="entry in attentionEntries"
            :key="entry.id"
            :ctx="{}"
          />
        </div>
        <div
          v-if="activityEntries.length > 0"
          class="space-y-6"
          :class="{ 'lg:col-span-2': attentionEntries.length === 0 }"
        >
          <component
            :is="entry.component"
            v-for="entry in activityEntries"
            :key="entry.id"
            :ctx="{}"
          />
        </div>
      </section>

      <section v-if="widgetEntries.length > 0">
        <component
          :is="entry.component"
          v-for="entry in widgetEntries"
          :key="entry.id"
          :ctx="{}"
        />
      </section>

      <UCard v-if="!hasAnyContent">
        <EmptyState
          icon="i-lucide-smile"
          :title="t('dashboard.welcome')"
          :description="t('dashboard.welcomeMessage')"
        />
      </UCard>
    </ClientOnly>
  </div>
</template>
