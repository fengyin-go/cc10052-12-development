import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  Citation,
  EntryRow,
  MaterialSheet,
  OverviewResult,
  PageResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---------- 报告选区工作室：区间检索 / 跨页选取 / 取材单 / 引用 ----------

async function postJson<T = ActionResult>(path: string, body: unknown = {}): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as T
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    let detail = `接口返回 ${response.status}`
    try {
      const data = await response.json()
      detail = data?.detail || data?.message || detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

export async function runActionWithPayload(
  key: string,
  id: number,
  payload: Record<string, unknown>,
): Promise<ActionResult> {
  return await postJson<ActionResult>(`/api/${key}/${id}/actions`, payload)
}

export type SliceQuery = Record<string, string | number | undefined>

export async function searchSlices(query: SliceQuery): Promise<PageResult> {
  const params = new URLSearchParams()
  Object.entries(query).forEach(([k, v]) => {
    if (v !== undefined && v !== '') params.set(k, String(v))
  })
  return await getJson<PageResult>(`/api/segment_slice/search?${params.toString()}`)
}

export async function listReportSelections(): Promise<PageResult> {
  return await getJson<PageResult>('/api/report_selection?size=200')
}

export async function getSelectionDetail(id: number | string): Promise<{
  ok: boolean
  selection: EntryRow
  items: EntryRow[]
  material: MaterialSheet
  citations: Citation[]
}> {
  return await getJson(`/api/report_selection/${id}/detail`)
}

export async function getSelectionMaterial(id: number | string): Promise<MaterialSheet> {
  return await getJson<MaterialSheet>(`/api/report_selection/${id}/material`)
}

export async function getSelectionEvidence(id: number | string): Promise<{
  ok: boolean
  selection: EntryRow
  evidence: Array<Record<string, unknown>>
}> {
  return await getJson(`/api/report_selection/${id}/evidence`)
}

export async function addSelectionItems(
  selectionId: number | string,
  sliceIds: number[],
): Promise<ActionResult & { items?: EntryRow[] }> {
  return await postJson(`/api/report_selection/${selectionId}/items`, { slice_ids: sliceIds })
}

export async function createReportSelection(payload: {
  实验编码: string
  切片维度: string
  人群窗口?: string
  slice_ids?: number[]
}): Promise<ActionResult & { selection?: EntryRow }> {
  return await postJson('/api/report_selection/create', payload)
}

export async function removeSelectionItem(
  selectionId: number | string,
  itemId: number | string,
): Promise<ActionResult> {
  const response = await request(`/api/report_selection/${selectionId}/items/${itemId}`, {
    method: 'DELETE',
  })
  return (await response.json()) as ActionResult
}

export async function refreshSelection(
  selectionId: number | string,
): Promise<ActionResult & { material?: MaterialSheet }> {
  return await postJson(`/api/report_selection/${selectionId}/refresh`)
}

export async function getReportMaterial(reportId: number | string): Promise<MaterialSheet> {
  return await getJson<MaterialSheet>(`/api/report_gen/${reportId}/material`)
}

export async function getReportDetail(reportId: number | string): Promise<{
  ok: boolean
  report: EntryRow
  citations: Citation[]
  chapter: Record<string, unknown> | null
}> {
  return await getJson(`/api/report_gen/${reportId}/detail`)
}

export async function generateFromSelection(payload: {
  selection_id?: number
  selection_code?: string
  report_id?: number
  decisions?: Array<Record<string, unknown>>
}): Promise<ActionResult & { report?: EntryRow; citations?: Citation[]; chapter?: Record<string, unknown> }> {
  return await postJson('/api/report_gen/generate_from_selection', payload)
}

export async function getSliceBatch(batchCode: string): Promise<{
  ok: boolean
  batch: EntryRow
  分组汇总: EntryRow[]
  样本明细: EntryRow[]
  被报告引用: Array<Record<string, unknown>>
}> {
  return await getJson(`/api/segment_slice/batch/${encodeURIComponent(batchCode)}`)
}
