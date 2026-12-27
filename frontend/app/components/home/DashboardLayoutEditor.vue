<script setup lang="ts">
import { VueDraggable } from 'vue-draggable-plus'
import type { DashboardWidth } from '~/composables/useModuleSlots'
import type { DashboardCard, DashboardItem, DashboardLayout, HeightStep, LegacyLayout } from '~/utils/dashboardLayout'
import {
  buildDashboardLayout,
  effectiveWidth,
  heightFromDrag,
  serializeDashboardLayout,
  widthFromDrag,
  widthSteps
} from '~/utils/dashboardLayout'

const props = defineProps<{
  cards: DashboardCard[]
  saved?: DashboardLayout | LegacyLayout
  save: (data: DashboardLayout) => Promise<void>
  reset: () => Promise<void>
}>()
const editing = defineModel<boolean>('editing', { required: true })
const { t } = useI18n()
const container = ref<HTMLElement>()
const trayRef = ref<HTMLElement>()
const width = ref(0)
const busy = ref(false)
const announcement = ref('')
const draft = ref<DashboardLayout>()
const original = computed(() => buildDashboardLayout(props.cards, props.saved))
const current = computed(() => draft.value ?? original.value)
const dirty = computed(() =>
  !!draft.value
  && JSON.stringify(serializeDashboardLayout(draft.value)) !== JSON.stringify(serializeDashboardLayout(original.value))
)
const registry = computed(() => new Map(props.cards.map(card => [card.id, card])))
const isMobile = computed(() => width.value < 680)

const moving = ref<MoveState>()
const guideStyle = ref<Record<string, string> | null>(null)
const resizing = ref<ResizeState>()

watch(editing, (active) => {
  draft.value = active ? buildDashboardLayout(props.cards, props.saved) : undefined
  announcement.value = ''
  clearDragState()
  resizing.value = undefined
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
    // Keep hidden and inaccessible cards in their slots, including unknown widths and heights.
    draft.value.items = draft.value.items.map(item => ids.has(item.id) ? ordered[i++]! : item)
  }
})

function label(id: string) {
  const key = registry.value.get(id)?.labelKey
  return key ? t(key, { day: '' }).replace(/\s*·\s*$/u, '') : id
}

const fractions = computed<Record<DashboardWidth, string>>(() => ({
  3: '¼',
  4: '⅓',
  6: '½',
  8: '⅔',
  9: '¾',
  12: t('dashboard.layout.full')
}))

const widthWords = computed<Record<DashboardWidth, string>>(() => ({
  3: t('dashboard.layout.widths.3'),
  4: t('dashboard.layout.widths.4'),
  6: t('dashboard.layout.widths.6'),
  8: t('dashboard.layout.widths.8'),
  9: t('dashboard.layout.widths.9'),
  12: t('dashboard.layout.widths.12')
}))

const heightLabels = computed<Record<HeightStep, string>>(() => ({
  0: t('dashboard.layout.heights.0'),
  1: t('dashboard.layout.heights.1'),
  2: t('dashboard.layout.heights.2')
}))

function steps(id: string) {
  return widthSteps(width.value, registry.value.get(id)!.minWidth)
}

function setItemHeight(item: DashboardItem, step: HeightStep) {
  if (step === 0) delete item.h
  else item.h = step
}

function announceSize(item: DashboardItem) {
  const heightText = heightLabels.value[item.h ?? 0]
  if (isMobile.value) {
    announcement.value = t('dashboard.layout.heightChanged', {
      name: label(item.id),
      height: heightText
    })
    return
  }
  const w = effectiveWidth(width.value, item.w)
  announcement.value = t('dashboard.layout.sizeChanged', {
    name: label(item.id),
    width: widthWords.value[w],
    height: heightText
  })
}

function findCardEl(id: string): HTMLElement | undefined {
  const nodes = container.value?.querySelectorAll<HTMLElement>('[data-home-card]')
  if (!nodes) return undefined
  for (const el of nodes) {
    if (el.dataset.homeCard === id) return el
  }
  return undefined
}

