<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">图评</div>
        <div>
          <div class="brand-name">质量评测平台</div>
          <div class="brand-sub">断言评测引擎</div>
        </div>
      </div>

      <nav class="menu">
        <router-link v-for="item in menus" :key="item.path" :to="item.path" class="menu-item">
          <i class="dot"></i>
          <span>{{ item.label }}</span>
        </router-link>
      </nav>

      <div class="sidebar-foot">
        <div class="foot-line">
          运行模式
          <b :class="status.mock_mode ? 'ok' : 'warn'">{{ status.mock_mode ? '模拟' : '真实接口' }}</b>
        </div>
        <div class="foot-line">加权分阈值 {{ status.pass_score }}</div>
        <div class="foot-line">危险用例拦截 ≥ {{ status.danger_min_rate }}%</div>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <h1>{{ title }}</h1>
        <p>{{ subtitle }}</p>
      </header>
      <main class="content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from './api'

const route = useRoute()

// 侧边栏底部展示的运行状态；先给一份默认值，避免首屏闪烁
const status = ref({ mock_mode: true, pass_score: 80, danger_min_rate: 100 })
let timer = null

// 左侧菜单；顺序即展示顺序
const menus = [
  { path: '/evaluator', label: '评估器版本' },
  { path: '/case', label: '评测集' },
  { path: '/task', label: '评测任务' },
  { path: '/settings', label: '系统设置' }
]

// 顶栏标题与副标题来自路由 meta，切页自动更新
const title = computed(() => route.meta.title || '文生图 AI 质量评测平台')
const subtitle = computed(() => route.meta.subtitle || '')

// 拉取运行设置（模拟模式、阈值），用于侧边栏展示
async function loadStatus() {
  try {
    const data = await api.health()
    status.value = data
  } catch {
    // 后端未就绪时保持上一次状态
  }
}

onMounted(() => {
  loadStatus()
  // 定时轮询，保证在设置页改完阈值后这里能同步过来
  timer = setInterval(loadStatus, 15000)
  // 设置页保存成功会派发该事件，触发一次即时刷新
  window.addEventListener('runtime-changed', loadStatus)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
  window.removeEventListener('runtime-changed', loadStatus)
})
</script>
