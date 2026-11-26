<template>
  <section class="page report-gen" data-module="report_gen" :data-testid="moduleKey">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">
          {{ meta.desc }}；按报告选区关联的实验领取可用切片差异，取材有效项、失格项与后续操作状态同单可见，
          生成时实际写入切片下钻章节，样本明细可回查切片批次，并长期保留该次引用关系。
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

    <!-- 按报告选区编制 -->
    <section class="selection-banner" data-testid="compose-banner">
      <div class="selection-banner-head">
        <div>
          <h3>按报告选区编制下钻报告</h3>
          <p class="muted">报告只读取选区关联实验的可用切片；重复生成保留该次引用，重新筛选可取更新结果。</p>
        </div>
        <div class="row-actions">
          <select v-model="composeSelectionId" class="sel-select" data-testid="compose-selection">
            <option v-for="s in selections" :key="s.id" :value="Number(s.id)">
              {{ s['选区编码'] }} · {{ s['实验编码'] }} · {{ s['切片维度'] }}
            </option>
          </select>
          <button class="btn primary" data-testid="open-sheet" type="button" @click="openComposeSheet">
            打开报告取材单
          </button>
        </div>
      </div>
    </section>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <p v-if="errorMessage" class="error-text" data-testid="page-error">{{ errorMessage }}</p>

    <table class="data-table" data-testid="report-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions wrap">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >{{ action }}</button>
            <button class="link" type="button" :data-testid="`material-${row.id}`" @click="openRowMaterial(row)">
              报告取材单
            </button>
            <button class="link" type="button" :data-testid="`detail-${row.id}`" @click="openDetail(Number(row.id))">
              查看下钻章节/引用
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">暂无{{ meta.name }}数据</td>
        </tr>
      </tbody>
    </table>

    <!-- 登记报告 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="['报告编码','实验编码','报告模板'].includes(field)" />
        </label>
        <label class="create-field">
          <span>报告选区编码（关联后按选区取材生成）</span>
          <input v-model="createValues['报告选区']" data-testid="create-报告选区" placeholder="如 RS-E1-MD-001" />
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
    <div v-if="sheetContext" class="modal-backdrop" data-testid="material-modal" @click.self="sheetContext = null">
      <div class="modal xwide-modal" role="dialog" aria-modal="true" aria-label="报告取材单">
        <div class="modal-head">
          <h3>报告编制 · 取材单</h3>
          <button type="button" class="modal-close" data-testid="material-modal-close" @click="sheetContext = null">×</button>
        </div>
        <MaterialSheet
          :selection-id="sheetContext.selectionId"
          :report-id="sheetContext.reportId"
          @generated="onGenerated"
          @changed="reload"
        />
      </div>
    </div>

    <!-- 报告详情：下钻章节 + 引用关系 -->
    <div v-if="detail" class="modal-backdrop" data-testid="report-detail-modal" @click.self="detail = null">
      <div class="modal xwide-modal" role="dialog" aria-modal="true" aria-label="报告下钻章节与引用">
        <div class="modal-head">
          <h3>报告 {{ detail.report['报告编码'] }} · 切片下钻章节</h3>
          <button type="button" class="modal-close" data-testid="detail-close" @click="detail = null">×</button>
        </div>

        <p class="muted" data-testid="detail-meta">
          实验 {{ detail.report['实验编码'] }} · 选区 {{ detail.report['报告选区'] ?? (detail.chapter?.['选区编码'] ?? '—') }}
          · 状态 {{ detail.report.status }}
        </p>

        <section v-if="detail.chapter" class="chapter" data-testid="chapter">
          <h4>{{ String(detail.chapter['章节名称'] ?? '切片下钻') }}</h4>
          <pre class="chapter-text" data-testid="chapter-text">{{ detail.chapter['章节文本'] }}</pre>

          <table class="data-table compact" data-testid="chapter-samples">
            <thead>
              <tr><th>切片值</th><th>实际采用批次（可回查）</th><th>对照组样本</th><th>实验组样本</th><th>分组差异</th><th>缺组/说明</th></tr>
            </thead>
            <tbody>
              <tr v-for="(s, idx) in (detail.chapter['条目'] as Array<Record<string, unknown>>)" :key="idx"
                  :data-testid="`chapter-row-${idx}`">
                <td>{{ s['切片值'] }}</td>
                <td>
                  <button type="button" class="link"
                          :data-testid="`trace-batch-${String(s['切片批次'])}`"
                          @click="traceCode = String(s['切片批次'])">
                    {{ s['切片批次'] }}
                  </button>
                </td>
                <td>{{ s['对照组样本数'] === null || s['对照组样本数'] === undefined ? '缺少该组' : s['对照组样本数'] }}</td>
                <td>{{ s['实验组样本数'] === null || s['实验组样本数'] === undefined ? '缺少该组' : s['实验组样本数'] }}</td>
                <td>
                  <strong v-if="s['差异可计算']">{{ String(s['分组差异']) }}</strong>
                  <em v-else class="null-diff">空值（非差异 0）：{{ s['缺少分组'] ? `缺少${s['缺少分组']}` : '不可计算' }}</em>
                </td>
                <td class="muted">{{ s['缺少分组'] ? `缺少${s['缺少分组']}` : '双组齐全' }}</td>
              </tr>
            </tbody>
          </table>
        </section>
        <p v-else class="muted" data-testid="no-chapter">该报告尚未生成下钻章节；请先在取材单中提交生成。</p>

        <h4>本次报告保留的引用关系（{{ detail.citations.length }}）</h4>
        <table class="data-table compact" data-testid="citations-table">
          <thead>
            <tr><th>引用编号</th><th>切片值</th><th>选择时批次</th><th>实际采用批次</th><th>差异</th><th>说明/冲突</th></tr>
          </thead>
          <tbody>
            <tr v-for="c in detail.citations" :key="String(c.id ?? c['引用编号'])"
                :data-testid="`citation-${String(c.id ?? c['引用编号'])}`">
              <td>{{ c['引用编号'] }}</td>
              <td>{{ c['切片值'] }}</td>
              <td>{{ c['选择时批次'] }}(v{{ String(c['选择时版本'] ?? 1) }})</td>
              <td>
                <button type="button" class="link"
                        :data-testid="`citation-batch-${String(c.id ?? c['引用编号'])}`"
                        @click="traceCode = String(c['采用批次'])">
                  {{ c['采用批次'] }}
                </button>
              </td>
              <td>
                <span v-if="c['差异可计算']">{{ String(c['分组差异']) }}</span>
                <em v-else class="null-diff">null（缺{{ c['缺少分组'] }}，非0）</em>
              </td>
              <td class="muted">
                <span>{{ c['采用说明'] }}</span>
                <span v-if="c['冲突说明']" class="conflict-note">{{ c['冲突说明'] }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <BatchTraceModal :batch-code="traceCode" @close="traceCode = null" />

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import BatchTraceModal from '@/components/BatchTraceModal.vue'
import MaterialSheet from '@/components/MaterialSheet.vue'
import {
  createEntry,
  downloadEntries,
  getReportDetail,
  listEntries,
  listReportSelections,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { Citation, EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)

const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

const selections = ref<EntryRow[]>([])
const composeSelectionId = ref<number | null>(1)
const sheetContext = ref<{ selectionId: number | string; reportId?: number | null } | null>(null)

const detail = ref<{
  report: EntryRow
  citations: Citation[]
  chapter: Record<string, unknown> | null
} | null>(null)
const traceCode = ref<string | null>(null)

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((r) => r.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((r) => r.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '业务列表读取失败'
  }
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((f) => [f, '']))
  createValues.value['报告选区'] = 'RS-E1-MD-001'
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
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
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
    if (action.includes('生成') && result.entry && (result.entry as EntryRow)['下钻章节']) {
      await openDetail(Number(row.id))
    }
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '操作失败'
  }
}