function focusCardControl(id: string, selector: string) {
  findCardEl(id)?.querySelector<HTMLElement>(selector)?.focus()
}

function focusTrayChip(id: string) {
  const nodes = trayRef.value?.querySelectorAll<HTMLElement>('[data-tray-card]')
  if (!nodes) return
  for (const el of nodes) {
    if (el.dataset.trayCard === id) {
      el.focus()
      return
    }
  }
}

function moveCardRelative(id: string, targetId: string, after: boolean) {
  if (!draft.value || busy.value || id === targetId) return false
  const list = [...visible.value]
  const fromIdx = list.findIndex(item => item.id === id)
  if (fromIdx < 0) return false
  const [moved] = list.splice(fromIdx, 1)
  let toIdx = list.findIndex(item => item.id === targetId)
  if (toIdx < 0) return false
  if (after) toIdx += 1
  list.splice(toIdx, 0, moved!)
  visible.value = list
  announcement.value = t(
    after ? 'dashboard.layout.movedAfter' : 'dashboard.layout.movedBefore',
    { name: label(id), target: label(targetId) }
  )
  return true
}

async function hideCard(id: string, focusFromIndex?: number) {
  if (!draft.value || busy.value) return
  const before = visible.value
  const rest = draft.value.hidden.filter(key => key !== id)
  draft.value.hidden = [...rest, id]
  announcement.value = t('dashboard.layout.removed', { name: label(id) })
  await nextTick()
  if (focusFromIndex !== undefined) {
    const remaining = before.filter(item => item.id !== id)
    const fallback = remaining[Math.min(focusFromIndex, remaining.length - 1)]
    if (fallback) focusCardControl(fallback.id, '.home-grip')
    else focusTrayChip(id)
  }
}

async function restoreCard(id: string, targetId?: string, after = false) {
  if (!draft.value || busy.value) return
  draft.value.hidden = draft.value.hidden.filter(key => key !== id)
  if (targetId && targetId !== id) {
    const idx = draft.value.items.findIndex(item => item.id === id)
    if (idx >= 0) {
      const [item] = draft.value.items.splice(idx, 1)
      let dest = draft.value.items.findIndex(entry => entry.id === targetId)
      if (dest >= 0) {
        if (after) dest += 1
        draft.value.items.splice(dest, 0, item!)
      } else {
        draft.value.items.push(item!)
      }
    }
  }
  announcement.value = t('dashboard.layout.restored', { name: label(id) })
  await nextTick()
  focusCardControl(id, '.home-grip')
}

// ----- Drag to move (VueDraggable + insertion guide + floating pill + tray) -----
interface MoveState {
  source: 'card' | 'chip'
  id: string
  name: string
  x: number
  y: number
  trayOver: boolean
  targetId: string | null
  after: boolean
}

const lastPointer = { x: 0, y: 0 }

function trackPointerDown(event: PointerEvent) {
  lastPointer.x = event.clientX
  lastPointer.y = event.clientY
}

function trackTouchStart(event: TouchEvent) {
  const touch = event.touches[0]
  if (touch) {
    lastPointer.x = touch.clientX
    lastPointer.y = touch.clientY
  }
}

function preventSortableSwap() {
  return false
}

