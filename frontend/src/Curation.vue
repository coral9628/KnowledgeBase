<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { message } from 'ant-design-vue'
import { api, notify } from './api'
import TaxonomyPanel from './TaxonomyPanel.vue'

type Doc = { id: string, title: string, version: number, kind: string, tags: string[] }
type Decision = { action: 'related' | 'dismissed', at: string }
type Pair = { key: string, left: Doc, right: Doc, score: number, kind: 'same_text' | 'similar', decision?: Decision }
type Result = { items: Pair[], total: number, scanned: number, indexing: boolean }
type Comparison = { leftText: string, rightText: string, diff: string, truncated: boolean }
const result = ref<Result>({ items: [], total: 0, scanned: 0, indexing: false })
const loading = ref(false)
const taxonomyOpen = ref(false)
const includeReviewed = ref(false)
const page = ref(1)
const selected = ref<Pair>()
const comparison = ref<Comparison>()
const open = ref(false)
const saving = ref(false)
let request = 0
let timer: number | undefined
let disposed = false

async function load() {
  const token = ++request
  loading.value = true
  try {
    const data = await api<Result>('/curation?includeReviewed=' + includeReviewed.value + '&page=' + page.value)
    if (token === request && !disposed) {
      result.value = data
      window.clearTimeout(timer)
      if (data.indexing) timer = window.setTimeout(load, 1500)
    }
  } catch (error) { if (token === request) notify(error) }
  finally { if (token === request) loading.value = false }
}
function payload(pair: Pair) {
  return { leftId: pair.left.id, leftVersion: pair.left.version,
    rightId: pair.right.id, rightVersion: pair.right.version }
}
async function inspect(pair: Pair) {
  selected.value = pair
  comparison.value = undefined
  open.value = true
  try {
    const data = await api<Comparison>('/curation/compare', 'POST', payload(pair))
    if (selected.value?.key === pair.key) comparison.value = data
  } catch (error) { notify(error); open.value = false; void load() }
}
async function decide(pair: Pair, action: 'related' | 'dismissed' | 'pending') {
  saving.value = true
  try {
    await api('/curation/review', 'POST', { ...payload(pair), action })
    open.value = false
    void message.success(action === 'pending' ? '已恢复待审核' : '审核结果已保存')
    if (page.value > 1 && result.value.items.length === 1) page.value--
    await load()
  } catch (error) { notify(error) }
  finally { saving.value = false }
}
async function rebuild() {
  try {
    await api('/curation/rebuild', 'POST')
    await load()
  } catch (error) { notify(error) }
}
onBeforeUnmount(() => { disposed = true; request++; window.clearTimeout(timer) })
function toggle() { page.value = 1; void load() }
function changePage(value: number) { page.value = value; void load() }
onMounted(load)
</script>

<template>
  <section class="page curation-page">
    <header class="page-header">
      <div class="page-heading">
        <div class="eyebrow">知识工作台</div>
        <h1>知识整理</h1>
        <p>发现重复和相似资料，核对差异并记录审核结果。</p>
      </div>
      <a-button :loading="loading" @click="rebuild">重新检测</a-button>
    </header>
    <h2 class="curation-section-title">重复与相似资料</h2>
    <div class="curation-toolbar">
      <span>已检查 {{ result.scanned }} 份有正文的资料</span>
      <strong>{{ result.total }} 组候选</strong>
      <span v-if="result.indexing" role="status">正在更新候选索引</span>
      <label><input type="checkbox" v-model="includeReviewed" @change="toggle"> 显示已审核</label>
    </div>
    <p class="curation-help">相似度基于正文字符重合计算。请核对金额、日期、适用条件和版本。审核不会删除或合并原文。</p>
    <a-spin :spinning="loading">
      <a-empty v-if="!loading && !result.items.length" :description="result.indexing ? '正在检测资料' : '暂无待处理的候选资料'" />
      <article v-for="pair in result.items" :key="pair.key" class="curation-card">
        <div class="curation-card-header">
          <a-tag>{{ pair.kind === 'same_text' ? '正文一致' : '疑似相似' }}</a-tag>
          <span>文本相似度 {{ Math.round(pair.score * 100) }}%</span>
          <span v-if="pair.decision">{{ pair.decision.action === 'related' ? '已标记相关' : '已忽略' }}</span>
        </div>
        <div class="curation-docs">
          <RouterLink :to="'/items/' + pair.left.id">{{ pair.left.title }} · V{{ pair.left.version }}</RouterLink>
          <RouterLink :to="'/items/' + pair.right.id">{{ pair.right.title }} · V{{ pair.right.version }}</RouterLink>
        </div>
        <a-button @click="inspect(pair)">比较内容</a-button>
        <a-button v-if="pair.decision" type="link" :loading="saving" @click="decide(pair, 'pending')">恢复待审核</a-button>
      </article>
    </a-spin>
    <footer v-if="result.total > 50">
      <a-pagination :current="page" :total="result.total" :page-size="50" :show-size-changer="false" @change="changePage" />
    </footer>
    <details class="curation-secondary" @toggle="taxonomyOpen = ($event.target as HTMLDetailsElement).open">
      <summary>标签管理</summary>
      <p>查看自动标签词表、处理待补齐资料和筛选使用情况。</p>
      <TaxonomyPanel v-if="taxonomyOpen" />
    </details>
    <a-modal v-model:open="open" title="比较资料" :footer="null" :width="900">
      <template v-if="selected">
        <a-spin :spinning="!comparison">
          <div class="curation-compare">
            <section><h3>{{ selected.left.title }} · V{{ selected.left.version }}</h3><pre>{{ comparison?.leftText }}</pre></section>
            <section><h3>{{ selected.right.title }} · V{{ selected.right.version }}</h3><pre>{{ comparison?.rightText }}</pre></section>
          </div>
          <details v-if="comparison?.diff"><summary>查看逐行差异</summary><pre class="curation-diff">{{ comparison.diff }}</pre></details>
          <p v-if="comparison?.truncated">预览已截断，请打开原资料查看完整内容。</p>
        </a-spin>
        <div class="curation-actions">
          <a-button @click="open = false">关闭</a-button>
          <a-button :loading="saving" @click="decide(selected, 'dismissed')">忽略此组</a-button>
          <a-button type="primary" :loading="saving" @click="decide(selected, 'related')">标记为相关</a-button>
        </div>
      </template>
    </a-modal>
  </section>
</template>
