<script setup lang="ts">
import { VueDraggable } from 'vue-draggable-plus'
import type { DashboardWidth } from '~/composables/useModuleSlots'
import type { DashboardCard, DashboardItem, DashboardLayout, LegacyLayout } from '~/utils/dashboardLayout'
import { buildDashboardLayout, nearestWidth, widthSteps } from '~/utils/dashboardLayout'

const props = defineProps<{
  cards: DashboardCard[]
  saved?: DashboardLayout | LegacyLayout
  save: (data: DashboardLayout) => Promise<void>
  reset: () => Promise<void>
}>()
const editing = defineModel<boolean>('editing', { required: true })
const { t } = useI18n()
const container = ref<HTMLElement>()
const width = ref(0)
const busy = ref(false)
const announcement = ref('')
const draft = ref<DashboardLayout>()
const original = computed(() => buildDashboardLayout(props.cards, props.saved))
const current = computed(() => draft.value ?? original.value)
const dirty = computed(() => !!draft.value && JSON.stringify(draft.value) !== JSON.stringify(original.value))
const registry = computed(() => new Map(props.cards.map(card => [card.id, card])))

watch(editing, (active) => {
  draft.value = active ? buildDashboardLayout(props.cards, props.saved) : undefined
  announcement.value = ''
}, { immediate: true })

// Filter again on every render, including while editing if permissions change.
const known = computed(() => current.value.items.filter(item => registry.value.has(item.id)))
const hidden = computed(() => known.value.filter(item => current.value.hidden.includes(item.id)))
const visible = computed({
  get: () => known.value.filter(item => !current.value.hidden.includes(item.id)),
  set: (ordered: DashboardItem[]) => {
    if (!draft.value || busy.value) return
    const ids = new Set(ordered.map(item => item.id))
    let i = 0
    // Keep hidden and inaccessible cards in their slots, including unknown widths.
    draft.value.items = draft.value.items.map(item => ids.has(item.id) ? ordered[i++]! : item)
  }
})

function label(id: string) {
  const key = registry.value.get(id)?.labelKey
  return key ? t(key, { day: '' }).replace(/\s*·\s*$/u, '') : id
}

function announceMove(index = -1) {
  const item = visible.value[index]
  if (item) announcement.value = t('dashboard.layout.moved', { name: label(item.id), n: index + 1 })
}

async function move(index: number, step: number, event: MouseEvent) {
  const button = event.currentTarget as HTMLButtonElement
  const items = [...visible.value]
  if (!items[index + step]) return
  items.splice(index + step, 0, ...items.splice(index, 1))
  visible.value = items
  announceMove(index + step)
  await nextTick()
  button.focus()
}

async function toggle(id: string, hide: boolean) {
  if (!draft.value) return
  const rest = draft.value.hidden.filter(key => key !== id)
  draft.value.hidden = hide ? [...rest, id] : rest
  announcement.value = t(hide ? 'dashboard.layout.removed' : 'dashboard.layout.restored', { name: label(id) })
  await nextTick()
  document.getElementById(`dashboard-toggle-${id}`)?.focus()
}

const columns = {
  4: '@min-[680px]:col-span-6 @min-[1080px]:col-span-4',
  6: '@min-[680px]:col-span-6',
  8: '@min-[1080px]:col-span-8',
  12: ''
}
const fractions = computed(() => ({ 4: '⅓', 6: '½', 8: '⅔', 12: t('dashboard.layout.full') }))
const resizing = ref<{ id: string, pointer: number, left: number, minimum: boolean }>()

function steps(id: string) {
  return widthSteps(width.value, registry.value.get(id)!.minWidth)
}

function nextSize(item: DashboardItem, step: number) {
  const options = steps(item.id)
  return options[options.findIndex(w => w >= item.w) + step]
}

function resize(item: DashboardItem, w?: DashboardWidth) {
  if (!w || w === item.w) return
  item.w = w
  announcement.value = t('dashboard.layout.resized', { name: label(item.id), size: fractions.value[w] })
}

function startResize(event: PointerEvent, id: string) {
  if (event.button !== 0 || !event.isPrimary || busy.value) return
  const handle = event.currentTarget as HTMLElement
  handle.setPointerCapture(event.pointerId)
  resizing.value = { id, pointer: event.pointerId, left: handle.parentElement!.getBoundingClientRect().left, minimum: false }
}

function dragEdge(event: PointerEvent, item: DashboardItem) {
  const state = resizing.value
  if (!state || event.pointerId !== state.pointer || state.id !== item.id) return
  const grid = (event.currentTarget as HTMLElement).closest('.grid-cols-12')!
  const gap = parseFloat(getComputedStyle(grid).columnGap)
  const raw = 12 * (event.clientX - state.left + gap) / (width.value + gap)
  const options = steps(item.id)
  state.minimum = raw < options[0]! - 0.5
  resize(item, nearestWidth(options, raw))
}

