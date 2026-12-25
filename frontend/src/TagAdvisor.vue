<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { message } from 'ant-design-vue'
import { api, notify, type Item, type Page } from './api'
import { useLibrary } from './store'

type Suggestion = { tags: string[], reason: string, itemId: string, version: number }
const store = useLibrary()
const items = ref<Item[]>([])
const selected = ref('')
const suggestion = ref<Suggestion>()
const tags = ref<string[]>([])
const busy = ref(false)
const saving = ref(false)
const loading = ref(false)
let request = 0

async function load() {
  loading.value = true
  try {
    const all: Item[] = []
    for (let page = 1; ; page++) {
      const result = await api<Page<Item>>('/items?page=' + page)
      all.push(...result.items)
      if (all.length >= result.total || !result.items.length) break
    }
    items.value = all
  } catch (error) { notify(error) }
  finally { loading.value = false }
}
function reset() { request++; suggestion.value = undefined; tags.value = []; busy.value = false }
async function generate() {
  const item = items.value.find(i => i.id === selected.value)
  if (!item) return
  const token = ++request
  busy.value = true
  suggestion.value = undefined
  try {
    const result = await api<Suggestion>('/curation/tags/suggest', 'POST', { itemId: item.id, version: item.version })
    if (token !== request) return
    suggestion.value = result
    tags.value = [...new Set([...item.tags, ...result.tags])]
  } catch (error) { if (token === request) notify(error) }
  finally { if (token === request) busy.value = false }
}
async function apply() {
  if (!suggestion.value) return
  saving.value = true
  try {
    const item = await api<Item>('/curation/tags/apply', 'POST', {
      itemId: suggestion.value.itemId, version: suggestion.value.version, tags: tags.value
    })
    const index = items.value.findIndex(i => i.id === item.id)
    if (index >= 0) items.value[index] = item
    store.revision++
    reset()
    void message.success('标签已保存')
  } catch (error) { notify(error); void load() }
  finally { saving.value = false }
}
onMounted(load)
</script>

<template>
  <section class="tag-advisor">
    <h2>AI 推荐标签</h2>
    <p>选择一份资料，生成业务标签建议。生成时会将标题和最多 8000 字符的正文或备注发送至配置的模型服务。</p>
    <div class="tag-advisor-controls">
      <a-select v-model:value="selected" show-search :loading="loading" placeholder="选择资料"
        :options="items.map(i => ({ value: i.id, label: i.title }))"
        :filter-option="(input: string, option: any) => String(option?.label || '').toLowerCase().includes(input.toLowerCase())"
        @change="reset" />
      <a-button type="primary" :disabled="!selected" :loading="busy" @click="generate">生成推荐</a-button>
    </div>
    <div v-if="suggestion" class="tag-suggestion">
      <p v-if="suggestion.reason">{{ suggestion.reason }}</p>
      <p>推荐标签</p>
      <a-tag v-for="tag in suggestion.tags" :key="tag">{{ tag }}</a-tag>
      <p class="tag-edit-label">确认保存的标签，可添加或移除</p>
      <a-select v-model:value="tags" mode="tags" :max-tag-count="10" style="width: 100%" />
      <div class="curation-actions"><a-button type="primary" :loading="saving" @click="apply">保存标签</a-button></div>
    </div>
  </section>
</template>
