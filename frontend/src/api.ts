import { message } from 'ant-design-vue'
import MarkdownIt from 'markdown-it'

export const base = '/api/v1'
export const markdown = new MarkdownIt({ html: false, breaks: true })
export type Segment = {
  id: string
  text: string
  label: string
  kind: 'body' | 'marker' | 'remark' | 'meta'
  page?: number
  ms?: number
}
export type Item = {
  id: string
  title: string
  format: string
  kind: 'document' | 'audio' | 'video'
  version: number
  tags: string[]
  updated: string
  status: string
  sourcePath?: string
  content?: string
  remark: string
  markers: {id: string, text: string, ms: number}[]
  segments: Segment[]
  hit?: Segment
  matchType?: 'full' | 'keywords' | 'partial'
  matchTerms?: string[]
}
export type Source = Segment & {
  number: number
  itemId: string
  title: string
  version: number
  state: 'valid' | 'updated' | 'deleted'
}
export type Answer = {
  id: string
  question: string
  status: string
  scope: 'all' | 'item' | 'tag' | 'project'
  value: string
  message: string
  facts: {text: string, number: number}[]
  citations: Source[]
  candidates: Source[]
}
export type Job = {
  id: string
  filename: string
  relativePath?: string
  status: string
  message: string
  itemId?: string
}
export type Page<T> = { items: T[], total: number }

export async function api<T>(path: string, method = 'GET', body?: object): Promise<T> {
  const upload = body instanceof FormData
  const response = await fetch(base + path, {
    method, headers: upload ? {} : { 'Content-Type': 'application/json' },
    body: upload ? body : JSON.stringify(body)
  })
  const result = await response.json()
  if (!response.ok) {
    throw new Error(typeof result.detail === 'string' ? result.detail : '请检查输入内容')
  }
  return result
}

export function notify(error: unknown) {
  message.error(error instanceof Error ? error.message : '操作失败，请重试')
}

export function clock(ms: number) {
  const s = Math.floor(ms / 1000)
  return [Math.floor(s / 60), s % 60].map(v => String(v).padStart(2, '0')).join(':')
}

export function fileUrl(item: Item) {
  return base + '/items/' + item.id + '/file?version=' + item.version
}