function updateDropTarget(clientX: number, clientY: number) {
  const state = moving.value
  if (!state) return
  state.x = clientX
  state.y = clientY

  const tray = trayRef.value
  if (tray) {
    const tr = tray.getBoundingClientRect()
    const overTray = clientY >= tr.top - 12 && clientY <= tr.bottom + 12
      && clientX >= tr.left - 8 && clientX <= tr.right + 8
    state.trayOver = overTray
    if (overTray) {
      state.targetId = null
      guideStyle.value = null
      return
    }
  } else {
    state.trayOver = false
  }

  const gridEl = container.value?.querySelector<HTMLElement>('.home-grid')
  const cards = gridEl ? Array.from(gridEl.querySelectorAll<HTMLElement>('[data-home-card]')) : []
  let over: HTMLElement | undefined
  let bestDist = Infinity

  for (const el of cards) {
    if (el.dataset.homeCard === state.id) continue
    const r = el.getBoundingClientRect()
    if (clientX >= r.left && clientX <= r.right && clientY >= r.top && clientY <= r.bottom) {
      over = el
      break
    }
    if (clientX >= r.left - 16 && clientX <= r.right + 16 && clientY >= r.top - 16 && clientY <= r.bottom + 16) {
      const cx = r.left + r.width / 2
      const cy = r.top + r.height / 2
      const dist = Math.hypot(clientX - cx, clientY - cy)
      if (dist < bestDist) {
        bestDist = dist
        over = el
      }
    }
  }

  if (!over) {
    state.targetId = null
    guideStyle.value = null
    return
  }

  const r = over.getBoundingClientRect()
  state.targetId = over.dataset.homeCard ?? null
  if (isMobile.value) {
    state.after = clientY > r.top + r.height / 2
    guideStyle.value = {
      left: `${r.left}px`,
      width: `${r.width}px`,
      height: '4px',
      top: `${state.after ? r.bottom + 6 : r.top - 10}px`
    }
  } else {
    state.after = clientX > r.left + r.width / 2
    guideStyle.value = {
      top: `${r.top}px`,
      height: `${r.height}px`,
      width: '4px',
      left: `${state.after ? r.right + 6 : r.left - 10}px`
    }
  }
}

function onWindowPointerMove(event: PointerEvent | MouseEvent) {
  updateDropTarget(event.clientX, event.clientY)
}

function onWindowTouchMove(event: TouchEvent) {
  const touch = event.touches[0]
  if (touch) updateDropTarget(touch.clientX, touch.clientY)
}

function clearDragState() {
  window.removeEventListener('pointermove', onWindowPointerMove, true)
  window.removeEventListener('mousemove', onWindowPointerMove, true)
  window.removeEventListener('touchmove', onWindowTouchMove, true)
  document.body.classList.remove('home-drag-busy')
  moving.value = undefined
  guideStyle.value = null
}

function onDragStart(event: { item?: HTMLElement, oldIndex?: number }) {
  if (busy.value || !editing.value) return
  const id = event.item?.dataset.homeCard ?? visible.value[event.oldIndex ?? -1]?.id
  if (!id) return
  moving.value = {
    source: 'card',
    id,
    name: label(id),
    x: lastPointer.x,
    y: lastPointer.y,
    trayOver: false,
    targetId: null,
    after: false
  }
  document.body.classList.add('home-drag-busy')
  window.addEventListener('pointermove', onWindowPointerMove, { capture: true, passive: true })
  window.addEventListener('mousemove', onWindowPointerMove, { capture: true, passive: true })
  window.addEventListener('touchmove', onWindowTouchMove, { capture: true, passive: true })
}

function onDragEnd() {
  const state = moving.value
  clearDragState()
  // SortableJS forceFallback leaves its internal ignoreNextClick flag armed
  // when a drag drops directly onto the tray without crossing another item.
  queueMicrotask(() => {
    document.dispatchEvent(new MouseEvent('click', { bubbles: false, cancelable: true }))
  })
  if (!state || state.source !== 'card' || !draft.value) return
  if (state.trayOver) {
    hideCard(state.id)
  } else if (state.targetId) {
    moveCardRelative(state.id, state.targetId, state.after)
  }
}

// ----- Tray chip drag or click to restore -----
interface ChipDrag {
  id: string
  pointerId: number
  sx: number
  sy: number
  moved: boolean
}

let chipDrag: ChipDrag | null = null
let skipNextChipClick = false

