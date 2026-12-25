import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, notify, type Job, type Answer, type Page } from './api'

export const useLibrary = defineStore('library', () => {
  const jobs = ref<Job[]>([])
  const history = ref<Answer[]>([])
  const revision = ref(0)
  const active = ref('')
  const polling = new Set<string>()
  let historyTimer: number | undefined

  async function refreshHistory() {
    window.clearTimeout(historyTimer)
    const result = await api<Page<Answer>>('/answers')
    history.value = result.items
    active.value = result.items.find(answer => ['generating', 'searching'].includes(answer.status))?.id || ''
    if (active.value) {
      historyTimer = window.setTimeout(() => refreshHistory().catch(notify), 2000)
    }
  }

  async function track(job: Job) {
    if (polling.has(job.id)) return
    polling.add(job.id)
    try {
      while (['waiting', 'processing'].includes(job.status)) {
        await new Promise(resolve => setTimeout(resolve, 500))
        Object.assign(job, await api<Job>('/imports/' + job.id))
      }
      revision.value++
    } catch (e) {
      job.status = 'failed'
      job.message = '无法获取导入状态，请刷新后查看'
      notify(e)
    } finally {
      polling.delete(job.id)
    }
  }

  async function restore() {
    jobs.value = await api<Job[]>('/imports')
    for (const job of jobs.value) void track(job)
  }

  async function upload(files: File[]) {
    for (const file of files) {
      const id = crypto.randomUUID()
      jobs.value.unshift({ id, filename: file.name, relativePath: file.webkitRelativePath || undefined, status: 'uploading', message: '' })
      const job = jobs.value.find(j => j.id === id)!
      const form = new FormData()
      form.append('file', file)
      if (file.webkitRelativePath) form.append('relativePath', file.webkitRelativePath)
      try {
        Object.assign(job, await api<Job>('/imports', 'POST', form))
        void track(job)
      } catch (error) {
        job.status = 'failed'
        job.message = error instanceof Error ? error.message : '导入失败'
      }
    }
  }

  async function retry(job: Job) {
    try {
      Object.assign(job, await api<Job>('/imports/' + job.id + '/retry', 'POST'))
      void track(job)
    } catch (error) { notify(error) }
  }
  return { jobs, history, revision, active, refreshHistory, restore, upload, retry }
})
