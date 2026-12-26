<script setup lang="ts">
import { PERMISSIONS } from '~/config/permissions'
import { dashboardCards, onboardingId } from '~/utils/dashboardLayout'

const { resolve } = useModuleSlots()
const { layout, save, reset } = useDashboardLayout()
const { can } = usePermissions()
const { currentClinic } = useClinicState()
const editing = ref(false)
watch([() => currentClinic.value?.id, () => can(PERMISSIONS.admin.clinicWrite)], () => {
  editing.value = false
})

const heroEntries = computed(() => resolve('dashboard.hero', {}))
const timelineEntries = computed(() => resolve('dashboard.timeline', {}))
const attentionEntries = computed(() => resolve('dashboard.attention', {}))
const activityEntries = computed(() => resolve('dashboard.activity', {}))
const widgetEntries = computed(() => resolve('dashboard.widgets', {}))

const pinned = computed(() => heroEntries.value.find(entry => entry.id === onboardingId))
const available = computed(() => dashboardCards({
  hero: heroEntries.value,
  timeline: timelineEntries.value,
  attention: attentionEntries.value,
  activity: activityEntries.value,
  widgets: widgetEntries.value
}))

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
    <HomeGreeting
      :editing="editing"
      @customize="editing = can(PERMISSIONS.admin.clinicWrite)"
    />

    <!--
      Everything below the greeting comes from module slots, which are
      registered by ``*.client.ts`` plugins: the server resolves none and
      renders the welcome card, the client resolves all and renders the
      sections (#424). Rendering that pair on both sides is four
      hydration mismatches on every dashboard load, so the whole
      slot-driven region is client-only.
    -->
    <ClientOnly v-if="editing || layout">
      <component
        :is="pinned.component"
        v-if="pinned"
        :ctx="{}"
      />
      <DashboardLayoutEditor
        v-model:editing="editing"
        :cards="available"
        :saved="layout"
        :save="save"
        :reset="reset"
      />
    </ClientOnly>
    <ClientOnly v-else>
      <section
        v-if="heroEntries.length > 0"
        class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
      >
        <ModuleSlot
          name="dashboard.hero"
          :ctx="{}"
        />
      </section>

      <section v-if="timelineEntries.length > 0">
        <ModuleSlot
          name="dashboard.timeline"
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
          <ModuleSlot
            name="dashboard.attention"
            :ctx="{}"
          />
        </div>
        <div
          v-if="activityEntries.length > 0"
          class="space-y-6"
          :class="{ 'lg:col-span-2': attentionEntries.length === 0 }"
        >
          <ModuleSlot
            name="dashboard.activity"
            :ctx="{}"
          />
        </div>
      </section>

      <section v-if="widgetEntries.length > 0">
        <ModuleSlot
          name="dashboard.widgets"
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
