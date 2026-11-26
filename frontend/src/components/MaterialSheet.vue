<template>
  <div class="material-sheet" data-testid="material-sheet">
    <div class="sheet-head">
      <div>
        <h3>报告取材单 · {{ sheet?.选区编码 ?? '' }}</h3>
        <p class="muted">
          实验 <strong>{{ sheet?.实验编码 }}</strong> · 维度
          <strong>{{ sheet?.切片维度 }}</strong> · 人群窗口 {{ sheet?.人群窗口 || '—' }}
        </p>
      </div>
      <div class="row-actions">
        <button type="button" class="btn" data-testid="refresh-material" :disabled="refreshing" @click="reload">
          {{ refreshing ? '重新筛选中…' : '重新筛选' }}
        </button>
        <span class="muted">重新筛选可取得更新后的切片结果，已生成报告的引用关系不变</span>
      </div>
    </div>

    <p v-if="loading" class="muted">正在领取可用的对照组与实验组差异…</p>
    <p v-else-if="loadError" class="error-text" data-testid="material-error">{{ loadError }}</p>

    <template v-else-if="sheet">
      <div class="material-summary">
        <span class="badge ok" data-testid="valid-count">取材有效项 {{ sheet.有效数量 }}</span>
        <span class="badge bad" data-testid="invalid-count">已失去资格 {{ sheet.失格数量 }}</span>
        <span v-if="sheet.缺少分组提示" class="badge warn" data-testid="missing-groups">
          {{ sheet.缺少分组提示 }}
        </span>
      </div>

      <div
        v-if="generateError"
        class="banner error"
        data-testid="generate-error"
      >
        <strong>未登记报告：</strong>{{ generateError }}
      </div>
      <div v-if="generateMessage" class="banner success" data-testid="generate-success">
        {{ generateMessage }}
      </div>

      <!-- 取材有效项 -->
      <section class="material-section" data-testid="valid-materials">
        <h4>取材有效项（{{ validItems.length }}）</h4>
        <article
          v-for="item in validItems"
          :key="item.item_id"
          class="material-card"
          :data-testid="`material-item-${item.item_id}`"
          :data-status="item.资格状态"
        >
          <div class="material-card-head">
            <label class="pick-check">
              <input
                type="checkbox"
                :data-testid="`include-${item.item_id}`"
                v-model="included[item.item_id]"
              />
              <strong>{{ item.切片值 }}</strong>
              <span class="muted">人群代号 {{ item.人群代号 }}</span>
            </label>
            <span class="badge" :class="statusClass(item.资格状态)" :data-testid="`material-status-${item.item_id}`">
              {{ adoptedMap[item.item_id] ? '已采用' : item.资格状态 }}
            </span>
          </div>

          <p class="material-reason">{{ item.原因 }}</p>
          <p v-if="item.冲突说明" class="conflict-note" :data-testid="`conflict-${item.item_id}`">
            ⚠ {{ item.冲突说明 }}
          </p>

          <div class="diff-line">
            <span>当前批次：
              <button type="button" class="link" :data-testid="`trace-current-${item.item_id}`"
                      @click="trace(String(item.当前批次?.['切片批次'] ?? ''))">
                {{ String(item.当前批次?.['切片批次'] ?? '—') }}
                <template v-if="item.当前批次">（v{{ item.当前批次['计数版本'] ?? 1 }}）</template>
              </button>
            </span>
            <span>真实差异：
              <strong v-if="item.差异可计算" :data-testid="`diff-${item.item_id}`">{{ item.差异 }}</strong>
              <em v-else class="null-diff" :data-testid="`diff-null-${item.item_id}`">
                不可计算（缺少{{ item.缺少分组.join('、') }}，登记为空值而非 0）
              </em>
            </span>
          </div>

          <label v-if="item.缺少分组.length" class="reason-field">
            <span>采用说明（缺组原因，必填口径已给出模板，可补充）</span>
            <textarea
              :data-testid="`reason-${item.item_id}`"
              rows="2"
              v-model="reasons[item.item_id]"
            ></textarea>
          </label>

          <div class="row-actions card-actions">
            <button
              v-for="act in quickActions(item)"
              :key="act"
              type="button"
              class="link"
              :data-testid="`quick-${item.item_id}-${act}`"
              @click="onQuickAction(item, act)"
            >{{ act === '重新筛选' ? '重新筛选此项' : act }}</button>
            <button type="button" class="link" :data-testid="`evidence-${item.item_id}`"
                    @click="$emit('evidence', item.item_id)">回到选取证据</button>
            <button type="button" class="link danger" :data-testid="`remove-${item.item_id}`"
                    @click="removeItem(item.item_id)">移出选区</button>
          </div>
        </article>
        <p v-if="!validItems.length" class="muted">暂无取材有效项。</p>
      </section>

      <!-- 已失去资格的项 -->
      <section class="material-section invalid" data-testid="invalid-materials">
        <h4>已失去资格的项（{{ invalidItems.length }}）及后续可操作状态</h4>
        <article
          v-for="item in invalidItems"
          :key="item.item_id"
          class="material-card invalid-card"
          :data-testid="`material-item-${item.item_id}`"
          :data-status="item.资格状态"
        >
          <div class="material-card-head">
            <strong>{{ item.切片值 }}</strong>
            <span class="badge bad" :data-testid="`material-status-${item.item_id}`">{{ item.资格状态 }}</span>
          </div>
          <p class="material-reason">{{ item.原因 }}</p>
          <div class="row-actions card-actions">
            <button type="button" class="link" :data-testid="`refresh-item-${item.item_id}`" @click="reload">重新筛选</button>
            <button type="button" class="link" :data-testid="`evidence-${item.item_id}`"
                    @click="$emit('evidence', item.item_id)">回到选取证据</button>
            <button type="button" class="link danger" :data-testid="`remove-${item.item_id}`"
                    @click="removeItem(item.item_id)">移出选区</button>
          </div>
        </article>
        <p v-if="!invalidItems.length" class="muted">没有失格项；选取身份与批次资格均有效。</p>
      </section>

      <div class="generate-bar">
        <span class="muted" data-testid="selection-missing-hint">{{ sheet.缺少分组提示 }}</span>
        <button
          type="button"
          class="btn primary"
          data-testid="submit-generation"
          :disabled="generating"
          @click="submit"
        ><span v-if="!generating" data-testid="generate-report">提交报告生成</span><span v-else>报告生成中…</span></button>
      </div>
    </template>

    <BatchTraceModal :batch-code="traceCode" @close="traceCode = null" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import BatchTraceModal from '@/components/BatchTraceModal.vue'
