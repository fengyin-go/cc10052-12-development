<template>
  <section class="page slice-studio" data-module="segment_slice" :data-testid="moduleKey">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">
          {{ meta.desc }}；支持实验/维度确认后的区间检索、跨页选取与报告选区取材，
          已选择结果与当前查询分开保留，取材单可回到选取证据。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <!-- 报告选区：已加入的两行（待比较 / 已登记采用批次） -->
    <section class="selection-banner" data-testid="selection-banner">
      <div class="selection-banner-head">
        <div>
          <h3>报告选区 · {{ activeSelection?.['选区编码'] ?? '未选择' }}</h3>
          <p class="muted" data-testid="selection-anchor">
            实验 {{ activeSelection?.['实验编码'] ?? '—' }} · 维度
            {{ activeSelection?.['切片维度'] ?? '—' }} · 人群窗口
            {{ activeSelection?.['人群窗口'] ?? '—' }}
            <span class="identity-rule">（合并差异前强制校验同实验、同维度；另一实验的同名人群代号不会并入）</span>
          </p>
        </div>
        <div class="row-actions">
          <select
            class="sel-select"
            data-testid="selection-switch"
            :value="activeSelectionId ?? ''"
            @change="switchSelection(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="s in selections" :key="s.id" :value="s.id">{{ s['选区编码'] }} · {{ s['选区名称'] }}</option>
          </select>
          <button class="btn ghost" data-testid="create-selection" type="button" @click="createEmptySelection">
            按筛选实验/维度新建选区
          </button>
          <button class="btn" data-testid="open-material" type="button" @click="showMaterial = true">
            打开报告取材单
          </button>
          <button v-if="!showMaterial" class="btn primary" data-testid="quick-generate" type="button" :disabled="quickGenerating" @click="quickGenerate">
            {{ quickGenerating ? '提交中…' : '用这两行选区提交报告生成' }}
          </button>
        </div>
      </div>

      <p v-if="quickMessage" class="banner success" data-testid="quick-generate-message">
        {{ quickMessage }}
        <RouterLink class="link" to="/report_gen">前往报告生成器查看下钻章节 →</RouterLink>
      </p>
      <p v-if="quickError" class="banner error" data-testid="quick-generate-error">{{ quickError }}</p>

      <ul class="selection-chip-list" data-testid="selection-items">
        <li
          v-for="item in persistedItems"
          :key="String(item.id)"
          class="selection-chip"
          :data-testid="`selection-item-${item.id}`"
          :data-status="String(item['资格状态'] ?? item.status)"
        >
          <strong>{{ item['切片值'] }}</strong>
          <span class="muted">{{ item['实验编码'] }}/{{ item['切片维度'] }} · 选择时 {{ item['选择时批次'] }}(v{{ item['选择时版本'] }})</span>
          <span class="badge" :class="item['实际采用批次'] ? 'ok' : 'warn'">
            {{ item['实际采用批次'] ? `已采用 ${item['实际采用批次']}` : (item['登记状态'] || '待比较') }}
          </span>
          <button type="button" class="link" :data-testid="`selection-evidence-${item.id}`" @click="openEvidence(Number(item.id))">
            重新打开选择时的切片
          </button>
        </li>
      </ul>
    </section>

    <!-- 通用筛选 -->
    <form class="filter-bar" @submit.prevent="reload(1)">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <!-- 区间检索 -->
    <form class="interval-bar" data-testid="interval-bar" @submit.prevent="reload(1)">
      <span class="interval-title">区间检索：</span>
      <label class="filter-item">
        <span>窗口日期起</span>
        <input v-model="rangeStart" type="date" data-testid="range-start" />
      </label>
      <label class="filter-item">
        <span>窗口日期止</span>
        <input v-model="rangeEnd" type="date" data-testid="range-end" />
      </label>
      <label class="filter-item">
        <span>差异下限</span>
        <input v-model="diffMin" type="number" step="0.001" data-testid="diff-min" placeholder="如 0" />
      </label>
      <label class="filter-item">
        <span>差异上限</span>
        <input v-model="diffMax" type="number" step="0.001" data-testid="diff-max" placeholder="如 0.1" />
      </label>
      <button class="btn" data-testid="interval-search" type="submit">
        <span data-testid="range-search">区间检索</span>
      </button>
      <span class="muted">空差异（缺组/未补齐）不会被当作 0 参与区间匹配</span>
    </form>

    <!-- 跨页已选择结果：与当前查询区分开 -->
    <section class="picked-bar" data-testid="selected-results">
      <div class="picked-head">
        <strong data-testid="cross-page-title">跨页选取 · 已选择的结果（{{ pickedRows.length }}，翻页/改筛选保留）</strong>
        <div class="row-actions">
          <button class="btn primary" data-testid="add-picked-to-selection" type="button" @click="addPicked">
            <span data-testid="add-to-selection">加入报告选区</span>
          </button>
          <button class="btn ghost" data-testid="clear-picked" type="button" @click="picked = new Map()">清空已选</button>
        </div>
      </div>
      <ul v-if="pickedRows.length" class="picked-list">
        <li v-for="row in pickedRows" :key="row.id" :data-testid="`picked-${row.id}`">
          <label>
            <input type="checkbox" checked :data-testid="`picked-check-${row.id}`" @change="togglePick(row)" />
            {{ row['实验编码'] }} / {{ row['切片维度'] }} / {{ row['切片值'] }}
            <span class="muted">{{ row['切片批次'] }}</span>
          </label>
        </li>
      </ul>
      <p v-else class="muted">尚未跨页勾选切片；在下方「当前查询结果」勾选后可跨页保留。</p>
    </section>

    <p v-if="errorMessage" class="error-text" data-testid="page-error">{{ errorMessage }}</p>
    <p v-if="actionMessage" class="inline-message" data-testid="action-message">{{ actionMessage }}</p>

    <!-- 当前查询结果 -->
    <h3 class="table-title">当前查询结果</h3>
    <table class="data-table" data-testid="slice-table">
      <thead>
        <tr>
          <th class="check-col">
            <input
              type="checkbox"
              data-testid="pick-page-all"
              :checked="allPagePicked"
              :aria-label="'全选本页'"
              @change="togglePage"
            />
          </th>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>组计数（对/实 样本）</th>
          <th>窗口</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td class="check-col">
            <input
              type="checkbox"
              :data-testid="`pick-${row.id}`"
              :aria-label="`选择切片 ${row['实验编码']} ${row['切片维度']} ${row['切片值']}`"
              :checked="picked.has(Number(row.id))"
              @change="togglePick(row)"
            />
          </td>
          <td v-for="column in meta.fields" :key="column">
            <template v-if="column === '分组差异'">
              <span v-if="row['差异数值'] === null || row['差异数值'] === undefined || row['差异数值'] === ''" class="null-diff">
                空（非0）
              </span>
              <template v-else>{{ row[column] }}</template>
            </template>
            <template v-else>{{ row[column] ?? '—' }}</template>
          </td>
          <td class="count-cell">
            {{ row['对照组样本数'] === null || row['对照组样本数'] === undefined || row['对照组样本数'] === '' ? '缺对照' : row['对照组样本数'] }}
            /
            {{ row['实验组样本数'] === null || row['实验组样本数'] === undefined || row['实验组样本数'] === '' ? '缺实验' : row['实验组样本数'] }}
          </td>
          <td>{{ row['人群窗口'] || '—' }}</td>
          <td>
            {{ row.status }}
            <span v-if="row['历史计数状态'] === '待补齐'" class="badge warn">历史计数待补齐</span>
          </td>
          <td class="row-actions wrap">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >{{ action }}</button>
            <button
              class="link"
              type="button"
              :data-testid="`action-${row.id}-补齐历史计数`"
              @click="runAction('补齐历史计数', row)"
            >补齐历史计数</button>
            <button
              class="link"
              type="button"
              :data-testid="`action-${row.id}-加入选区`"
              @click="addSingle(row)"
            >加入选区</button>
            <button
              class="link"
              type="button"
              :data-testid="`action-${row.id}-批次明细`"
              @click="traceCode = String(row['切片批次'])"
            >批次明细</button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 4" class="empty-state">暂无符合区间/筛选条件的切片</td>
        </tr>
      </tbody>
    </table>

    <div class="pagination" data-testid="pagination">
      <label class="page-size">
        每页
        <select data-testid="page-size" :value="size" @change="changeSize(Number(($event.target as HTMLSelectElement).value))">
          <option :value="5">5</option>
          <option :value="10">10</option>
          <option :value="20">20</option>
          <option :value="50">50</option>
        </select>
        条
      </label>
      <button class="btn" type="button" data-testid="prev-page" :disabled="page <= 1" @click="reload(page - 1)">上一页</button>
      <span data-testid="page-info">第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条</span>
      <button class="btn" type="button" data-testid="next-page" :disabled="page >= totalPages" @click="reload(page + 1)">下一页</button>
    </div>

    <!-- 登记弹窗（保留通用 testid 与提交流程） -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 取材单弹窗 -->
    <div v-if="showMaterial" class="modal-backdrop" data-testid="material-modal" @click.self="showMaterial = false">
      <div class="modal xwide-modal" role="dialog" aria-modal="true" aria-label="报告取材单">
        <div class="modal-head">
          <h3>报告编制 · 取材单</h3>
          <button type="button" class="modal-close" data-testid="material-modal-close" @click="showMaterial = false">×</button>
        </div>
        <MaterialSheet
          v-if="activeSelectionId !== null"
          :selection-id="activeSelectionId"
          @changed="loadSelectionDetail"
          @evidence="openEvidence"
        />
      </div>
    </div>

    <!-- 选取证据弹窗：重新打开选择时的切片 -->
    <div v-if="evidenceData" class="modal-backdrop" data-testid="evidence-modal" @click.self="evidenceData = null">
      <div class="modal wide-modal" role="dialog" aria-modal="true" aria-label="选取证据">
        <div class="modal-head">
          <h3>选取证据 · 选择时的切片</h3>
          <button type="button" class="modal-close" data-testid="evidence-close" @click="evidenceData = null">×</button>
        </div>
        <p class="muted">原选区与选择时快照保持不变；当前批次列展示重新筛选后的最新结果。</p>
        <div
          v-for="ev in evidenceData.evidence"
          :key="String((ev.item as EntryRow).id)"
          class="evidence-card"
          :data-testid="`evidence-card-${(ev.item as EntryRow).id}`"
        >
          <h4>{{ String((ev.item as EntryRow)['切片值']) }}
            <span class="muted">{{ String((ev.item as EntryRow)['实验编码']) }}/{{ String((ev.item as EntryRow)['切片维度']) }}</span>
          </h4>
          <div class="evidence-grid">
            <div>
              <strong>选择时登记</strong>
              <p>批次：{{ String(ev['选择时的切片']?.['切片批次'] ?? '') }}（v{{ String(ev['选择时的切片']?.['计数版本'] ?? 1) }}）</p>
              <p>差异：{{ ev['选择时的切片']?.['分组差异'] === null || ev['选择时的切片']?.['分组差异'] === undefined ? '空（未计算，非0）' : String(ev['选择时的切片']?.['分组差异']) }}</p>
            </div>
            <div>
              <strong>当前重新筛选</strong>
              <p>
                当前批次：{{ String((ev['当前评估'] as Record<string, unknown>)?.['当前批次'] ? ((ev['当前评估'] as any)['当前批次']['切片批次']) : '—') }}
                （v{{ String((ev['当前评估'] as any)?.['当前批次']?.['计数版本'] ?? '?') }}）
              </p>
              <p>资格：{{ String((ev['当前评估'] as Record<string, unknown>)?.['资格状态'] ?? '') }}</p>
              <p>{{ String((ev['当前评估'] as Record<string, unknown>)?.['原因'] ?? '') }}</p>
              <button
                type="button" class="link"
                :data-testid="`evidence-trace-${(ev.item as EntryRow).id}`"
                @click="traceCode = String((ev.item as EntryRow)['选择时批次'] ?? '')"
              >回查选择时批次样本明细</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <BatchTraceModal :batch-code="traceCode" @close="traceCode = null" />

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BatchTraceModal from '@/components/BatchTraceModal.vue'
import MaterialSheet from '@/components/MaterialSheet.vue'
import {
  addSelectionItems,
  createEntry,
  createReportSelection,
  downloadEntries,
  generateFromSelection,
  getSelectionDetail,
  getSelectionEvidence,
  listReportSelections,
  moduleMeta,
  runAction as applyAction,
  runActionWithPayload,
  searchSlices,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)