function startChipPointer(event: PointerEvent, id: string) {
  if (event.button !== 0 || !event.isPrimary || busy.value) return
  const target = event.currentTarget as HTMLElement
  try {
    target.setPointerCapture(event.pointerId)
  } catch {
    // Synthetic events in tests may not support pointer capture.
  }
  chipDrag = { id, pointerId: event.pointerId, sx: event.clientX, sy: event.clientY, moved: false }
}

function moveChipPointer(event: PointerEvent) {
  if (!chipDrag || event.pointerId !== chipDrag.pointerId) return
  if (!chipDrag.moved && Math.hypot(event.clientX - chipDrag.sx, event.clientY - chipDrag.sy) < 5) return
  if (!chipDrag.moved) {
    chipDrag.moved = true
    moving.value = {
      source: 'chip',
      id: chipDrag.id,
      name: label(chipDrag.id),
      x: event.clientX,
      y: event.clientY,
      trayOver: false,
      targetId: null,
      after: false
    }
    document.body.classList.add('home-drag-busy')
  }
  updateDropTarget(event.clientX, event.clientY)
}

function finishChipPointer(event: PointerEvent, cancelled = false) {
  if (!chipDrag || event.pointerId !== chipDrag.pointerId) return
  const drag = chipDrag
  const state = moving.value
  chipDrag = null
  clearDragState()
  if (cancelled) return
  skipNextChipClick = true
  setTimeout(() => {
    skipNextChipClick = false
  }, 0)
  if (!drag.moved) {
    restoreCard(drag.id)
    return
  }
  if (!state || state.trayOver) return
  if (state.targetId) {
    restoreCard(drag.id, state.targetId, state.after)
    return
  }
  const gridRect = container.value?.querySelector<HTMLElement>('.home-grid')?.getBoundingClientRect()
  if (gridRect && event.clientX >= gridRect.left && event.clientX <= gridRect.right
    && event.clientY >= gridRect.top && event.clientY <= gridRect.bottom) {
    restoreCard(drag.id)
  }
}

function onChipClick(id: string) {
  if (skipNextChipClick) {
    skipNextChipClick = false
    return
  }
  restoreCard(id)
}

// ----- Resize handles (right edge, bottom edge, corner) -----
interface ResizeState {
  id: string
  mode: 'w' | 'h' | 'wh'
  pointer: number
  sx: number
  sy: number
  w0: number
  h0: HeightStep
  gridW: number
  minimum: boolean
  stretched: boolean
}

function isCardStretched(cardEl: HTMLElement, w: DashboardWidth, gridW: number): boolean {
  if (isMobile.value || gridW <= 0) return false
  const eff = effectiveWidth(width.value, w)
  return cardEl.offsetWidth > (eff / 12) * gridW * 1.12 + 10
}

function sizeTooltip(item: DashboardItem): string {
  const heightText = heightLabels.value[item.h ?? 0]
  if (isMobile.value) return heightText
  const state = resizing.value
  const eff = effectiveWidth(width.value, item.w)
  const parts = [
    `${fractions.value[eff]}${state?.minimum ? ' ' + t('dashboard.layout.minimum') : ''}`
  ]
  if (state?.stretched) parts.push(t('dashboard.layout.rowFilled'))
  parts.push(heightText)
  return parts.join(' · ')
}

function startResize(event: PointerEvent, item: DashboardItem, mode: 'w' | 'h' | 'wh') {
  if (event.button !== 0 || !event.isPrimary || busy.value) return
  const handle = event.currentTarget as HTMLElement
  const cardEl = handle.closest<HTMLElement>('[data-home-card]')
  const gridEl = container.value?.querySelector<HTMLElement>('.home-grid')
  if (!cardEl || !gridEl) return
  try {
    handle.setPointerCapture(event.pointerId)
  } catch {
    // Synthetic events in tests may not support pointer capture.
  }
  resizing.value = {
    id: item.id,
    mode,
    pointer: event.pointerId,
    sx: event.clientX,
    sy: event.clientY,
    w0: cardEl.offsetWidth,
    h0: item.h ?? 0,
    gridW: gridEl.offsetWidth,
    minimum: false,
    stretched: isCardStretched(cardEl, item.w, gridEl.offsetWidth)
  }
  document.body.classList.add('home-drag-busy')
}