import {
  generateFromSelection,
  getSelectionMaterial,
  refreshSelection,
  removeSelectionItem,
} from '@/api/backend-service'
import type { MaterialItem, MaterialSheet } from '@/data/types'

const props = defineProps<{
  selectionId: number | string | null
  reportId?: number | null
}>()
const emit = defineEmits<{
  (e: 'generated', result: Record<string, unknown>): void
  (e: 'changed'): void
  (e: 'evidence', itemId: number): void
  (e: 'trace', batchCode: string): void
}>()

const sheet = ref<MaterialSheet | null>(null)
const loading = ref(false)
const refreshing = ref(false)
const generating = ref(false)
const loadError = ref('')
const generateError = ref('')
const generateMessage = ref('')
const included = ref<Record<number, boolean>>({})
const reasons = ref<Record<number, string>>({})
const adoptedMap = ref<Record<number, boolean>>({})
const traceCode = ref<string | null>(null)

const items = computed<MaterialItem[]>(() => sheet.value?.items ?? [])
const validItems = computed(() => items.value.filter((i) => i.取材有效))
const invalidItems = computed(() => items.value.filter((i) => !i.取材有效))

function statusClass(status: string): string {
  if (status === '取材有效' || status === '已采用') return 'ok'
  if (status.includes('缺少')) return 'warn'
  if (status.includes('更新')) return 'info'
  return 'bad'
}

function quickActions(item: MaterialItem): string[] {
  // 全局「提交报告生成」在底部统一处理，这里只保留条目级后续动作
  const acts = (item.可执行操作 ?? []).filter((a) => a !== '提交报告生成')
  return Array.from(new Set(acts))
}

