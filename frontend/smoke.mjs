import { chromium } from 'playwright'
import { spawn } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import assert from 'node:assert/strict'

const path = mkdtempSync(join(tmpdir(), 'kb-smoke-'))
const port = 18137
const url = 'http://127.0.0.1:' + port
const server = spawn(resolve('.venv/Scripts/python.exe'), ['-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',String(port)], {
  env: { ...process.env, KB_DATA: path }, windowsHide: true, stdio: ['ignore','ignore','pipe']
})
let browser
try {
  await new Promise((resolve, reject) => {
    server.stderr.on('data', data => {
      if (data.toString().includes('Uvicorn running')) resolve()
    })
    server.on('exit', code => reject(new Error('Server exited: ' + code)))
    server.on('error', reject)
  })
  browser = await chromium.launch({channel: 'chrome', headless: true})
  const page = await browser.newPage({viewport: {width:1440, height:900}})
  page.setDefaultTimeout(6000)
  const errors = []
  page.on('pageerror', e => {errors.push(e.message); console.log(e.message)})
  const issues = []
  page.on('console', msg => { if (msg.type() === 'error') issues.push(msg.text()) })
  await page.goto(url)
  await page.getByText('新建笔记', {exact:true}).click()
  await page.getByPlaceholder('输入标题').fill('项目进度')
  await page.getByPlaceholder('记录工作经验或想法，支持 Markdown').fill('上线路径由测试团队确认。')
  await page.getByRole('button', {name:/保\s*存/}).click()
  await page.getByText('基于此资料提问').waitFor()
  await page.goto(url + '/library')
  await page.getByPlaceholder('搜索标题、正文、备注或时间标记').fill('测试团队')
  await page.locator('.snippet').waitFor()
  await page.locator('.item-title').click()
  await page.getByText('基于此资料提问').click()
  await page.getByPlaceholder('向个人知识库提问').fill('谁来确认上线路径？')
  await page.getByRole('button', {name:'发送'}).click()
  await page.locator('.citation, .candidate').first().waitFor({timeout:15000})
  await page.locator('.citation, .candidate').first().click()
  await page.locator('.located').waitFor()
  for (const width of [1440,1280]) {
    await page.setViewportSize({width,height:800})
    const contents = await page.locator('.composer').boundingBox()
    assert.ok(contents.width > 200 && contents.x + contents.width <= width)
  }
  await page.getByRole('button', {name:'关闭预览'}).click()
  console.log('Live connection:', await page.locator('.answer').innerText())
  // 固定证据用于验证界面定位，测试不依赖本机模型。
  const file = Buffer.alloc(44 + 32000)
  file.write('RIFF',0)
  file.writeUInt32LE(file.length-8,4)
  file.write('WAVEfmt ',8)
  file.writeUInt32LE(16,16)
  file.writeUInt16LE(1,20)
  file.writeUInt16LE(1,22)
  file.writeUInt32LE(8000,24)
  file.writeUInt32LE(16000,28)
  file.writeUInt16LE(2,32)
  file.writeUInt16LE(16,34)
  file.write('data',36)
  file.writeUInt32LE(32000,40)
  await page.goto(url + '/library')
  await page.locator('input[type=file]').setInputFiles({name:'会议.wav', mimeType:'audio/wav',buffer:file})
  await page.locator('.item-title').filter({hasText:'会议.wav'}).click()
  await page.locator('audio').evaluate(audio => new Promise(resolve => {
    if (audio.readyState >= 1) resolve()
    else audio.addEventListener('loadedmetadata', resolve, {once:true})
  }))
  await page.locator('audio').evaluate(audio => { audio.currentTime = 1.25 })
  await page.getByText('记录此刻').click()
  await page.getByPlaceholder('记录此刻的内容').fill('上线日为6月18日')
  await page.getByRole('button',{name:/保\s*存/}).click()
  await page.locator('.marker').waitFor()
  const itemId = page.url().split('/').at(-1)
  const item = await (await page.request.get(url + '/api/v1/items/' + itemId)).json()
  const citation = {...item.segments[0], itemId, number:1, title:item.title, version:item.version, state:'valid'}
  const answer = { id:'fixture', question:'哪天上线？', scope:'item', value:itemId, status:'completed',
    facts:[{text:'上线日为6月18日',number:1}], citations:[citation], candidates:[], message:'' }
  await page.route('**/api/v1/answers/fixture', route => route.fulfill({json:answer}))
  await page.route('**/api/v1/answers/fixture/citations/1', route => route.fulfill({json:citation}))
  await page.goto(url + '/ask/fixture')
  await page.locator('.citation').click()
  await page.locator('.source audio').waitFor()
  await page.waitForFunction(() => Math.abs(document.querySelector('audio').currentTime - 1.25) < 0.1)
  await page.keyboard.press('Escape')
  await page.locator('.source').waitFor({state:'hidden'})
  assert.deepEqual(errors,[])
  assert.deepEqual(issues,[])
  console.log('Browser smoke passed: note, search, preview, audio marker, citation and two desktop widths.')
} finally {
  await browser?.close()
  server.kill()
  await new Promise(resolve => setTimeout(resolve,300))
  if (path.startsWith(join(tmpdir(), 'kb-smoke-'))) rmSync(path,{recursive:true,force:true})
}
