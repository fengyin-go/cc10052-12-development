/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
  [key: string]: unknown
}

export type MaterialItem = {
  item_id: number
  选区编码: string
  实验编码: string
  切片维度: string
  切片值: string
  人群代号: string
  人群窗口?: string
  资格状态: string
  取材有效: boolean
  可生成: boolean
  缺少分组: string[]
  差异: number | null
  差异可计算: boolean
  冲突: boolean
  冲突说明?: string
  原因?: string
  实际采用批次?: string
  可执行操作?: string[]
  当前批次?: Record<string, unknown> | null
  选择时?: Record<string, unknown>
  [key: string]: unknown
}

export type MaterialSheet = {
  ok: boolean
  选区编码: string
  实验编码: string
  切片维度: string
  人群窗口?: string
  items: MaterialItem[]
  取材有效项: number[]
  已失去资格项: number[]
  有效数量: number
  失格数量: number
  缺少分组提示: string
  可提交生成: boolean
  无法生成原因?: string
  selection?: EntryRow
}

export type Citation = {
  id?: number
  引用编号: string
  report_id: number | string
  报告编码: string
  选区编码: string
  selection_item_id: number | string
  切片值: string
  采用批次: string
  分组差异: number | null
  差异可计算: boolean
  缺少分组?: string
  采用说明?: string
  冲突说明?: string
  [key: string]: unknown
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