async function dragResize(event: PointerEvent, item: DashboardItem) {
  const state = resizing.value
  if (!state || event.pointerId !== state.pointer || state.id !== item.id) return
  const handle = event.currentTarget as HTMLElement
  const cardEl = handle.closest<HTMLElement>('[data-home-card]')
  const gridEl = container.value?.querySelector<HTMLElement>('.home-grid')

  if (state.mode !== 'h' && !isMobile.value) {
    const result = widthFromDrag(state.w0, event.clientX - state.sx, state.gridW, steps(item.id))
    state.minimum = result.minimum
    item.w = result.w
  }
  if (state.mode !== 'w') {
    setItemHeight(item, heightFromDrag(state.h0, event.clientY - state.sy))
  }
  await nextTick()
  if (resizing.value?.id === item.id && cardEl && gridEl) {
    resizing.value.stretched = isCardStretched(cardEl, item.w, gridEl.offsetWidth)
  }
}

function endResize(item: DashboardItem) {
  if (resizing.value?.id !== item.id) return
  resizing.value = undefined
  document.body.classList.remove('home-drag-busy')
  announceSize(item)
}

// ----- Keyboard controls -----
async function onGripKeydown(event: KeyboardEvent, index: number, item: DashboardItem) {
  if (busy.value) return
  if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
    const prev = visible.value[index - 1]
    if (!prev) return
    event.preventDefault()
    if (moveCardRelative(item.id, prev.id, false)) {
      await nextTick()
      focusCardControl(item.id, '.home-grip')
    }
  } else if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
    const next = visible.value[index + 1]
    if (!next) return
    event.preventDefault()
    if (moveCardRelative(item.id, next.id, true)) {
      await nextTick()
      focusCardControl(item.id, '.home-grip')
    }
  } else if (event.key === 'Delete' || event.key === 'Backspace') {
    event.preventDefault()
    await hideCard(item.id, index)
  }
}

async function onWidthKeydown(event: KeyboardEvent, item: DashboardItem) {
  if (busy.value || isMobile.value) return
  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
  event.preventDefault()
  const options = steps(item.id)
  const currentW = effectiveWidth(width.value, item.w)
  let idx = options.indexOf(currentW)
  if (idx < 0) idx = Math.max(0, options.findIndex(w => w >= currentW))
  const nextIdx = Math.max(0, Math.min(options.length - 1, idx + (event.key === 'ArrowRight' ? 1 : -1)))
  const nextW = options[nextIdx]!
  if (nextW !== item.w) {
    item.w = nextW
    announceSize(item)
    await nextTick()
    focusCardControl(item.id, '.home-edge-r')
  }
}

async function onHeightKeydown(event: KeyboardEvent, item: DashboardItem) {
  if (busy.value) return
  if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
  event.preventDefault()
  const cur: HeightStep = item.h ?? 0
  const next = Math.max(0, Math.min(2, cur + (event.key === 'ArrowDown' ? 1 : -1))) as HeightStep
  if (next !== cur) {
    setItemHeight(item, next)
    announceSize(item)
    await nextTick()
    focusCardControl(item.id, '.home-edge-b')
  }
}

// ----- Save, cancel, reset, route guard -----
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
    else await props.save(serializeDashboardLayout(draft.value))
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
  if (container.value?.clientWidth) width.value = container.value.clientWidth
  observer = new ResizeObserver(([entry]) => {
    if (entry) width.value = entry.contentRect.width
  })
  observer.observe(container.value!)
  window.addEventListener('beforeunload', warnOnClose)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  leave?.(false)
  clearDragState()
  window.removeEventListener('beforeunload', warnOnClose)
})
</script>

