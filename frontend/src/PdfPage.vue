<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { getDocument, GlobalWorkerOptions, type PDFDocumentProxy } from 'pdfjs-dist'
import worker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

GlobalWorkerOptions.workerSrc = worker
const props = defineProps<{ url: string, page: number }>()
const canvas = ref<HTMLCanvasElement>()
const current = ref(1)
const total = ref(0)
const error = ref('')
let document: PDFDocumentProxy | undefined
let sequence = 0

async function show(number: number) {
  if (!document || !canvas.value) return
  const id = ++sequence
  current.value = number
  try {
    const page = await document.getPage(number)
    const viewport = page.getViewport({ scale: 1.6 })
    const buffer = window.document.createElement('canvas')
    buffer.width = viewport.width
    buffer.height = viewport.height
    await page.render({ canvas: buffer, viewport }).promise
    if (id !== sequence || !canvas.value) return
    canvas.value.width = buffer.width
    canvas.value.height = buffer.height
    canvas.value.getContext('2d')?.drawImage(buffer, 0, 0)
  } catch {
    if (id === sequence) error.value = '无法显示此页，请打开原件'
  }
}
watch(() => props.url, async (url, _, clean) => {
  const loading = getDocument(url)
  let stale = false
  clean(() => { stale = true; void loading.destroy() })
  try {
    document = await loading.promise
    if (stale) return
    total.value = document.numPages
    await show(props.page)
  } catch {
    if (!stale) error.value = '无法加载 PDF，请打开原件'
  }
}, { immediate: true })
watch(() => props.page, show)
onBeforeUnmount(() => { sequence++ })
</script>

<template>
  <a-alert v-if="error" type="warning" :message="error" />
  <div v-else class="pdf">
    <a-space>
      <a-button :disabled="current <= 1" @click="show(current - 1)">上一页</a-button>
      <span>第 {{ current }} / {{ total }} 页</span>
      <a-button :disabled="current >= total" @click="show(current + 1)">下一页</a-button>
    </a-space>
    <canvas ref="canvas" />
  </div>
</template>
