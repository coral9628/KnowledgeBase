<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ text: string, query: string }>()
const parts = computed(() => {
  const words = [...new Set(props.query.trim().split(/\s+/).filter(Boolean))]
    .filter(word => word.length <= 200).slice(0, 20).sort((a, b) => b.length - a.length)
  if (!words.length) return [{ text: props.text, matched: false }]
  const escape = (word: string) => [...word].map(char =>
    '\\^$.*+?()[]{}|'.includes(char) ? '\\' + char : char).join('')
  const pattern = new RegExp(words.map(escape).join('|'), 'giu')
  const result: {text: string, matched: boolean}[] = []
  let end = 0
  for (const match of props.text.matchAll(pattern)) {
    const start = match.index!
    if (start > end) result.push({ text: props.text.slice(end, start), matched: false })
    result.push({ text: match[0], matched: true })
    end = start + match[0].length
  }
  if (end < props.text.length) result.push({ text: props.text.slice(end), matched: false })
  return result
})
</script>

<template>
  <template v-for="(part, index) in parts" :key="index">
    <mark v-if="part.matched" class="search-highlight">{{ part.text }}</mark><template v-else>{{ part.text }}</template>
  </template>
</template>
