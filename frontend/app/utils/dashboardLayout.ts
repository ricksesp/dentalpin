import type { DashboardWidth, SlotEntry } from '~/composables/useModuleSlots'

export interface DashboardItem {
  id: string
  w: DashboardWidth
}

export interface DashboardLayout {
  version: 2
  items: DashboardItem[]
  hidden: string[]
}

export interface LegacyLayout {
  version: 1
  order: string[]
  hidden: string[]
}

export const onboardingId = 'host.dashboard.onboarding'
const sizes: DashboardWidth[] = [4, 6, 8, 12]

function validIds(value: unknown): value is string[] {
  return Array.isArray(value) && value.length <= 60
    && value.every(id => typeof id === 'string' && /^[a-zA-Z0-9_.-]{1,100}$/.test(id))
    && new Set(value).size === value.length
}

export function readDashboardLayout(value: unknown): DashboardLayout | LegacyLayout | undefined {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return
  const saved = value as DashboardLayout | LegacyLayout
  if (!validIds(saved.hidden)) return
  if (saved.version === 1 && validIds(saved.order)) return saved
  if (saved.version === 2 && Array.isArray(saved.items) && saved.items.length <= 60
    && saved.items.every(item => sizes.includes(item?.w))
    && validIds(saved.items.map(item => item.id))) return saved
}

type HomeSlot = Pick<SlotEntry, 'id' | 'component' | 'labelKey' | 'defaultWidth' | 'minWidth'>

export function dashboardCards(blocks: Record<string, HomeSlot[]>) {
  return Object.entries(blocks).flatMap(([block, entries]) => entries
    .filter(entry => entry.id !== onboardingId)
    .map((entry) => {
      const minWidth = entry.minWidth ?? (block === 'timeline' ? 8 : 4)
      const width = entry.defaultWidth ?? (block === 'timeline' ? 12 : block === 'hero' ? 4 : 6)
      const defaultWidth = width < minWidth ? minWidth : width
      return { ...entry, block, minWidth, defaultWidth }
    }))
}

export type DashboardCard = ReturnType<typeof dashboardCards>[number]

// Entries arrive permission-filtered. Keep unseen items in the payload, never in the grid.
export function buildDashboardLayout(cards: DashboardCard[], saved?: DashboardLayout | LegacyLayout): DashboardLayout {
  const byId = new Map(cards.map(card => [card.id, card]))
  const items: DashboardItem[] = []
  if (saved?.version === 1) {
    // v1 ranks were scoped to each block, even when the stored list interleaved them.
    const rank = (id: string) => saved.order.includes(id) ? saved.order.indexOf(id) : Infinity
    const blocks = [...new Set(cards.map(card => card.block))]
    cards = blocks.flatMap(block => cards.filter(card => card.block === block)
      .sort((a, b) => rank(a.id) - rank(b.id)))
  } else if (saved) {
    for (const { id, w } of saved.items) {
      if (id === onboardingId) continue
      const min = byId.get(id)?.minWidth
      items.push({ id, w: min && w < min ? min : w })
    }
  }
  const known = new Set(items.map(item => item.id))
  for (const card of cards) {
    if (!known.has(card.id)) items.push({ id: card.id, w: card.defaultWidth })
  }
  if (saved?.version === 1) {
    for (const id of saved.order) {
      if (!byId.has(id) && id !== onboardingId) items.push({ id, w: 6 })
    }
  }
  return { version: 2, items, hidden: saved?.hidden.filter(id => id !== onboardingId) ?? [] }
}

export function widthSteps(container: number, min: DashboardWidth) {
  const steps: DashboardWidth[] = container >= 680 && container < 1080 ? [6, 12] : sizes
  return steps.filter(w => w >= min)
}

export function nearestWidth(steps: DashboardWidth[], raw: number) {
  return steps.reduce((best, w) => Math.abs(w - raw) < Math.abs(best - raw) ? w : best)
}
