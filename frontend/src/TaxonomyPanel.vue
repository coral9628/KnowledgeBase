<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { message } from 'ant-design-vue'
import { api, notify } from './api'

type Pending = { id: string, title: string, version: number, status: string, message: string }
type Taxonomy = { topics: string[], types: string[], pending: Pending[] }
type Usage = { dailyFilterUses: Record<string, { view: number, filter: number }> }
const data = ref<Taxonomy>()
const usage = ref<Usage>()
const selected = ref('')
const busy = ref(false)
const retrying = ref(false)
const views = ref(0)
const filters = ref(0)
async function load() {
  try {
    const [taxonomy, metrics] = await Promise.all([
      api<Taxonomy>('/curation/tags/taxonomy'), api<Usage>('/curation/tags/usage')
    ])
    data.value = taxonomy
    usage.value = metrics
    const days = Object.values(metrics.dailyFilterUses)
    views.value = days.reduce((sum, day) => sum + (day.view || 0), 0)
    filters.value = days.reduce((sum, day) => sum + (day.filter || 0), 0)
  } catch (error) { notify(error) }
}
async function retry() {
  const item = data.value?.pending.find(i => i.id === selected.value)
  if (!item) return
  retrying.value = true
  try {
    await api('/curation/tags/retry', 'POST', { itemId: item.id, version: item.version })
    void message.success('已提交后台任务，请稍后刷新')
    selected.value = ''
  } catch (error) { notify(error); await load() }
  finally { retrying.value = false }
}
async function backfill() {
  busy.value = true
  try {
    const result = await api<{queued: number}>('/curation/tags/backfill', 'POST')
    void message.success('已提交 ' + result.queued + ' 份资料，请稍后刷新')
  } catch (error) { notify(error) }
  finally { busy.value = false }
}
onMounted(load)
</script>

<template>
  <section class="tag-advisor">
    <h2>自动标签与词表</h2>
    <p>新资料入库后，类型由来源和规则识别，主题由 AI 从固定词表推荐。模型不可用时保留类型并标记待补齐。</p>
    <p>自动分类会向配置的模型发送标题和最多 1800 字符的正文摘录。请仅导入获授权的资料。</p>
    <details v-if="data">
      <summary>查看词表</summary>
      <p>类型规则</p><a-tag v-for="t in data.types" :key="t">{{ t }}</a-tag>
      <p>主题词表</p><a-tag v-for="t in data.topics" :key="t">{{ t }}</a-tag>
    </details>
    <div v-if="data" class="tag-advisor-controls">
      <a-select v-model:value="selected" show-search placeholder="选择待补齐资料"
        :options="data.pending.map(i => ({value:i.id,label:i.title + (i.message ? ' · ' + i.message : '')}))"
        :filter-option="(input: string, option: any) => String(option?.label || '').includes(input)" />
      <a-button :disabled="!selected" :loading="retrying" @click="retry">重试标签</a-button>
      <a-popconfirm title="为所有待补齐资料调用模型？" @confirm="backfill">
        <a-button :disabled="!data.pending.length" :loading="busy">批量补齐 {{ data.pending.length }} 份</a-button>
      </a-popconfirm>
      <a-button @click="load">刷新状态</a-button>
    </div>
    <p>用户可在资料详情编辑标签。词表外标签保存在本地个人标签中，修改记录进入待审核样本。</p>
    <p v-if="usage">累计资料页访问 {{ views }} 次，标签筛选 {{ filters }} 次。
      <template v-if="views">每百次访问触发 {{ (filters / views * 100).toFixed(1) }} 次筛选。</template>
    </p>
  </section>
</template>