async function loadSelections() {
  try {
    const payload = await listReportSelections()
    selections.value = payload.items
    if (composeSelectionId.value === null && selections.value[0]) {
      composeSelectionId.value = Number(selections.value[0].id)
    }
  } catch {
    /* ignore */
  }
}

function openComposeSheet() {
  if (composeSelectionId.value === null) return
  sheetContext.value = { selectionId: composeSelectionId.value, reportId: null }
}

function selectionIdByCode(code: unknown): number | string | null {
  const key = String(code ?? '')
  const found = selections.value.find((s) => String(s['选区编码']) === key)
  return found ? Number(found.id) : key || null
}

function openRowMaterial(row: EntryRow) {
  const code = row['报告选区']
  const sid = selectionIdByCode(code)
  if (sid === null) {
    errorMessage.value = `报告 ${row['报告编码']} 未关联报告选区，请在登记时填写报告选区编码`
    return
  }
  // 若拿到的是 code 字符串，MaterialSheet 目前按 id 请求；支持 code 路径：
  sheetContext.value = { selectionId: sid, reportId: Number(row.id) }
}

async function openDetail(id: number) {
  try {
    detail.value = await getReportDetail(id)
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '报告详情读取失败'
  }
}

async function onGenerated(result: Record<string, unknown>) {
  await reload()
  const report = result['report'] as EntryRow | undefined
  if (report?.id !== undefined) {
    await openDetail(Number(report.id))
    sheetContext.value = null
  }
}

onMounted(() => {
  void reload()
  void loadSelections()
})
</script>
