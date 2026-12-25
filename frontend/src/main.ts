import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import { Alert, Button, ConfigProvider, Dropdown, Empty, Form, Input, Menu, Modal, Pagination,
  Popconfirm, Popover, Select, Space, Spin, Table, Tag, Tooltip } from 'ant-design-vue'
import 'ant-design-vue/dist/reset.css'
import './style.css'
import App from './App.vue'
import Library from './Library.vue'
import Detail from './Detail.vue'
import Ask from './Ask.vue'
import Projects from './Projects.vue'
import Curation from './Curation.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/library' },
    { path: '/library', component: Library },
    { path: '/curation', component: Curation },
    { path: '/projects/:id?', component: Projects },
    { path: '/notes/new', component: Detail },
    { path: '/notes/:id/edit', component: Detail, props: true },
    { path: '/items/:id', component: Detail, props: true },
    { path: '/ask/:answerId?', component: Ask, props: true }
  ]
})
const app = createApp(App).use(createPinia()).use(router)
for (const plugin of [Alert, Button, ConfigProvider, Dropdown, Empty, Form, Input, Menu, Modal,
  Pagination, Popconfirm, Popover, Select, Space, Spin, Table, Tag, Tooltip]) app.use(plugin)
app.mount('#app')
