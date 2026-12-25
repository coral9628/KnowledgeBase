<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, notify, type Item, type Page } from './api'

type Project = { id: string, name: string, description: string, updated: string, eventCount: number }
type Source = { itemId: string, version: number, title: string, state: string }
type Event = { id: string, title: string, type: string, occurred: string, summary: string,
  reference: string, sources: Source[], relatedIds: string[] }
type Detail = Project & { events: Event[] }
const types: Record<string, string> = { prd: '产品需求', meeting: '会议记录', commit: '代码提交',
  release: '发布版本', decision: '决策记录', standard: '团队规范', environment: '环境说明', issue: '问题与复盘' }
const route = useRoute()
const router = useRouter()
const projects = ref<Project[]>([])
const project = ref<Detail>()
const items = ref<Item[]>([])
const creating = ref(false)
const adding = ref(false)
const saving = ref(false)
const name = ref('')
const description = ref('')
const title = ref('')
const type = ref('prd')
const occurred = ref(new Date().toLocaleDateString('sv-SE'))
const summary = ref('')
const reference = ref('')
const itemIds = ref<string[]>([])
const relatedIds = ref<string[]>([])
const id = computed(() => String(route.params.id || ''))
const snapshot = ref<Item>()
const snapshotOpen = ref(false)
async function viewSnapshot(source: Source) {
  try {
    snapshot.value = await api<Item>('/projects/' + id.value + '/sources/' + source.itemId + '/' + source.version)
    snapshotOpen.value = true
  } catch (error) { notify(error) }
}
let sequence = 0

async function load() {
  const token = ++sequence
  project.value = undefined
  try {
    if (id.value) {
      const result = await api<Detail>('/projects/' + id.value)
      if (token === sequence) project.value = result
    } else {
      const result = await api<Project[]>('/projects')
      if (token === sequence) projects.value = result
    }
  } catch (error) { notify(error) }
}
watch(id, () => { adding.value = false; void load() }, { immediate: true })
async function create() {
  if (!name.value.trim()) return
  saving.value = true
  try {
    const result = await api<Project>('/projects', 'POST', { name: name.value, description: description.value })
    creating.value = false
    name.value = ''; description.value = ''
    await router.push('/projects/' + result.id)
  } catch (error) { notify(error) }
  finally { saving.value = false }
}
async function startAdd() {
  title.value = ''; summary.value = ''; reference.value = ''; itemIds.value = []; relatedIds.value = []
  type.value = 'prd'; occurred.value = new Date().toLocaleDateString('sv-SE')
  adding.value = true
  try {
    const all: Item[] = []
    for (let page = 1; ; page++) {
      const result = await api<Page<Item>>('/items?page=' + page)
      all.push(...result.items)
      if (all.length >= result.total || !result.items.length) break
    }
    items.value = all
  } catch (error) { notify(error) }
}
async function add() {
  if (!title.value.trim() || !summary.value.trim() || !occurred.value) return
  saving.value = true
  try {
    project.value = await api<Detail>('/projects/' + id.value + '/events', 'POST', {
      title: title.value, type: type.value, occurred: occurred.value, summary: summary.value,
      reference: reference.value, itemIds: itemIds.value, relatedIds: relatedIds.value
    })
    adding.value = false
  } catch (error) { notify(error) }
  finally { saving.value = false }
}
function relatedTitle(eventId: string) {
  return project.value?.events.find(event => event.id === eventId)?.title || eventId
}
</script>

<template>
  <section class="page projects-page">
    <header class="page-header">
      <a-button v-if="id" @click="router.push('/projects')">返回项目</a-button>
      <h1>{{ project?.name || (id ? '项目详情' : '项目历史') }}</h1>
      <a-button v-if="!id" type="primary" @click="creating = true">创建项目</a-button>
      <template v-else-if="project">
        <a-button @click="router.push({path:'/ask', query:{project:id}})">项目问答</a-button>
        <a-button type="primary" @click="startAdd">记录历史事件</a-button>
      </template>
    </header>
    <div v-if="!id" class="project-list">
      <a-empty v-if="!projects.length" description="还没有项目" />
      <RouterLink v-for="p in projects" :key="p.id" :to="'/projects/' + p.id" class="project-card">
        <strong>{{ p.name }}</strong><p>{{ p.description }}</p><small>{{ p.eventCount }} 条历史事件</small>
      </RouterLink>
    </div>
    <div v-else-if="project" class="project-list">
      <p>{{ project.description }}</p>
      <h2>项目时间线</h2>
      <a-empty v-if="!project.events.length" description="记录首个需求、会议或发布事件" />
      <article v-for="event in project.events" :key="event.id" class="project-card">
        <small>{{ event.occurred }} · {{ types[event.type] }}</small>
        <h3>{{ event.title }}</h3>
        <p class="plain">{{ event.summary }}</p>
        <p v-if="event.reference">外部编号 {{ event.reference }}</p>
        <p v-if="event.relatedIds.length">关联事件 {{ event.relatedIds.map(relatedTitle).join('、') }}</p>
        <div v-for="s in event.sources" :key="s.itemId">
          <RouterLink v-if="s.state !== 'deleted'" :to="'/items/' + s.itemId">{{ s.title }}</RouterLink>
          <span v-else>{{ s.title }}（已删除）</span>
          <small v-if="s.state === 'updated'"> · 资料已更新，关联时版本 {{ s.version }}</small>
          <a-button v-if="s.state === 'updated'" type="link" @click="viewSnapshot(s)">查看关联时版本</a-button>
        </div>
      </article>
    </div>
    <a-modal v-model:open="snapshotOpen" title="关联时的资料版本" :footer="null">
      <h3>{{ snapshot?.title }} · V{{ snapshot?.version }}</h3>
      <p v-for="segment in snapshot?.segments" :key="segment.id" class="plain">{{ segment.label }} · {{ segment.text }}</p>
    </a-modal>
    <a-modal v-model:open="creating" title="创建项目" :confirm-loading="saving" @ok="create">
      <div class="project-form">
        <label>项目名称<a-input v-model:value="name" :maxlength="240" /></label>
        <label>项目说明<a-textarea v-model:value="description" /></label>
      </div>
    </a-modal>
    <a-modal v-model:open="adding" title="记录历史事件" :confirm-loading="saving" @ok="add">
      <div class="project-form">
        <label>事件标题<a-input v-model:value="title" :maxlength="240" /></label>
        <label>类型<a-select v-model:value="type" :options="Object.entries(types).map(([value,label]) => ({value,label}))" /></label>
        <label>发生日期<input v-model="occurred" type="date"></label>
        <label>事件说明<a-textarea v-model:value="summary" :rows="3" /></label>
        <label>需求号、提交哈希或版本号<a-input v-model:value="reference" /></label>
        <label>关联资料<a-select v-model:value="itemIds" mode="multiple" :options="items.map(i => ({value:i.id,label:i.title}))" /></label>
        <label>关联已有事件<a-select v-model:value="relatedIds" mode="multiple" :options="(project?.events || []).map(e => ({value:e.id,label:e.title}))" /></label>
      </div>
    </a-modal>
  </section>
</template>
