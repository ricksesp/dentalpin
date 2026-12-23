<script setup lang="ts">
import { PERMISSIONS } from '~~/app/config/permissions'
import type { ApiResponse } from '~~/app/types'
import { intlLocale } from '~~/app/utils/intlLocale'

const props = defineProps<{ endpoint: string, startAdding: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const open = defineModel<boolean>('open', { required: true })

interface LabEntry {
  id: string
  amount: string
  note: string | null
  created_at: string
}

const { t, locale } = useI18n()
const api = useApi()
const { can } = usePermissions()
const canManage = computed(() => can(PERMISSIONS.reports.productionManage))
const ledger = shallowRef<{ entries: LabEntry[], total: string }>()
const editor = ref<'new' | LabEntry>()
const removing = ref<string>()
const amount = ref('')
const note = ref('')
const busy = ref(false)
const failed = ref(false)

function edit(entry: 'new' | LabEntry) {
  if (!canManage.value) return
  editor.value = entry
  removing.value = undefined
  amount.value = entry === 'new' ? '' : entry.amount
  note.value = entry === 'new' ? '' : entry.note ?? ''
}

async function load() {
  const { data } = await api.get<ApiResponse<NonNullable<typeof ledger.value>>>(props.endpoint, { errorToast: false })
  ledger.value = data
}

async function run(action: () => Promise<void>) {
  busy.value = true
  failed.value = false
  try {
    await action()
  } catch {
    failed.value = true
  } finally {
    busy.value = false
  }
}

async function save() {
  const entry = editor.value
  if (!entry || busy.value || !canManage.value) return
  await run(async () => {
    const body = { amount: String(amount.value), note: note.value.trim() || null }
    if (entry === 'new') await api.post(props.endpoint, body, { errorToast: false })
    else await api.patch(`${props.endpoint}/${entry.id}`, body, { errorToast: false })
    editor.value = undefined
    emit('changed')
    ledger.value = undefined
    await load()
  })
}

async function remove(entry: LabEntry) {
  if (!canManage.value || busy.value) return
  await run(async () => {
    await api.del(`${props.endpoint}/${entry.id}`, { errorToast: false })
    removing.value = undefined
    emit('changed')
    ledger.value = undefined
    await load()
  })
}

onMounted(() => {
  if (props.startAdding) edit('new')
  void run(load)
})
</script>

<template>
  <UModal
    v-model:open="open"
    :title="t('productionReport.labEntries')"
    :dismissible="!busy"
    :close="!busy"
  >
    <template #body>
      <div class="space-y-4">
        <UAlert
          v-if="failed"
          color="error"
          :title="t('productionReport.changeError')"
        />
        <USkeleton
          v-if="busy && !ledger"
          class="h-24"
        />
        <UButton
          v-if="failed && !ledger"
          variant="outline"
          @click="run(load)"
        >
          {{ t('productionReport.retry') }}
        </UButton>
        <template v-if="ledger">
          <div class="flex items-center justify-between gap-2">
            <p class="text-sm">
              {{ t('productionReport.labTotal') }}
              <Money
                :value="ledger.total"
                signed
                strong
                class="ms-2"
              />
            </p>
            <UButton
              v-if="canManage && !editor"
              icon="i-lucide-plus"
              :disabled="busy"
              @click="edit('new')"
            >
              {{ t('productionReport.addLab') }}
            </UButton>
          </div>
          <p
            v-if="!ledger.entries.length"
            class="text-sm text-muted"
          >
            {{ t('productionReport.noLabEntries') }}
          </p>
          <ul
            v-else
            class="divide-y divide-default rounded-md border border-default"
          >
            <li
              v-for="entry in ledger.entries"
              :key="entry.id"
              class="space-y-2 p-3"
            >
              <div class="flex flex-wrap items-start justify-between gap-2">
                <div class="min-w-0 flex-1">
                  <Money
                    :value="entry.amount"
                    signed
                    strong
                  />
                  <p
                    v-if="entry.note"
                    class="break-words text-sm"
                  >
                    {{ entry.note }}
                  </p>
                  <time
                    :datetime="entry.created_at"
                    class="text-xs text-muted"
                  >
                    {{ new Date(entry.created_at).toLocaleDateString(intlLocale(locale), { dateStyle: 'medium' }) }}
                  </time>
                </div>
                <div
                  v-if="canManage"
                  class="flex gap-1"
                >
                  <UButton
                    icon="i-lucide-pencil"
                    variant="ghost"
                    color="neutral"
                    :aria-label="t('common.edit')"
                    :title="t('common.edit')"
                    :disabled="busy"
                    @click="edit(entry)"
                  />
                  <UButton
                    icon="i-lucide-trash-2"
                    variant="ghost"
                    color="error"
                    :aria-label="t('common.delete')"
                    :title="t('common.delete')"
                    :disabled="busy"
                    @click="removing = entry.id; editor = undefined"
                  />
                </div>
              </div>
              <div
                v-if="canManage && removing === entry.id"
                class="rounded-md bg-elevated p-3 text-sm"
              >
                <p>{{ t('productionReport.confirmDeleteLab') }}</p>
                <div class="mt-2 flex gap-2">
                  <UButton
                    color="error"
                    :loading="busy"
                    @click="remove(entry)"
                  >
                    {{ t('common.delete') }}
                  </UButton>
                  <UButton
                    color="neutral"
                    variant="outline"
                    :disabled="busy"
                    @click="removing = undefined"
                  >
                    {{ t('common.cancel') }}
                  </UButton>
                </div>
              </div>
            </li>
          </ul>

          <form
            v-if="canManage && editor"
            class="space-y-3 rounded-md border border-default bg-elevated p-3"
            @submit.prevent="save"
          >
            <h3 class="font-medium">
              {{ t(editor === 'new' ? 'productionReport.addLab' : 'productionReport.editLab') }}
            </h3>
            <UFormField :label="t('productionReport.amount')">
              <UInput
                v-model="amount"
                type="number"
                step="0.01"
                min="-9999999999.99"
                max="9999999999.99"
                required
                :disabled="busy"
                class="w-full"
              />
            </UFormField>
            <UFormField
              :label="t('productionReport.labNote')"
              :help="t('productionReport.labNoteHelp')"
            >
              <UInput
                v-model="note"
                :maxlength="160"
                :disabled="busy"
                class="w-full"
              />
            </UFormField>
            <div class="flex gap-2">
              <UButton
                type="submit"
                :loading="busy"
              >
                {{ t('common.save') }}
              </UButton>
              <UButton
                color="neutral"
                variant="outline"
                :disabled="busy"
                @click="editor = undefined"
              >
                {{ t('common.cancel') }}
              </UButton>
            </div>
          </form>
        </template>
      </div>
    </template>
  </UModal>
</template>
