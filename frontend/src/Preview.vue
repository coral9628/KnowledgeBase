<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { clock, fileUrl, markdown, type Item, type Segment } from './api'
const PdfPage = defineAsyncComponent(() => import('./PdfPage.vue'))

const props = defineProps<{ item: Item, segment?: string, editing?: boolean }>()
const emit = defineEmits<{ mark: [ms: number], edit: [id: string], remove: [id: string] }>()
const target = computed(() => props.item.segments.find(part => part.id === props.segment))
const media = ref<HTMLMediaElement>()
const failed = ref(false)
const container = ref<HTMLElement>()
const body = computed(() => props.item.segments.filter(segment => segment.kind === 'body'))
const isText = computed(() => ['note', 'md'].includes(props.item.format))

function seek(ms: number) {
  if (media.value && media.value.readyState >= 1) media.value.currentTime = ms / 1000
}
function position() {
  if (target.value?.ms !== undefined) seek(target.value.ms)
}
watch([() => props.segment, () => props.item.id], async () => {
  failed.value = false
  await nextTick()
  position()
  container.value?.querySelector('.located')?.scrollIntoView({ block: 'nearest' })
}, { immediate: true })
</script>

<template>
  <div ref="container" class="preview">
    <div v-if="item.remark" :class="['remark', { located: segment === 'remark' }]">
      <strong>用户备注</strong><p>{{ item.remark }}</p>
    </div>
    <template v-if="item.kind !== 'document'">
      <component :is="item.kind" ref="media" :src="fileUrl(item)" controls preload="metadata"
        @loadedmetadata="position" @error="failed = true" />
      <a-alert v-if="failed" message="无法播放此格式，请下载原件查看" type="warning" />
      <a-button v-if="editing" :disabled="failed" @click="emit('mark', Math.round((media?.currentTime || 0) * 1000))">记录此刻</a-button>
      <div v-for="marker in item.markers" :key="marker.id" :class="['marker', {located: marker.id === segment}]">
        <a-button type="link" @click="seek(marker.ms)">{{ clock(marker.ms) }}</a-button>
        <span>{{ marker.text }}</span>
        <a-button v-if="editing" type="link" @click="emit('edit', marker.id)">编辑</a-button>
        <a-popconfirm v-if="editing" title="删除此时间标记？" ok-text="删除" cancel-text="取消" @confirm="emit('remove', marker.id)">
          <a-button type="link" danger>删除</a-button>
        </a-popconfirm>
      </div>
    </template>
    <PdfPage v-else-if="item.format === 'pdf'" :url="fileUrl(item)" :page="target?.page || 1" />
    <template v-else>
      <div v-for="part in body" :key="part.id" :class="['paragraph', { located: part.id === segment }]">
        <small>{{ part.label }}</small>
        <div v-if="isText" v-html="markdown.render(part.text)" />
        <div v-else class="plain">{{ part.text }}</div>
      </div>
      <a-empty v-if="!body.length" description="未提取到正文，可下载原件查看" />
    </template>
  </div>
</template>
