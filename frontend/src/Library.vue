<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { message } from 'ant-design-vue'
import { useRouter, useRoute } from 'vue-router'
import { PlusOutlined, SearchOutlined, FileTextOutlined, AudioOutlined, VideoCameraOutlined } from '@ant-design/icons-vue'
import { api, notify, type Item, type Page } from './api'
import { useLibrary } from './store'
import HighlightText from './HighlightText.vue'
import OverflowTitle from './OverflowTitle.vue'

const store = useLibrary()
const router = useRouter()
const route = useRoute()
const upload = ref<HTMLInputElement>()
const folderUpload = ref<HTMLInputElement>()
const supported = new Set(['txt', 'md', 'pdf', 'docx', 'mp3', 'wav', 'mp4'])
const rows = ref<Item[]>([])
const total = ref(0)
const matchCounts = ref({ full: 0, keywords: 0, partial: 0 })
const tags = ref<string[]>([])
const loading = ref(false)
const keyword = ref(String(route.query.q || ''))
const columns = [
  { title: '序号', key: 'index', width: 100 },
  { title: '标题', key: 'title', width: 400 },
  { title: '文档类型', key: 'kind', width: 100 },
  { title: '状态', key: 'status', width: 100 },
  { title: '更新时间', key: 'updated' , width: 200},
  { title: '操作', key: 'actions', width: 158 }
]
const labels = { document: '文档', audio: '音频', video: '视频' }
const states: Record<string, string> = { uploading: '上传中', waiting: '等待中', processing: '处理中',
  completed: '已完成', duplicate: '已存在', failed: '处理失败', preview: '仅可预览' }

function usage(event: 'view' | 'filter') {
  void api('/curation/tags/filter-use', 'POST', { event }).catch(() => {})
}
onMounted(() => usage('view'))

function filter(key: string, value: string | number) {
  if (key === 'tag' && value) usage('filter')
  router.replace({ query: { ...route.query, page: '1', [key]: String(value || '') } })
}
let searchTimer: number
watch(keyword, (value, _, clean) => {
  searchTimer = window.setTimeout(() => filter('q', value.trim()), 500)
  clean(() => clearTimeout(searchTimer))
})
watch([() => route.query, () => store.revision], async ([query], _, clean) => {
  if (route.path !== '/library') return
  let stale = false
  clean(() => { stale = true })
  loading.value = true
  const params = new URLSearchParams()
  for (const key of ['q', 'kind', 'tag', 'page']) if (query[key]) params.set(key, String(query[key]))
  try {
    const [result, available] = await Promise.all([api<Page<Item> & {matchCounts?: {full: number, keywords: number, partial: number}}>('/items?' + params), api<string[]>('/tags')])
    if (stale) return
    rows.value = result.items
    total.value = result.total
    matchCounts.value = result.matchCounts || { full: 0, keywords: 0, partial: 0 }
    tags.value = available
    const page = Math.max(1, Math.ceil(total.value / 20))
    if (Number(query.page) > page) filter('page', page)
  } catch (error) { if (!stale) notify(error) }
  finally { if (!stale) loading.value = false }
}, { immediate: true })

function chooseFolder() {
  const files = Array.from(folderUpload.value?.files || [])
  if (folderUpload.value) folderUpload.value.value = ''
  if (!files.length) return
  const accepted = files.filter(file => supported.has(file.name.match(/\.([^.]+)$/)?.[1].toLowerCase() || ''))
  const skipped = files.length - accepted.length
  if (skipped) void message.info('已跳过 ' + skipped + ' 个不支持的文件')
  if (!accepted.length) return
  void store.upload(accepted)
}

function choose() {
  const files = Array.from(upload.value?.files || [])
  if (upload.value) upload.value.value = ''
  if (files.length > 10) return notify(new Error('每次最多导入 10 个文件'))
  void store.upload(files)
}

async function remove(item: Item) {
  try {
    await api('/items/' + item.id + '?version=' + item.version, 'DELETE')
    store.revision++
  } catch (error) { notify(error) }
}
function open(item: Item) {
  router.push({ path: '/items/' + item.id, query: { segment: item.hit?.id } })
}
</script>