function onQuickAction(item: MaterialItem, action: string) {
  if (action === '重新筛选') {
    void reload()
    return
  }
  applyQuickAction(item, action)
}

function applyQuickAction(item: MaterialItem, action: string) {
  included.value[item.item_id] = true
  if (action.includes('缺组') || item.缺少分组.length) {
    reasons.value[item.item_id] =
      reasons.value[item.item_id]
      || `该结果缺少${item.缺少分组.join('、')}样本，仅按单组结果采用；组间差异不可计算，登记为空值而非 0。`
  }
  if (action.includes('补齐')) {
    reasons.value[item.item_id] =
      reasons.value[item.item_id]
      || `选取后批次历史计数已补齐（${item.冲突说明 ?? '版本更新'}），按补齐后的真实计数采用。`
  }
  if (action === '领取差异') {
    reasons.value[item.item_id] = reasons.value[item.item_id] || '对照组/实验组样本齐全，按当前批次真实差异采用。'
  }
}

function trace(code: string) {
  if (!code) return
  traceCode.value = code
  emit('trace', code)
}

async function reload() {
  if (props.selectionId === null || props.selectionId === '') return
  refreshing.value = true
  loadError.value = ''
  try {
    const result = await refreshSelection(props.selectionId)
    if (result.material) {
      sheet.value = result.material
    } else {
      sheet.value = await getSelectionMaterial(props.selectionId)
    }
    syncLocalState()
    emit('changed')
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : '取材单刷新失败'
  } finally {
    refreshing.value = false
  }
}

async function load() {
  if (props.selectionId === null || props.selectionId === '') return
  loading.value = true
  loadError.value = ''
  generateError.value = ''
  try {
    sheet.value = await getSelectionMaterial(props.selectionId)
    syncLocalState()
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : '取材单读取失败'
  } finally {
    loading.value = false
  }
}

function syncLocalState() {
  for (const item of items.value) {
    if (included.value[item.item_id] === undefined) {
      included.value[item.item_id] = Boolean(item.可生成)
    }
    if (item.实际采用批次) adoptedMap.value[item.item_id] = true
    if (item.缺少分组.length && !reasons.value[item.item_id]) {
      reasons.value[item.item_id] =
        `该结果缺少${item.缺少分组.join('、')}样本，仅按单组结果采用；组间差异不可计算，登记为空值而非 0。`
    }
  }
}

async function removeItem(itemId: number) {
  if (props.selectionId === null) return
  try {
    await removeSelectionItem(props.selectionId, itemId)
    await load()
    emit('changed')
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : '移除失败'
  }
}

async function submit() {
  generating.value = true
  generateError.value = ''
  generateMessage.value = ''
  const decisions = items.value
    .filter((i) => included.value[i.item_id] && i.可生成)
    .map((i) => ({
      item_id: i.item_id,
      included: true,
      reason: reasons.value[i.item_id] || '',
    }))
  try {
    const sid = props.selectionId
    const numericId = sid === null || sid === '' ? undefined : Number(sid)
    const base = numericId !== undefined && !Number.isNaN(numericId)
      ? { selection_id: numericId }
      : {}
    const result = await generateFromSelection(
      props.reportId
        ? { ...base, report_id: props.reportId, decisions }
        : { ...base, decisions },
    )
    if (!result.ok) {
      generateError.value = result.message || '选区内没有合格样本，或缺少必要分组'
      if ('missing_detail' in result && result.missing_detail) {
        generateError.value = `${generateError.value}（${String(result.missing_detail)}）`
      }
      return
    }
    generateMessage.value = result.message || '报告已生成'
    for (const d of decisions) adoptedMap.value[Number(d.item_id)] = true
    emit('generated', result as unknown as Record<string, unknown>)
    await load()
    emit('changed')
  } catch (e) {
    generateError.value = e instanceof Error ? e.message : '生成请求失败'
  } finally {
    generating.value = false
  }
}

watch(() => props.selectionId, load, { immediate: true })
</script>