<template>
  <div
    ref="container"
    class="home-layout-root @container"
    :class="{ 'pb-48 sm:pb-28': editing }"
    @pointerdown.capture="trackPointerDown"
    @touchstart.capture="trackTouchStart"
  >
    <VueDraggable
      v-model="visible"
      tag="div"
      :disabled="!editing || busy"
      handle=".home-grip"
      :force-fallback="true"
      :fallback-on-body="true"
      :fallback-tolerance="4"
      fallback-class="home-drag-fallback"
      ghost-class="home-card-dragging"
      chosen-class="home-card-dragging"
      :on-move="preventSortableSwap"
      class="home-grid flex flex-wrap gap-4 items-stretch"
      @start="onDragStart"
      @end="onDragEnd"
    >
      <div
        v-for="(item, index) in visible"
        :key="item.id"
        :data-home-card="item.id"
        :data-w="item.w"
        :data-h="item.h"
        class="home-card relative min-w-0 flex flex-col empty:hidden has-[.home-content:empty]:hidden"
        :class="{
          'rounded-lg outline-2 outline-dashed outline-primary/60 outline-offset-2 select-none': editing,
          'home-card-dragging': moving?.source === 'card' && moving.id === item.id
        }"
      >
        <div
          v-if="editing"
          class="home-edit-bar flex items-center gap-1.5 px-2 py-1 rounded-t-lg bg-primary/10 border-b border-default/60"
          :inert="busy"
        >
          <button
            type="button"
            class="home-grip cursor-grab active:cursor-grabbing touch-none inline-flex items-center justify-center size-8 rounded-md text-primary hover:bg-primary/15 focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-1"
            :aria-label="t('dashboard.layout.gripLabel', { name: label(item.id) })"
            :title="t('dashboard.layout.drag', { name: label(item.id) })"
            @keydown="onGripKeydown($event, index, item)"
          >
            <UIcon
              name="i-lucide-grip-vertical"
              class="size-4"
            />
          </button>
          <span class="text-xs font-medium text-default truncate me-auto">
            {{ label(item.id) }}
          </span>
          <button
            type="button"
            class="home-hide-btn inline-flex items-center justify-center size-8 rounded-md text-muted hover:text-default hover:bg-default/80 focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-1"
            :aria-label="t('dashboard.layout.hide', { name: label(item.id) })"
            @click="hideCard(item.id, index)"
          >
            <UIcon
              name="i-lucide-x"
              class="size-4"
            />
          </button>
        </div>

        <div
          class="home-content min-w-0 flex-1 grid empty:hidden [&>*]:h-full"
          :inert="editing"
        >
          <component
            :is="registry.get(item.id)!.component"
            :ctx="{}"
          />
        </div>

        <!-- Right resize edge (>= 680px) -->
        <button
          v-if="editing && !isMobile"
          type="button"
          role="slider"
          class="home-edge home-edge-r"
          :class="{ 'is-active': resizing?.id === item.id && resizing.mode !== 'h' }"
          :aria-label="t('dashboard.layout.widthSlider', { name: label(item.id) })"
          :aria-valuemin="steps(item.id)[0]"
          :aria-valuemax="steps(item.id)[steps(item.id).length - 1]"
          :aria-valuenow="effectiveWidth(width, item.w)"
          :aria-valuetext="widthWords[effectiveWidth(width, item.w)]"
          @pointerdown.prevent="startResize($event, item, 'w')"
          @pointermove="dragResize($event, item)"
          @pointerup="endResize(item)"
          @pointercancel="endResize(item)"
          @lostpointercapture="endResize(item)"
          @keydown="onWidthKeydown($event, item)"
        />

        <!-- Bottom resize edge (desktop, tablet & mobile) -->
        <button
          v-if="editing"
          type="button"
          role="slider"
          class="home-edge home-edge-b"
          :class="{ 'is-active': resizing?.id === item.id && resizing.mode !== 'w' }"
          :aria-label="t('dashboard.layout.heightSlider', { name: label(item.id) })"
          aria-valuemin="0"
          aria-valuemax="2"
          :aria-valuenow="item.h ?? 0"
          :aria-valuetext="heightLabels[item.h ?? 0]"
          @pointerdown.prevent="startResize($event, item, 'h')"
          @pointermove="dragResize($event, item)"
          @pointerup="endResize(item)"
          @pointercancel="endResize(item)"
          @lostpointercapture="endResize(item)"
          @keydown="onHeightKeydown($event, item)"
        />

        <!-- Bottom-right corner resize handle (>= 680px) -->
        <button
          v-if="editing && !isMobile"
          type="button"
          tabindex="-1"
          aria-hidden="true"
          class="home-edge home-edge-c"
          :class="{ 'is-active': resizing?.id === item.id && resizing.mode === 'wh' }"
          @pointerdown.prevent="startResize($event, item, 'wh')"
          @pointermove="dragResize($event, item)"
          @pointerup="endResize(item)"
          @pointercancel="endResize(item)"
          @lostpointercapture="endResize(item)"
        />

        <!-- Live size badge during resize -->
        <span
          v-if="resizing?.id === item.id"
          data-home-size-tip
          class="absolute top-11 right-2 z-20 rounded-md bg-inverted text-inverted px-2.5 py-1 text-xs font-semibold shadow-md pointer-events-none whitespace-nowrap"
        >
          {{ sizeTooltip(item) }}
        </span>
      </div>
    </VueDraggable>

    <template v-if="editing">
      <!-- Hidden cards tray -->
      <section
        ref="trayRef"
        data-home-tray
        class="mt-6 p-4 border-2 border-dashed rounded-lg transition-colors"
        :class="moving?.trayOver ? 'border-primary bg-primary/10 text-default' : 'border-default text-muted'"
      >
        <div class="flex flex-wrap items-center gap-2">
          <span
            v-if="!hidden.length"
            class="text-sm text-muted"
          >
            {{ t('dashboard.layout.empty') }}
          </span>
          <template v-else>
            <h2 class="text-sm font-medium text-default me-1">
              {{ t('dashboard.layout.tray', { n: hidden.length }) }}
            </h2>
            <span class="text-xs text-muted me-2">
              {{ t('dashboard.layout.trayHint') }}
            </span>
            <button
              v-for="item in hidden"
              :key="item.id"
              type="button"
              :data-tray-card="item.id"
              :disabled="busy"
              class="home-tray-chip inline-flex items-center gap-1.5 rounded-full border border-default bg-default px-3 py-1.5 text-sm text-default cursor-grab active:cursor-grabbing touch-none hover:border-primary focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-2"
              :aria-label="t('dashboard.layout.show', { name: label(item.id) })"
              @pointerdown="startChipPointer($event, item.id)"
              @pointermove="moveChipPointer"
              @pointerup="finishChipPointer($event)"
              @pointercancel="finishChipPointer($event, true)"
              @click="onChipClick(item.id)"
            >
              <UIcon
                name="i-lucide-grip-vertical"
                class="size-3.5 text-muted"
              />
              <span>{{ label(item.id) }}</span>
            </button>
          </template>
        </div>
      </section>

      <!-- Floating name tag & 4px insertion bar during drag -->
      <div
        v-if="guideStyle"
        data-home-guide
        class="fixed z-50 bg-primary rounded-full pointer-events-none shadow-sm"
        :style="guideStyle"
      />
      <div
        v-if="moving"
        data-home-drag-pill
        class="fixed z-50 pointer-events-none rounded-lg border-2 border-primary bg-default px-3 py-1.5 text-sm font-semibold text-default shadow-lg whitespace-nowrap"
        :style="{ left: `${moving.x + 12}px`, top: `${moving.y + 12}px` }"
      >
        {{ moving.name }}
      </div>

      <div
        aria-live="polite"
        class="sr-only"
      >
        {{ announcement }}
      </div>

      <!-- Fixed action bar + one-line help -->
      <div
        class="fixed z-40 bottom-0 p-3 rounded-t-lg border border-default bg-default shadow-lg space-y-1.5"
        :style="{ width: width ? `${width}px` : undefined }"
      >
        <div class="flex flex-wrap items-center gap-2">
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
        <p class="text-xs text-muted">
          {{ t('dashboard.layout.help') }}
        </p>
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
.home-card {
  flex: 1 1 100%;
  scroll-margin-block: 6rem 12rem;
}