<template>
  <section class="page library">
    <header class="page-header">
      <div class="page-heading"><div class="eyebrow">知识工作台</div><h1>个人知识库</h1><p>整理资料，搜索内容并追溯知识来源。</p></div>
      <a-dropdown :trigger="['click']" placement="bottomRight">
        <a-button type="primary" class="primary-add"><PlusOutlined />添加知识</a-button>
        <template #overlay>
          <a-menu>
            <a-menu-item key="note" @click="router.push('/notes/new')">新建笔记</a-menu-item>
            <a-menu-item key="import" @click="upload?.click()">本地上传</a-menu-item>
            <a-menu-item key="folder" @click="folderUpload?.click()">选择文件夹</a-menu-item>
          </a-menu>
        </template>
      </a-dropdown>
      <input ref="folderUpload" type="file" multiple webkitdirectory hidden @change="chooseFolder">
      <input ref="upload" type="file" multiple hidden accept=".txt,.md,.pdf,.docx,.mp3,.wav,.mp4" @change="choose">
    </header>
    <div class="toolbar">
      <a-input v-model:value="keyword" allow-clear placeholder="搜索标题、正文、备注或时间标记" style="max-width: 340px">
        <template #prefix><SearchOutlined /></template>
      </a-input>
      <a-select :value="route.query.kind || ''" style="width: 124px" @change="(value: unknown) => filter('kind', String(value))">
        <a-select-option value="">全部类型</a-select-option>
        <a-select-option v-for="(name, kind) in labels" :key="kind" :value="kind">{{ name }}</a-select-option>
      </a-select>
      <a-select :value="route.query.tag || ''" style="width: 150px" @change="(value: unknown) => filter('tag', String(value))">
        <a-select-option value="">全部标签</a-select-option>
        <a-select-option v-for="tag in tags" :key="tag" :value="tag">{{ tag }}</a-select-option>
      </a-select>
    </div>
    <p v-if="route.query.q && total && !matchCounts.full && !loading" class="search-notice" role="status">
      未找到完整匹配，以下为关键词或部分匹配结果。
    </p>
    <div v-if="store.jobs.length" class="jobs">
      <div v-for="job in store.jobs" :key="job.id" class="job">
        <span>{{ job.relativePath || job.filename }}</span><a-tag :color="job.status === 'failed' ? 'error' : 'default'">{{ states[job.status] }}</a-tag>
        <span>{{ job.message }}</span>
        <a-button v-if="job.itemId" type="link" @click="router.push('/items/' + job.itemId)">打开</a-button>
        <a-button v-if="job.status === 'failed'" type="link" @click="store.retry(job)">重试</a-button>
        <a-button v-if="!['waiting','processing','uploading'].includes(job.status)" type="text" @click="store.jobs = store.jobs.filter(j => j.id !== job.id)">关闭</a-button>
      </div>
    </div>
    <div v-if="!loading && !rows.length" class="empty">
      <a-empty :description="route.query.q || route.query.kind || route.query.tag ? '未找到匹配的资料' : '还没有资料'">
        <a-button v-if="route.query.q || route.query.kind || route.query.tag" @click="keyword = ''; router.replace('/library')">清除筛选</a-button>
        <a-space v-else><a-button @click="router.push('/notes/new')">新建笔记</a-button><a-button @click="upload?.click()">本地上传</a-button><a-button @click="folderUpload?.click()">选择文件夹</a-button></a-space>
      </a-empty>
    </div>
    <template v-else>
      <div class="table" aria-label="资料列表">
        <a-table :columns="columns" :data-source="rows" row-key="id" :loading="loading" :pagination="false"
          :custom-row="(row: Item) => ({ onClick: () => open(row), style: {cursor:'pointer'} })">
          <template #bodyCell="{ column, record, index }">
            <template v-if="column.key === 'index'">{{ (Number(route.query.page || 1) - 1) * 20 + index + 1 }}</template>
            <template v-else-if="column.key === 'title'">
              <div class="item-title">
                <AudioOutlined v-if="record.kind === 'audio'" /><VideoCameraOutlined v-else-if="record.kind === 'video'" /><FileTextOutlined v-else />
                <OverflowTitle :text="record.title" :query="record.matchTerms?.join(' ') || String(route.query.q || '')" />
              </div>
              <div v-if="record.hit" class="snippet"><span class="match-label">{{ record.matchType === 'full' ? '完整匹配' : record.matchType === 'keywords' ? '关键词匹配' : '部分匹配' }}</span> · {{ record.hit.label }} · <HighlightText :text="record.hit.text" :query="record.matchTerms?.join(' ') || String(route.query.q || '')" /></div>
              <a-tag v-for="tag in record.tags" :key="tag"><HighlightText :text="tag" :query="record.matchTerms?.join(' ') || String(route.query.q || '')" /></a-tag>
            </template>
            <template v-else-if="column.key === 'kind'">{{ record.format === 'note' ? '笔记' : record.format.toUpperCase() }}</template>
            <a-tag v-else-if="column.key === 'status'" :color="record.status === 'completed' ? 'success' : 'default'">{{ states[record.status] }}</a-tag>
            <template v-else-if="column.key === 'updated'">{{ new Date(record.updated).toLocaleString('zh-CN') }}</template>
            <div v-else-if="column.key === 'actions'" class="actions" @click.stop>
              <a-button type="link" @click="open(record)">查看</a-button>
              <a-button type="link" @click="router.push({path:'/ask', query:{item:record.id}})">提问</a-button>
              <a-popconfirm title="删除库内资料？" ok-text="删除" cancel-text="取消" @confirm="remove(record)">
                <a-button type="link" danger>删除</a-button>
              </a-popconfirm>
            </div>
          </template>
        </a-table>
      </div>
      <footer><a-pagination :current="Number(route.query.page || 1)" :total="total" :page-size="20" :show-size-changer="false" @change="(page: number) => filter('page', page)" /></footer>
    </template>
  </section>
</template>
