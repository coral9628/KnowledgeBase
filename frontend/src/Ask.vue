<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowUpOutlined, CloseOutlined, DownloadOutlined, PauseOutlined } from '@ant-design/icons-vue'
import { api, base, fileUrl, notify, type Answer, type Item, type Page, type Source } from './api'
import { useLibrary } from './store'
import Preview from './Preview.vue'

const props = defineProps<{ answerId?: string }>()
const store = useLibrary()
const route = useRoute()
const router = useRouter()
const history = ref<Answer>()
const draft = ref('')
const scope = ref('all')
const tags = ref<string[]>([])
const projects = ref<{id: string, name: string}[]>([])
const items = ref<Item[]>([])
const busy = ref(false)
const active = computed(() => ['generating', 'searching'].includes(history.value?.status || ''))
const source = ref<Source>()
const preview = ref<Item>()
const failed = ref('')
const modelAvailable = ref<boolean>()
const feed = ref<HTMLElement>()
const width = ref<number>()
let events: EventSource | undefined
let request = 0
let previewRequest = 0
let scroll = 0
let trigger: HTMLElement | null = null

async function loadOptions() {
  api<{modelAvailable: boolean}>('/health').then(result => {
    modelAvailable.value = result.modelAvailable
  }).catch(notify)
  projects.value = await api('/projects')
  tags.value = await api<string[]>('/tags')
  const collected: Item[] = []
  for (let page = 1; ; page++) {
    const result = await api<Page<Item>>('/items?page=' + page)
    collected.push(...result.items)
    if (collected.length >= result.total || !result.items.length) break
  }
  items.value = collected
}

async function refresh(id: string, token: number) {
  const answer = await api<Answer>('/answers/' + id)
  if (token !== request) return
  history.value = answer
  scope.value = answer.scope === 'all' ? 'all' : answer.scope + ':' + answer.value
  if (!active.value) {
    events?.close()
    await store.refreshHistory()
    return
  }
  events?.close()
  events = new EventSource(base + '/answers/' + id + '/events')
  events.onmessage = (event) => {
    if (request !== token || !history.value) return
    if (['searching', 'generating'].includes(event.data)) history.value.status = event.data
    else {
      events?.close()
      refresh(id, token).catch(notify)
    }
  }
}

watch([() => props.answerId, () => route.query.item, () => route.query.project], async ([id, item]) => {
  const token = ++request
  events?.close()
  closePreview()
  history.value = undefined
  scope.value = route.query.project ? 'project:' + route.query.project : item ? 'item:' + item : 'all'
  try {
    await loadOptions()
    if (id && token === request) await refresh(id, token)
  } catch (error) { if (token === request) notify(error) }
}, { immediate: true })
onBeforeUnmount(() => {
  request++
  previewRequest++
  events?.close()
})

async function send() {
  if (!draft.value.trim() || busy.value || store.active || active.value) return
  busy.value = true
  const token = request
  const [kind, value = ''] = scope.value.split(/:(.*)/s)
  try {
    const result = await api<Answer>('/answers', 'POST', {
      question: draft.value, scope: kind, value, requestId: crypto.randomUUID()
    })
    store.active = result.id
    await store.refreshHistory()
    if (token !== request) return
    draft.value = ''
    await router.push('/ask/' + result.id)
  } catch (error) { notify(error) }
  finally { busy.value = false }
}

async function cancel() {
  if (!history.value) return
  try {
    history.value = await api<Answer>('/answers/' + history.value.id + '/cancel', 'POST')
    events?.close()
    await store.refreshHistory()
  } catch (error) { notify(error) }
}

function keydown(event: KeyboardEvent) {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  void send()
}

async function open(part: Source, event: MouseEvent) {
  const token = ++previewRequest
  if (!source.value) scroll = feed.value?.scrollTop || 0
  trigger = event.currentTarget as HTMLElement
  source.value = part
  preview.value = undefined
  failed.value = ''
  try {
    const current = part.number ? await api<Source>('/answers/' + history.value?.id + '/citations/' + part.number) : part
    if (token !== previewRequest) return
    source.value = current
    if (current.state !== 'valid') return
    const data = await api<Item>('/items/' + current.itemId + '?version=' + current.version)
    if (token !== previewRequest) return
    if (!data.segments.some(segment => segment.id === current.id)) {
      failed.value = '未找到对应片段，请查看引用摘录'
      return
    }
    preview.value = data
  } catch (error) {
    if (token === previewRequest) failed.value = error instanceof Error ? error.message : '定位失败'
  }
}

function closePreview() {
  previewRequest++
  if (!source.value) return
  source.value = undefined
  preview.value = undefined
  void nextTick(() => {
    trigger?.focus({ preventScroll: true })
    if (feed.value) feed.value.scrollTop = scroll
  })
}