const dialog = ref<'reset' | 'leave'>()
let leave: ((value: boolean) => void) | undefined
onBeforeRouteLeave(() => {
  if (busy.value) return false
  if (!dirty.value) return true
  if (dialog.value) return false
  dialog.value = 'leave'
  return new Promise<boolean>((resolve) => {
    leave = resolve
  })
})

function confirm(accepted: boolean) {
  const action = dialog.value
  dialog.value = undefined
  if (action === 'reset' && accepted) submit(true)
  leave?.(accepted)
  leave = undefined
}

async function submit(reset = false) {
  if (busy.value || !draft.value) return
  busy.value = true
  try {
    if (reset) await props.reset()
    else await props.save(draft.value)
    editing.value = false
  } catch {
    // useApi displays the error. Leave the draft open for retry.
  } finally {
    busy.value = false
  }
}

function warnOnClose(event: BeforeUnloadEvent) {
  if (dirty.value) {
    event.preventDefault()
    event.returnValue = true
  }
}

let observer: ResizeObserver
onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    if (entry) width.value = entry.contentRect.width
  })
  observer.observe(container.value!)
  window.addEventListener('beforeunload', warnOnClose)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  leave?.(false)
  window.removeEventListener('beforeunload', warnOnClose)
})
</script>

<template>
  <div
    ref="container"
    class="@container"
    :class="{ 'pb-44 sm:pb-24': editing }"
  >
    <VueDraggable
      v-model="visible"
      :disabled="!editing || busy"
      handle=".home-grip"
      :animation="160"
      :force-fallback="true"
      :fallback-tolerance="4"
      ghost-class="opacity-30"
      class="grid grid-cols-12 gap-4 items-stretch"
      @end="announceMove($event.newIndex)"
    >
      <div
        v-for="(item, index) in visible"
        :key="item.id"
        :data-home-card="item.id"
        class="relative col-span-12 min-w-0 flex flex-col empty:hidden has-[.home-content:empty]:hidden"
        :class="[columns[item.w], { 'rounded-lg outline-2 outline-dashed outline-primary outline-offset-2 select-none': editing }]"
      >
        <div
          v-if="editing"
          class="home-tools flex flex-wrap items-center gap-1 p-1.5 rounded-t-lg bg-primary/10"
          :inert="busy"
        >
          <span
            class="home-grip cursor-grab active:cursor-grabbing touch-none grid place-items-center size-9 me-auto"
            :title="t('dashboard.layout.drag', { name: label(item.id) })"
            aria-hidden="true"
          >
            <UIcon
              name="i-lucide-grip"
              class="size-5"
            />
          </span>
          <span
            v-if="width < 680"
            class="text-xs text-muted"
          >{{ fractions[item.w] }}</span>
          <button
            v-for="step in [-1, 1]"
            :key="'move' + step"
            type="button"
            :aria-label="t(step < 0 ? 'dashboard.layout.before' : 'dashboard.layout.after', { name: label(item.id) })"
            :aria-disabled="!visible[index + step]"
            @click="move(index, step, $event)"
          >
            <UIcon :name="step < 0 ? 'i-lucide-arrow-left' : 'i-lucide-arrow-right'" />
          </button>
          <button
            v-for="step in [-1, 1]"
            :key="'resize' + step"
            type="button"
            :aria-label="t(step < 0 ? 'dashboard.layout.narrow' : 'dashboard.layout.wide', { name: label(item.id) })"
            :aria-disabled="!nextSize(item, step)"
            @click="resize(item, nextSize(item, step))"
          >
            <UIcon :name="step < 0 ? 'i-lucide-minus' : 'i-lucide-plus'" />
          </button>
          <button
            :id="'dashboard-toggle-' + item.id"
            type="button"
            :aria-label="t('dashboard.layout.hide', { name: label(item.id) })"
            @click="toggle(item.id, true)"
          >
            {{ t('dashboard.layout.hideButton') }}
          </button>
        </div>
        <div
          class="home-content min-w-0 flex-1 grid empty:hidden [&>*]:h-full"
          :class="{ 'home-timeline': registry.get(item.id)!.block === 'timeline' }"
          :inert="editing"
        >
          <component
            :is="registry.get(item.id)!.component"
            :ctx="{}"
          />
        </div>
        <div
          v-if="editing && width >= 680"
          class="absolute top-0 -right-2 w-4 h-full grid place-items-center cursor-ew-resize touch-none select-none"
          aria-hidden="true"
          @pointerdown.prevent="startResize($event, item.id)"
          @pointermove="dragEdge($event, item)"
          @lostpointercapture="resizing = undefined"
        >
          <span class="w-1.5 h-11 rounded-full bg-primary" />
        </div>
        <span
          v-if="resizing?.id === item.id"
          class="absolute top-14 right-3 rounded-md bg-primary text-inverted px-3 py-1 shadow-md font-semibold pointer-events-none"
        >
          {{ fractions[item.w] }} {{ resizing.minimum ? t('dashboard.layout.minimum') : '' }}
        </span>
      </div>
    </VueDraggable>
    <template v-if="editing">
      <section class="mt-6 p-4 border-2 border-dashed border-default rounded-lg">
        <h2 class="text-h3">
          {{ t('dashboard.layout.tray', { n: hidden.length }) }}
        </h2>
        <p
          v-if="!hidden.length"
          class="text-sm text-muted"
        >
          {{ t('dashboard.layout.empty') }}
        </p>
        <div
          v-else
          class="flex flex-wrap gap-2 mt-3"
        >
          <UButton
            v-for="item in hidden"
            :id="'dashboard-toggle-' + item.id"
            :key="item.id"
            icon="i-lucide-plus"
            variant="outline"
            color="neutral"
            :disabled="busy"
            :aria-label="t('dashboard.layout.show', { name: label(item.id) })"
            @click="toggle(item.id, false)"
          >
            {{ label(item.id) }}
          </UButton>
        </div>
      </section>
      <div
        aria-live="polite"
        class="sr-only"
      >
        {{ announcement }}
      </div>
      <div
        class="fixed z-40 bottom-0 flex flex-wrap items-center gap-2 p-3 rounded-t-lg border border-default bg-default shadow-lg"
        :style="{ width: width + 'px' }"
      >
        <UButton
          color="primary"
          variant="solid"
          size="lg"
          :loading="busy"
          @click="submit()"
        >
          {{ t('common.save') }}
        </UButton>
        <UButton
          color="neutral"
          variant="outline"
          size="lg"
          :disabled="busy"
          @click="editing = false"
        >
          {{ t('common.cancel') }}
        </UButton>
        <span
          v-if="dirty"
          class="text-sm text-warning"
        >
          {{ t('dashboard.layout.dirty') }}
        </span>
        <UButton
          class="sm:ms-auto"
          color="neutral"
          variant="link"
          :disabled="busy"
          @click="dialog = 'reset'"
        >
          {{ t('dashboard.layout.reset') }}
        </UButton>
      </div>
      <UModal
        :open="!!dialog"
        :title="dialog === 'reset' ? t('dashboard.layout.reset') : t('dashboard.layout.dirty')"
        :description="dialog === 'reset' ? t('dashboard.layout.confirm') : t('dashboard.layout.leave')"
        @update:open="!$event && confirm(false)"
      >
        <template #footer>
          <UButton
            color="neutral"
            variant="outline"
            @click="confirm(false)"
          >
            {{ t('common.cancel') }}
          </UButton>
          <UButton @click="confirm(true)">
            {{ dialog === 'reset' ? t('common.confirm') : t('dashboard.layout.discard') }}
          </UButton>
        </template>
      </UModal>
    </template>
  </div>
