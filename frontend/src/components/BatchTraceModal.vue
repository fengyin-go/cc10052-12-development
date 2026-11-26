<template>
  <div v-if="batchCode" class="modal-backdrop" data-testid="batch-modal" @click.self="$emit('close')">
    <div class="modal wide-modal" role="dialog" aria-modal="true" aria-label="切片批次样本明细回查">
      <div class="modal-head">
        <h3>切片批次明细 · 样本回查</h3>
        <button type="button" class="modal-close" data-testid="batch-modal-close" @click="$emit('close')">×</button>
      </div>

      <p v-if="loading" class="muted">正在读取批次 {{ batchCode }} …</p>
      <p v-else-if="error" class="error-text" data-testid="batch-error">{{ error }}</p>

      <template v-else-if="detail">
        <div class="trace-meta" data-testid="batch-meta">
          <span>切片批次：<strong data-testid="batch-code">{{ batchCode }}</strong></span>
          <span>实验编码：{{ detail.batch['实验编码'] }}</span>
          <span>切片维度：{{ detail.batch['切片维度'] }}</span>
          <span>切片值：{{ detail.batch['切片值'] }}</span>
          <span>人群窗口：{{ detail.batch['人群窗口'] }}</span>
          <span>计数版本：v{{ detail.batch['计数版本'] ?? 1 }}</span>
        </div>

        <h4>分组汇总</h4>
        <table class="data-table compact" data-testid="batch-group-summary">
          <thead>
            <tr><th>分组</th><th>样本数</th><th>指标合计</th><th>指标均值</th></tr>
          </thead>
          <tbody>
            <tr v-for="g in detail['分组汇总']" :key="String(g['分组名称'])">
              <td>{{ g['分组名称'] }}</td>
              <td>{{ g['样本数'] === null || g['样本数'] === undefined || g['样本数'] === '' ? '缺少该组' : g['样本数'] }}</td>
              <td>{{ g['指标合计'] ?? '—' }}</td>
              <td>{{ g['指标均值'] === null || g['指标均值'] === undefined ? '不可计算' : g['指标均值'] }}</td>
            </tr>
          </tbody>
        </table>

        <h4>样本明细（可回查切片批次 {{ batchCode }}）</h4>
        <table class="data-table compact" data-testid="batch-samples">
          <thead>
            <tr><th>用户标识</th><th>分组名称</th><th>指标值</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in detail['样本明细']" :key="String(s.id)" :data-testid="`sample-${s.id}`">
              <td>{{ s['用户标识'] }}</td>
              <td>{{ s['分组名称'] }}</td>
              <td>{{ s['指标值'] }}</td>
            </tr>
            <tr v-if="!detail['样本明细'].length">
              <td colspan="3" class="empty-state">该批次暂无用户级样本明细，可依据分组汇总核对计数</td>
            </tr>
          </tbody>
        </table>

        <h4>被报告引用</h4>
        <ul class="ref-list" data-testid="batch-used-by">
          <li v-for="(u, idx) in detail['被报告引用']" :key="idx">
            {{ u['报告编码'] }} · 引用 {{ u['引用编号'] }}
          </li>
          <li v-if="!detail['被报告引用'].length" class="muted">尚未被已生成报告采用</li>
        </ul>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'

import { getSliceBatch } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ batchCode: string | null }>()
defineEmits<{ (e: 'close'): void }>()

const detail = ref<{
  batch: EntryRow
  分组汇总: EntryRow[]
  样本明细: EntryRow[]
  被报告引用: Array<Record<string, unknown>>
} | null>(null)
const loading = ref(false)
const error = ref('')

watch(
  () => props.batchCode,
  async (code) => {
    detail.value = null
    error.value = ''
    if (!code) return
    loading.value = true
    try {
      detail.value = await getSliceBatch(code)
    } catch (e) {
      error.value = e instanceof Error ? e.message : '批次读取失败'
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)
</script>