function drag(event: PointerEvent) {
  const area = (event.currentTarget as HTMLElement).parentElement!
  const bounds = area.getBoundingClientRect()
  function move(e: PointerEvent) {
    width.value = Math.max(240, Math.min(bounds.width * 2 / 3, bounds.right - e.clientX))
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', () => window.removeEventListener('pointermove', move), { once: true })
}
</script>

<template>
  <section class="ask" @keydown.esc="closePreview">
    <div class="chat">
      <div ref="feed" class="feed">
        <div class="column">
          <div v-if="!history" class="welcome">
            <h1>知识问答</h1>
            <p>选择资料范围，提问后可点击引用查看原文。</p>
            <p v-if="modelAvailable === false">线上模型尚未配置。请在项目根目录的 .env 中填写 KB_API_KEY，保存后重新提问。当前可查看相关资料。</p>
          </div>
          <template v-else>
            <div class="question">{{ history.question }}</div>
            <div class="answer">
              <a-spin v-if="active" :tip="history.status === 'searching' ? '正在查找资料' : '正在生成回答'" />
              <template v-else>
                <p v-for="(fact,index) in history.facts" :key="index">
                  {{ fact.text }}
                  <a-popover v-if="history.citations[fact.number - 1]" placement="bottomLeft">
                    <template #content>
                      <div class="citation-card">
                        <div>答案引用来源</div>
                        <strong>{{ history.citations[fact.number - 1].title }}</strong>
                        <p>{{ history.citations[fact.number - 1].text || '原资料已删除' }}</p>
                      </div>
                    </template>
                    <button class="citation" @click="open(history.citations[fact.number - 1], $event)">[{{ fact.number }}]</button>
                  </a-popover>
                </p>
                <p v-if="history.message">{{ history.message }}</p>
                <a-alert v-if="history.citations.some(c => c.state !== 'valid')" type="warning" message="部分资料已更新或删除，建议重新提问" />
                <template v-if="!history.facts.length && history.candidates.length">
                  <h3>相关资料</h3>
                  <button v-for="part in history.candidates" :key="part.itemId + part.id" class="candidate" @click="open(part, $event)">
                    <strong>{{ part.title }} · {{ part.label }}</strong>
                    <span>{{ part.text || '原资料已删除' }}</span>
                  </button>
                </template>
                <a-button type="link" @click="draft = history.question">重新提问</a-button>
              </template>
            </div>
          </template>
        </div>
      </div>
      <div class="column composer">
        <textarea v-model="draft" placeholder="向个人知识库提问" rows="2" maxlength="2000" @keydown="keydown"></textarea>
        <div class="composer-bottom">
          <a-select v-model:value="scope" :disabled="active" style="width: 220px" size="small">
            <a-select-option value="all">全部资料</a-select-option>
            <a-select-opt-group label="按项目">
              <a-select-option v-for="p in projects" :key="p.id" :value="'project:' + p.id">{{ p.name }}</a-select-option>
            </a-select-opt-group>
            <a-select-opt-group label="按标签">
              <a-select-option v-for="tag in tags" :key="tag" :value="'tag:' + tag">{{ tag }}</a-select-option>
            </a-select-opt-group>
            <a-select-opt-group label="按资料">
              <a-select-option v-for="item in items" :key="item.id" :value="'item:' + item.id">{{ item.title }}</a-select-option>
            </a-select-opt-group>
          </a-select>
          <a-button v-if="active" aria-label="停止生成" @click="cancel"><PauseOutlined /></a-button>
          <a-button v-else type="primary" shape="circle" aria-label="发送" :loading="busy"
            :disabled="!draft.trim() || !!store.active" @click="send"><ArrowUpOutlined /></a-button>
        </div>
      </div>
    </div>
    <template v-if="source">
      <div class="resize" @pointerdown.prevent="drag" />
      <section class="source" :style="{width: width ? width + 'px' : '66.6667%'}">
        <header>
          <h2 :title="source.title">{{ source.title }}</h2>
          <a-button v-if="preview" type="text" :href="fileUrl(preview) + '&download=true'" title="下载"><DownloadOutlined /></a-button>
          <a-button type="text" aria-label="关闭预览" @click="closePreview"><CloseOutlined /></a-button>
        </header>
        <div class="source-body">
          <a-alert v-if="source.state === 'deleted'" message="原资料已删除" type="warning" />
          <template v-else>
            <div class="quote"><strong>{{ source.label }}</strong><p>{{ source.text }}</p></div>
            <a-alert v-if="source.state === 'updated'" message="资料已更新，以上是当时的摘录。请重新提问。" type="warning" />
            <a-alert v-else-if="failed" :message="failed" type="warning" />
            <template v-else-if="preview">
              <a-button type="link" @click="router.push({path:'/items/' + preview.id, query:{segment:source.id}})">打开完整资料</a-button>
              <Preview :key="source.itemId + source.id" :item="preview" :segment="source.id" />
            </template>
            <a-spin v-else />
          </template>
        </div>
      </section>
    </template>
  </section>
</template>