.home-card[data-h="1"] {
  min-height: 16rem;
}

.home-card[data-h="2"] {
  min-height: 24rem;
}

@container (min-width: 680px) {
  .home-card[data-w="3"],
  .home-card[data-w="4"],
  .home-card[data-w="6"] {
    flex: 6 1 calc(50% - 0.5rem);
  }

  .home-card[data-w="8"],
  .home-card[data-w="9"],
  .home-card[data-w="12"] {
    flex: 12 1 100%;
  }
}

@container (min-width: 1080px) {
  .home-card[data-w="3"] {
    flex: 3 1 calc(25% - 0.75rem);
  }

  .home-card[data-w="4"] {
    flex: 4 1 calc(33.3333% - 0.6667rem);
  }

  .home-card[data-w="6"] {
    flex: 6 1 calc(50% - 0.5rem);
  }

  .home-card[data-w="8"] {
    flex: 8 1 calc(66.6666% - 0.3334rem);
  }

  .home-card[data-w="9"] {
    flex: 9 1 calc(75% - 0.25rem);
  }

  .home-card[data-w="12"] {
    flex: 12 1 100%;
  }
}

.home-card-dragging {
  opacity: 0.35;
}

.home-edge {
  position: absolute;
  background: transparent;
  border: 0;
  padding: 0;
  z-index: 10;
  touch-action: none;
}

