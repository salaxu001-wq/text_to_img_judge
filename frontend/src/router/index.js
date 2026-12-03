/**
 * 路由表：左侧菜单 4 个入口 + 任务详情/统计 2 个二级页。
 * meta.title / meta.subtitle 会被 App.vue 的顶栏直接读取，所以文案统一写在这里。
 */
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    redirect: '/task' // 默认落在评测任务页
  },
  {
    path: '/evaluator',
    name: 'evaluator',
    // 路由级懒加载：首屏只加载当前页，减小初始包体
    component: () => import('../views/EvaluatorView.vue'),
    meta: { title: '评估器版本', subtitle: '固化评测提示词与评分规则，任务绑定版本留痕' }
  },
  {
    path: '/case',
    name: 'case',
    component: () => import('../views/CaseListView.vue'),
    meta: { title: '评测集', subtitle: '按版本导入 CSV，断言清单是判定依据' }
  },
  {
    path: '/task',
    name: 'task',
    component: () => import('../views/TaskListView.vue'),
    meta: { title: '评测任务', subtitle: '勾选用例批量生图，后台串行判定' }
  },
  {
    path: '/task/:id',
    name: 'task-detail',
    component: () => import('../views/TaskDetailView.vue'),
    meta: { title: '任务详情', subtitle: '逐条查看生成图、四维档位与断言明细' }
  },
  {
    path: '/stat/:id',
    name: 'statistics',
    component: () => import('../views/StatisticsView.vue'),
    meta: { title: '任务统计', subtitle: '三档矩阵、断言通过率与四项准出' }
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('../views/SettingsView.vue'),
    meta: { title: '系统设置', subtitle: '运行模式、准出阈值与外部接口配置' }
  }
]

export default createRouter({
  history: createWebHistory(),
  routes
})