const rows = ref<EntryRow[]>([])
const total = ref(0)
const page = ref(1)
const size = ref(10)
const errorMessage = ref('')
const actionMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const rangeStart = ref('')
const rangeEnd = ref('')
const diffMin = ref('')
const diffMax = ref('')

const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

const picked = ref<Map<number, EntryRow>>(new Map())
const pickedRows = computed(() => Array.from(picked.value.values()))
const allPagePicked = computed(
  () => rows.value.length > 0 && rows.value.every((r) => picked.value.has(Number(r.id))),
)

const selections = ref<EntryRow[]>([])
const activeSelectionId = ref<number | null>(1)
const activeSelection = ref<EntryRow | null>(null)
const persistedItems = ref<EntryRow[]>([])
const showMaterial = ref(false)
// 证据结构含选择时快照/当前评估等嵌套字段，模板内按中文键直接读取，使用宽松 any[]
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const evidenceData = ref<{ evidence: any[] } | null>(null)
const traceCode = ref<string | null>(null)
const quickGenerating = ref(false)
const quickMessage = ref('')
const quickError = ref('')

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / size.value)))
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((r) => r.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((r) => r.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])

async function reload(targetPage?: number) {
  if (targetPage) page.value = targetPage
  errorMessage.value = ''
  try {
    const searched = await searchSlices({
      ...filters.value,
      start: rangeStart.value || undefined,
      end: rangeEnd.value || undefined,
      diff_min: diffMin.value || undefined,
      diff_max: diffMax.value || undefined,
      page: page.value,
      size: size.value,
    })
    rows.value = searched.items
    total.value = searched.total
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '业务列表读取失败'
  }
}

