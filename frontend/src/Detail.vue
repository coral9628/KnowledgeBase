<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { LeftOutlined, DownloadOutlined } from '@ant-design/icons-vue'
import { api, clock, fileUrl, markdown, notify, type Item } from './api'
import Preview from './Preview.vue'
import { useLibrary } from './store'

const props = defineProps<{ id?: string }>()
const router = useRouter()
const route = useRoute()
const store = useLibrary()
const item = ref<Item>()
const editing = ref(false)
const saving = ref(false)
const title = ref('')
const content = ref('')
const remark = ref('')
const tags = ref<string[]>([])
const options = ref<string[]>([])
const markerOpen = ref(false)
const marker = ref({ id: '', ms: 0, text: '' })
const isNote = computed(() => !item.value || item.value.format === 'note')
const draft = computed(() => JSON.stringify([title.value, content.value, remark.value, tags.value]))
const initial = ref('')
const dirty = computed(() => editing.value && initial.value !== draft.value)

async function load() {
  try {
    item.value = props.id ? await api<Item>('/items/' + props.id) : undefined
    options.value = await api<string[]>('/tags')
    start()
    editing.value = !props.id || route.path.endsWith('/edit')
  } catch (error) { notify(error) }
}
function start() {
  title.value = item.value?.title || ''
  content.value = item.value?.content || ''
  remark.value = item.value?.remark || ''
  tags.value = [...(item.value?.tags || [])]
  initial.value = draft.value
  editing.value = true
}
watch(() => props.id, load, { immediate: true })
onBeforeRouteLeave(() => !dirty.value || window.confirm('有未保存的更改，确定离开吗？'))
function back() {
  if (window.history.state.back) router.back()
  else router.push('/library')
}
async function save() {
  if (!title.value.trim() || (isNote.value && !content.value.trim())) {
    return notify(new Error('请填写标题和正文'))
  }
  const fields = { title: title.value, tags: tags.value, content: isNote.value ? content.value : undefined }
  saving.value = true
  try {
    item.value = item.value
      ? await api<Item>('/items/' + item.value.id, 'PATCH', { ...fields, version: item.value.version, remark: remark.value })
      : await api<Item>('/notes', 'POST', fields)
    editing.value = false
    store.revision++
    await router.replace('/items/' + item.value.id)
  } catch (error) { notify(error) }
  finally { saving.value = false }
}
function openMarker(ms: number, id = '') {
  const existing = item.value?.markers.find(m => m.id === id)
  marker.value = existing ? { ...existing } : { id, ms, text: '' }
  markerOpen.value = true
}
async function changeMarker(removeId?: string) {
  if (!item.value) return
  const { id, ms, text } = marker.value
  const { version } = item.value
  const url = '/items/' + item.value.id + '/markers'
  try {
    if (removeId) item.value = await api<Item>(url + '/' + removeId + '?version=' + version, 'DELETE')
    else item.value = await api<Item>(id ? url + '/' + id : url, id ? 'PATCH' : 'POST', { version, ms, text })
    markerOpen.value = false
    store.revision++
  } catch (error) { notify(error) }
}
</script>

<template>
  <section class="page detail">
    <header class="page-header">
      <a-button type="text" title="返回" @click="back"><LeftOutlined /></a-button>
      <h1>{{ editing ? (item ? '编辑资料' : '新建笔记') : item?.title }}</h1>
      <a-space v-if="item && !editing">
        <a-button :href="fileUrl(item) + '&download=true'"><DownloadOutlined />下载</a-button>
        <a-button @click="start">编辑</a-button>
        <a-button type="primary" @click="router.push({path:'/ask',query:{item:item.id}})">基于此资料提问</a-button>
      </a-space>
    </header>
    <a-form v-if="editing" layout="vertical" class="editor">
      <a-form-item label="标题" required><a-input v-model:value="title" :maxlength="240" placeholder="输入标题" /></a-form-item>
      <a-form-item label="标签"><a-select v-model:value="tags" mode="tags" placeholder="输入标签后按回车，可选">
        <a-select-option v-for="tag in options" :key="tag" :value="tag">{{ tag }}</a-select-option>
      </a-select></a-form-item>
      <a-form-item v-if="isNote" label="正文" required>
        <a-textarea v-model:value="content" :rows="10" placeholder="记录工作经验或想法，支持 Markdown" />
      </a-form-item>
      <a-form-item v-if="item" label="备注"><a-textarea v-model:value="remark" :rows="3" /></a-form-item>
      <div class="form-actions">
        <a-button @click="item ? editing = false : back()">取消</a-button>
        <a-button type="primary" :loading="saving" @click="save">保存</a-button>
      </div>
      <div v-if="isNote && content" class="note-preview" v-html="markdown.render(content)" />
    </a-form>
    <template v-else-if="item">
      <p v-if="item.sourcePath" class="snippet" :title="item.sourcePath">导入路径 · {{ item.sourcePath }}</p>
      <div class="tags"><a-tag v-for="tag in item.tags" :key="tag">{{ tag }}</a-tag></div>
      <Preview :item="item" :segment="String(route.query.segment || '')" editing
        @mark="openMarker" @edit="(id: string) => openMarker(0,id)" @remove="changeMarker" />
    </template>
    <a-modal v-model:open="markerOpen" :title="'时间标记 · ' + clock(marker.ms)" ok-text="保存" cancel-text="取消"
      :ok-button-props="{disabled: !marker.text.trim()}" @ok="changeMarker()">
      <a-textarea v-model:value="marker.text" placeholder="记录此刻的内容" :rows="4" />
    </a-modal>
  </section>
</template>