</template>

<style scoped>
.home-tools button {
  display: grid;
  place-items: center;
  min-width: 2.25rem;
  min-height: 2.25rem;
  padding-inline: .5rem;
  font-size: .875rem;
  border-radius: var(--radius-md);
  background: var(--ui-bg);
  border: 1px solid var(--ui-border);
  scroll-margin-block: 6rem 12rem;
}
.home-tools button[aria-disabled=true] { opacity: .45; }
.home-tools button:focus-visible { outline: 3px solid var(--ui-primary); outline-offset: 1px; }
.home-content { grid-template-columns: minmax(0, 1fr); container-type: inline-size; }
/* Leave room for the first and last hour ticks inside the timeline scroller. */
.home-timeline :deep(.overflow-x-auto > div) { padding-inline: 1.25rem; min-width: 40rem; }
.home-timeline :deep(button.truncate) { container-type: inline-size; padding-inline: 1px; }
@container (width < 56px) {
  .home-timeline :deep(button.truncate > span) { justify-content: center; font-size: .6875rem; }
  .home-timeline :deep(button.truncate > span > :not(.tnum)) { display: none; }
}
@container (width < 490px) {
  .home-content :deep(.sm\:grid-cols-3),
  .home-content :deep(.sm\:grid-cols-4) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .home-content :deep(h2.truncate) { white-space: normal; }
}
</style>
