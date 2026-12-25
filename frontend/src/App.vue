<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { BookOutlined, AuditOutlined, FolderOutlined, MessageOutlined, MenuFoldOutlined, MenuUnfoldOutlined, PlusOutlined } from '@ant-design/icons-vue'
import { useLibrary } from './store'
import { api, notify } from './api'

const store = useLibrary()
const route = useRoute()
const router = useRouter()
const collapsed = ref(false)
const theme = { token: { colorPrimary: '#0071E3', colorLink: '#0066CC', colorText: '#1D1D1F',
  colorTextSecondary: '#63636B', colorBorder: '#D2D2D7', borderRadius: 10 } }

onMounted(() => {
  store.restore().catch(notify)
  store.refreshHistory().catch(notify)
})

async function remove(id: string) {
  try {
    await api('/answers/' + id, 'DELETE')
    if (route.params.answerId === id) await router.push('/ask')
    await store.refreshHistory()
  } catch (error) { notify(error) }
}
</script>

<template>
  <a-config-provider :theme="theme">
    <div class="shell">
      <aside :class="{ collapsed }">
        <div class="brand">
          <span class="brand-mark"><BookOutlined /></span>
          <strong v-if="!collapsed">知识工作台</strong>
          <a-button type="text" aria-label="收起或展开侧栏" @click="collapsed = !collapsed">
            <MenuUnfoldOutlined v-if="collapsed" /><MenuFoldOutlined v-else />
          </a-button>
        </div>
        <nav aria-label="主导航">
          <RouterLink to="/library" :class="{ selected: !route.path.startsWith('/ask') && !route.path.startsWith('/projects') && !route.path.startsWith('/curation') }" title="个人知识库">
            <BookOutlined /><span v-if="!collapsed">个人知识库</span>
          </RouterLink>
          <RouterLink to="/projects" :class="{ selected: route.path.startsWith('/projects') }" title="项目历史">
            <FolderOutlined /><span v-if="!collapsed">项目历史</span>
          </RouterLink>
          <RouterLink to="/curation" :class="{ selected: route.path.startsWith('/curation') }" title="知识整理">
            <AuditOutlined /><span v-if="!collapsed">知识整理</span>
          </RouterLink>
          <RouterLink to="/ask" :class="{ selected: route.path.startsWith('/ask') }" title="知识问答">
            <MessageOutlined /><span v-if="!collapsed">知识问答</span>
          </RouterLink>
        </nav>
        <template v-if="!collapsed">
          <div class="history-title">
            最近问答
            <a-button type="text" size="small" title="新提问" @click="router.push('/ask')"><PlusOutlined /></a-button>
          </div>
          <div class="history">
            <div v-for="item in store.history" :key="item.id" class="history-row"
                 :class="{selected: route.params.answerId === item.id}">
              <RouterLink :to="'/ask/' + item.id" :title="item.question">{{ item.question }}</RouterLink>
              <a-popconfirm title="删除这条问答记录？" ok-text="删除" cancel-text="取消" @confirm="remove(item.id)">
                <button aria-label="删除问答">×</button>
              </a-popconfirm>
            </div>
          </div>
        </template>
      </aside>
      <main><RouterView /></main>
    </div>
  </a-config-provider>
</template>
