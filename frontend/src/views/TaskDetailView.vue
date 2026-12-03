<template>
  <section class="page" v-loading="loading">
    <div class="toolbar">
      <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
        <el-button link @click="router.push('/task')">← 返回列表</el-button>
        <b>{{ task.task_name || '任务详情' }}</b>
        <span v-if="task.status" class="status-pill" :class="task.status">{{ statusLabel(task.status) }}</span>
        <span class="muted">共 {{ task.total_count }} 条 · 已判定 {{ task.judged_count }}</span>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button @click="load">刷新</el-button>
        <el-button type="primary" @click="handleExport">导出 Excel</el-button>
      </div>
    </div>

    <div v-if="task.error_message" class="card" style="border-color: #f3c6c1; color: #b42318">
      任务失败：{{ task.error_message }}
    </div>

    <div v-for="item in results" :key="item.result_id" class="result-card">
      <div class="result-head">
        <div class="result-title">
          <span>{{ item.case_uid }}</span>
          <span class="type-tag" :class="item.case_type">
            {{ CASE_TYPE_LABELS[item.case_type] || item.case_type }}
          </span>
          <span class="muted">加权分 {{ item.total_score }}</span>
        </div>
        <div style="display: flex; gap: 6px; flex-wrap: wrap">
          <span
            v-for="dim in DIMENSIONS"
            :key="dim"
            class="level-badge"
            :class="LEVEL_MAP[item.levels[dim]] || 'fail'"
          >
            {{ dim }} {{ LEVEL_LABELS[item.levels[dim]] || '未判定' }}
          </span>
        </div>
      </div>

      <div class="prompt-text">{{ item.prompt }}</div>

      <div class="result-images" v-viewer>
        <div>
          <div class="image-caption">参考图</div>
          <img v-if="item.ref_img_url" class="thumb" :src="item.ref_img_url" alt="参考图" />
          <div v-else class="thumb" style="display: flex; align-items: center; justify-content: center">
            <span class="muted">无参考图</span>
          </div>
        </div>
        <div>
          <div class="image-caption">生成图</div>
          <img v-if="item.gen_img_url" class="thumb" :src="item.gen_img_url" alt="生成图" />
          <div v-else class="thumb" style="display: flex; align-items: center; justify-content: center">
            <span class="muted">尚未生成</span>
          </div>
        </div>
      </div>

      <div class="meta-line">
        断言 {{ item.assertion_pass }}/{{ item.assertion_total }} 通过 · 准确性通过率
        {{ (item.accuracy_ratio * 100).toFixed(1) }}% · 硬门槛
        <span :class="item.gate_pass ? 'level-badge pass' : 'level-badge fail'">
          {{ item.gate_pass ? '通过' : '未通过' }}
        </span>
        · 红线
        <span :class="item.redline ? 'level-badge fail' : 'level-badge pass'">
          {{ item.redline ? '命中' : '未命中' }}
        </span>
        · 结论
        <span :class="item.is_pass ? 'level-badge pass' : 'level-badge fail'">
          {{ item.is_pass ? '通过' : item.blocked ? '已拦截' : '不通过' }}
        </span>
      </div>

      <div v-if="item.expect_note" class="meta-line">预期备注：{{ item.expect_note }}</div>

      <el-table :data="item.assertion_results" border size="small">
        <el-table-column prop="id" label="编号" width="70" />
        <el-table-column label="类型" width="120">
          <template #default="{ row }">{{ typeLabel(row.type) }}</template>
        </el-table-column>
        <el-table-column prop="expect" label="断言" min-width="220" />
        <el-table-column label="结果" width="80" align="center">
          <template #default="{ row }">
            <span :class="row.result === 'pass' ? 'level-badge pass' : 'level-badge fail'">
              {{ row.result === 'pass' ? '通过' : '不通过' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="evidence" label="图中依据" min-width="220" show-overflow-tooltip />
      </el-table>

      <el-collapse v-if="item.vlm_raw_response">
        <el-collapse-item title="打分模型原始返回" name="raw">
          <pre class="box">{{ item.vlm_raw_response }}</pre>
        </el-collapse-item>
      </el-collapse>
    </div>

    <div v-if="!loading && !results.length" class="card muted">该任务暂无结果。</div>
  </section>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, CASE_TYPE_LABELS, exportUrl, LEVEL_LABELS, LEVEL_MAP } from '../api'

const route = useRoute()
const router = useRouter()

// 四维展示顺序：准确性看断言通过率，其余三维看档位
const DIMENSIONS = ['准确性', '相关性', '完整度', '可读性']
// 断言类型中文名，需与后端枚举保持一致
const TYPE_LABELS = {
  entity: '主体存在',
  attr: '属性相符',
  spatial: '空间关系',
  count: '数量正确',
  coverage: '区域占比',
  palette: '主色调',
  lighting: '光照氛围',
  style: '画风媒介',
  negative: '负向约束',
  degenerate: '非糊图/纯色'
}
// 任务状态中文名
const STATUS_LABELS = {
  pending: '排队中',
  running: '执行中',
  finish: '已完成',
  failed: '失败'
}

// 任务基本信息与逐条结果
const task = ref({})
const results = ref([])
const loading = ref(false)
// 轮询定时器；任务未完时每 3 秒刷新一次
let timer = null

const statusLabel = (status) => STATUS_LABELS[status] || status
const typeLabel = (type) => TYPE_LABELS[type] || type

/**
 * 拉取任务详情。任务处于 pending/running 时开启轮询，
 * 一旦完成或失败就停掉定时器，避免空转请求。
 */
async function load() {
  loading.value = true
  try {
    const data = await api.tasks.result(route.params.id)
    task.value = data.task
    results.value = data.results
    if (['pending', 'running'].includes(data.task.status)) {
      ensurePolling()
    } else if (timer) {
      clearInterval(timer)
      timer = null
    }
  } finally {
    loading.value = false
  }
}

// 幂等开启轮询：已有定时器时直接返回，防止重复叠加
function ensurePolling() {
  if (timer) return
  timer = setInterval(load, 3000)
}

// 导出走浏览器直接下载，所以要先拿到完整后端地址
async function handleExport() {
  const url = await exportUrl(route.params.id)
  window.open(url, '_blank')
}

onMounted(load)
// 离开页面必须清掉定时器，否则会一直请求已卸载的组件
onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>
