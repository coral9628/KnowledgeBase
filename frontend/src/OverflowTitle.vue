<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import HighlightText from './HighlightText.vue'

const props = defineProps<{ text: string, query: string }>()
const element = ref<HTMLElement>()
const overflow = ref(false)
let observer: ResizeObserver | undefined

function measure() {
  const node = element.value
  overflow.value = !!node && node.scrollWidth > node.clientWidth
}
onMounted(() => {
  observer = new ResizeObserver(measure)
  if (element.value) observer.observe(element.value)
  measure()
})
watch(() => [props.text, props.query], () => { void nextTick(measure) })
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <span ref="element" class="title-text">
    <a-tooltip v-if="overflow" :title="text" :trigger="['hover', 'focus']">
      <span class="title-content" tabindex="0"><HighlightText :text="text" :query="query" /></span>
    </a-tooltip>
    <template v-else><HighlightText :text="text" :query="query" /></template>
  </span>
</template>