.home-edge::after {
  content: "";
  position: absolute;
  background: var(--ui-primary);
  border-radius: 9999px;
  opacity: 0;
  transition: opacity 0.12s ease;
}

.home-card:hover .home-edge::after,
.home-edge:focus-visible::after,
.home-edge.is-active::after {
  opacity: 0.85;
}

.home-edge:focus-visible {
  outline: 2px solid var(--ui-primary);
  outline-offset: 1px;
  border-radius: 4px;
}

.home-edit-bar {
  scroll-margin-block: 5rem 10rem;
}

.home-edge-r {
  right: -7px;
  top: 2.5rem;
  bottom: 0;
  width: 14px;
  cursor: ew-resize;
}

.home-edge-r::after {
  width: 4px;
  height: 2.75rem;
  left: 5px;
  top: calc(50% - 1.375rem);
}

.home-edge-b {
  left: 0;
  right: 0;
  bottom: -7px;
  height: 14px;
  cursor: ns-resize;
}

.home-edge-b::after {
  height: 4px;
  width: 2.75rem;
  top: 5px;
  left: calc(50% - 1.375rem);
}

.home-edge-c {
  right: -7px;
  bottom: -7px;
  width: 20px;
  height: 20px;
  z-index: 11;
  cursor: nwse-resize;
}

.home-edge-c::after {
  width: 10px;
  height: 10px;
  left: 5px;
  top: 5px;
  border-radius: 2px;
}

.home-content {
  grid-template-columns: minmax(0, 1fr);
  container-type: inline-size;
}

@container (width < 490px) {
  .home-content :deep(.sm\:grid-cols-3),
  .home-content :deep(.sm\:grid-cols-4) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .home-content :deep(h2.truncate) {
    white-space: normal;
  }
}
</style>

<style>
.home-drag-fallback {
  opacity: 0 !important;
  pointer-events: none !important;
  width: 0 !important;
  height: 0 !important;
  overflow: hidden !important;
}

body.home-drag-busy,
body.home-drag-busy * {
  user-select: none !important;
  -webkit-user-select: none !important;
}
</style>