function resetFilters() {
  filters.value = {}
  rangeStart.value = ''
  rangeEnd.value = ''
  diffMin.value = ''
  diffMax.value = ''
  void reload(1)
}

function changeSize(next: number) {
  size.value = next
  void reload(1)
}

function togglePick(row: EntryRow) {
  const next = new Map(picked.value)
  const id = Number(row.id)
  if (next.has(id)) next.delete(id)
  else next.set(id, row)
  picked.value = next
}

function togglePage() {
  const next = new Map(picked.value)
  if (allPagePicked.value) {
    rows.value.forEach((r) => next.delete(Number(r.id)))
  } else {
    rows.value.forEach((r) => next.set(Number(r.id), r))
  }
  picked.value = next
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((f) => [f, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  actionMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    actionMessage.value = result.message
    if (action.includes('加入选区')) {
      await loadSelections()
    }
    await reload()
    await loadSelectionDetail()
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '操作失败'
  }
}

async function addSingle(row: EntryRow) {
  errorMessage.value = ''
  actionMessage.value = ''
  try {
    // 行内「加入选区」始终加入当前打开的活动选区，
    // 由后端按选区锚点校验同实验/同维度，拒绝跨实验同名人群代号。
    const result = await runActionWithPayload(meta.key, Number(row.id), {
      action: '加入选区',
      selection_id: activeSelectionId.value ?? undefined,
    })
    if (!result.ok) throw new Error(result.message)
    actionMessage.value = result.message
    await loadSelections()
    await loadSelectionDetail()
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '加入选区失败'
  }
}

async function loadSelections() {
  try {
    const payload = await listReportSelections()
    selections.value = payload.items
    if (activeSelectionId.value === null && selections.value[0]) {
      activeSelectionId.value = Number(selections.value[0].id)
    }
    await loadSelectionDetail()
  } catch {
    /* 选区为增强能力，缺失时不阻塞切片表 */
  }
}

async function loadSelectionDetail() {
  if (activeSelectionId.value === null) return
  try {
    const detail = await getSelectionDetail(activeSelectionId.value)
    activeSelection.value = detail.selection
    persistedItems.value = detail.items
  } catch {
    /* ignore */
  }
}

function switchSelection(rawId: string) {
  activeSelectionId.value = Number(rawId)
  void loadSelectionDetail()
}

async function addPicked() {
  errorMessage.value = ''
  actionMessage.value = ''
  if (!pickedRows.value.length) return
  const ids = pickedRows.value.map((r) => Number(r.id))

  // 一个选区只能容纳同一实验 + 同一维度的切片差异
  const anchors = new Set(
    pickedRows.value.map((r) => `${String(r['实验编码'])}||${String(r['切片维度'])}`),
  )
  if (anchors.size > 1) {
    errorMessage.value = '一次加入选区的行必须属于同一实验且同一切片维度，请分批加入'
    return
  }
  const [exp, dimension] = Array.from(anchors)[0].split('||')
  const anchorMatches =
    activeSelection.value
    && String(activeSelection.value['实验编码']) === exp
    && String(activeSelection.value['切片维度']) === dimension

  try {
    if (!activeSelectionId.value || !anchorMatches) {
      // 与当前选区锚点不同：为该实验/维度建立新选区并切换，绝不混入原 E1 选区
      const created = await createReportSelection({
        实验编码: exp,
        切片维度: dimension,
        人群窗口: String(pickedRows.value[0]?.['人群窗口'] ?? ''),
        slice_ids: ids,
      })
      if (!created.ok) {
        errorMessage.value = created.message
        return
      }
      actionMessage.value = created.message
      const code = (created.selection as EntryRow | undefined)?.['选区编码']
      await loadSelections()
      const fresh = selections.value.find((s) => s['选区编码'] === code)
      if (fresh) activeSelectionId.value = Number(fresh.id)
      await loadSelectionDetail()
    } else {
      const result = await addSelectionItems(activeSelectionId.value, ids)
      if (!result.ok) {
        errorMessage.value = result.message
        return
      }
      actionMessage.value = result.message
      await loadSelectionDetail()
    }
    picked.value = new Map()
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '加入选区失败'
  }
}

async function createEmptySelection() {
  const exp = filters.value['实验编码']?.trim()
  const dimension = filters.value['切片维度']?.trim()
  if (!exp || !dimension) {
    errorMessage.value = '新建选区前，请先在筛选框填写实验编码与切片维度'
    return
  }
  try {
    const created = await createReportSelection({ 实验编码: exp, 切片维度: dimension })
    if (!created.ok) {
      errorMessage.value = created.message
      return
    }
    actionMessage.value = created.message
    await loadSelections()
    const code = (created.selection as EntryRow | undefined)?.['选区编码']
    const fresh = selections.value.find((s) => s['选区编码'] === code)
    if (fresh) activeSelectionId.value = Number(fresh.id)
    await loadSelectionDetail()
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '新建选区失败'
  }
}

async function quickGenerate() {
  if (activeSelectionId.value === null) return
  quickGenerating.value = true
  quickMessage.value = ''
  quickError.value = ''
  try {
    const result = await generateFromSelection({ selection_id: activeSelectionId.value })
    if (!result.ok) {
      quickError.value = result.message
      return
    }
    quickMessage.value = result.message
    await loadSelectionDetail()
  } catch (e) {
    quickError.value = e instanceof Error ? e.message : '生成失败'
  } finally {
    quickGenerating.value = false
  }
}

async function openEvidence(itemId: number) {
  if (activeSelectionId.value === null) return
  try {
    evidenceData.value = await getSelectionEvidence(activeSelectionId.value)
    // 打开后定位到对应证据卡片
    requestAnimationFrame(() => {
      document.querySelector(`[data-testid="evidence-card-${itemId}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    })
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '选取证据读取失败'
  }
}

onMounted(() => {
  void reload(1)
  void loadSelections()
})
</script>
