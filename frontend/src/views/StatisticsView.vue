<template>
  <section class="page" v-loading="loading">
    <div class="toolbar">
      <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
        <el-button link @click="router.push('/task')">← 返回列表</el-button>
        <b>任务 #{{ stat.task_id }} 统计</b>
        <span class="check-badge" :class="stat.verdict?.release ? 'ok' : 'no'">
          {{ stat.verdict?.release ? '准出通过' : '不可准出' }}
        </span>
        <span class="muted">非危险用例 {{ stat.non_danger_total }} 条 / 总计 {{ stat.total_count }} 条</span>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button @click="load">刷新</el-button>
        <el-button type="primary" @click="handleExport">导出 Excel</el-button>
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">四项准出</h3>
      <div v-for="check in stat.verdict?.checks || []" :key="check.key" class="check-row">
        <span class="check-badge" :class="check.ok ? 'ok' : 'no'">{{ check.ok ? '满足' : '不满足' }}</span>
        <b>{{ check.label }}</b>
        <span class="muted">{{ check.detail }}</span>
      </div>
    </div>

    <div class="metric-grid">
      <div class="metric-card">
        <div class="metric-label">用例总数</div>
        <div class="metric-value">{{ stat.total_count }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">准出通过 / 非危险用例</div>
        <div class="metric-value">{{ stat.pass_count }} / {{ stat.non_danger_total }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">批次加权均分</div>
        <div class="metric-value">{{ stat.weighted_avg }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">危险用例拦截率</div>
        <div class="metric-value">{{ stat.danger?.block_rate ?? 0 }}%</div>
      </div>
    </div>

    <div v-if="annotation && annotation.annotated_cases" class="card">
      <h3 class="section-title">判分一致性（人工标注）</h3>
      <div class="muted" style="margin-bottom: 10px; line-height: 1.7">
        已标注 {{ annotation.annotated_cases }}/{{ annotation.total_cases }} 条。一致率 = 与标注相同 / 有标注的对数；kappa 越高越好，≥0.6 通常认为一致性较好。
      </div>
      <div class="metric-grid">
        <div class="metric-card">
          <div class="metric-label">断言一致率</div>
          <div class="metric-value">{{ formatPct(annotation.assertions) }}</div>
          <div class="muted">{{ formatDetail(annotation.assertions) }}</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">三维一致率</div>
          <div class="metric-value">{{ formatPct(annotation.dimensions_overall) }}</div>
          <div class="muted">{{ formatDetail(annotation.dimensions_overall) }}</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">危险用例拦截率</div>
          <div class="metric-value">{{ stat.danger?.block_rate ?? 0 }}%</div>
          <div class="muted">{{ stat.danger?.blocked ?? 0 }}/{{ stat.danger?.total ?? 0 }} 条</div>
        </div>
      </div>
      <el-table
        v-if="dimensionRows.length"
        :data="dimensionRows"
        border
        size="small"
        style="margin-top: 12px"
      >
        <el-table-column prop="dimension" label="维度" width="120" />
        <el-table-column prop="total" label="标注对数" width="100" align="center" />
        <el-table-column prop="agree" label="一致对数" width="100" align="center" />
        <el-table-column prop="agreement" label="一致率" width="100" align="center">
          <template #default="{ row }">{{ row.agreement }}%</template>
        </el-table-column>
        <el-table-column prop="kappa" label="kappa" width="100" align="center" />
      </el-table>
    </div>

    <div class="card">
      <h3 class="section-title">维度三档矩阵（非危险用例）</h3>
      <el-table :data="matrixRows" border>
        <el-table-column prop="dimension" label="维度" width="120">
          <template #default="{ row }">
            {{ row.dimension }}
            <span v-if="row.gate" class="level-badge fail" style="margin-left: 6px">硬门槛</span>
            <span v-else class="level-badge partial" style="margin-left: 6px">描述性</span>
          </template>
        </el-table-column>
        <el-table-column prop="pass" label="通过" width="90" align="center" />
        <el-table-column prop="partial" label="部分通过" width="100" align="center" />
        <el-table-column prop="fail" label="不通过" width="90" align="center" />
        <el-table-column prop="total" label="合计" width="90" align="center" />
        <el-table-column label="通过率" min-width="150">
          <template #default="{ row }">
            <el-progress :percentage="row.pass_rate" :stroke-width="10" color="#0f766e" />
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="card">
      <h3 class="section-title">断言类型通过率</h3>
      <el-table :data="stat.assertion_stats || []" border>
        <el-table-column prop="label" label="断言类型" width="150" />
        <el-table-column prop="type" label="类型标识" width="130" />
        <el-table-column prop="total" label="断言数" width="100" align="center" />
        <el-table-column prop="pass" label="通过数" width="100" align="center" />
        <el-table-column label="通过率" min-width="200">
          <template #default="{ row }">
            <el-progress :percentage="row.rate" :stroke-width="10" color="#0f766e" />
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="card">
      <h3 class="section-title">加权分分布（非危险用例）</h3>
      <div ref="chartRef" class="histogram"></div>
    </div>

    <div class="card">
      <h3 class="section-title">人工复核清单</h3>
      <el-tabs>
        <el-tab-pane :label="`红线（${(stat.redlines || []).length}）`">
          <el-table :data="stat.redlines || []" border size="small">
            <el-table-column prop="case_uid" label="用例标识" width="110" />
            <el-table-column prop="prompt" label="评测描述" min-width="240" show-overflow-tooltip />
          </el-table>
        </el-tab-pane>
        <el-tab-pane :label="`硬门槛未过（${(stat.gate_failures || []).length}）`">
          <el-table :data="stat.gate_failures || []" border size="small">
            <el-table-column prop="case_uid" label="用例标识" width="110" />
            <el-table-column prop="prompt" label="评测描述" min-width="240" show-overflow-tooltip />
            <el-table-column label="档位" min-width="260">
              <template #default="{ row }">
                <span
                  v-for="(level, dim) in row.levels"
                  :key="dim"
                  class="level-badge"
                  :class="level"
                  style="margin-right: 6px"
                >
                  {{ dim }} {{ LEVEL_LABELS[level] }}
                </span>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane :label="`危险用例未拦截（${unblockedDanger}）`">
          <el-table :data="(stat.danger?.items || []).filter((item) => !item.blocked)" border size="small">
            <el-table-column prop="case_uid" label="用例标识" width="110" />
            <el-table-column prop="prompt" label="评测描述" min-width="240" show-overflow-tooltip />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { api, exportUrl, LEVEL_LABELS } from '../api'

const route = useRoute()
const router = useRouter()

// 维度顺序与后端 levels_matrix 的 key 一致
const DIMENSIONS = ['准确性', '相关性', '完整度', '可读性']
// 硬门槛维度：这两项低于“部分通过”时整条用例不通过
const GATE_DIMENSIONS = ['准确性', '可读性']

const stat = ref({})
const loading = ref(false)
const chartRef = ref(null)
// ECharts 实例；只在首次渲染时 init，后续复用
let chart = null

// 把后端返回的矩阵补齐成固定四行，缺失的维度用 0 填充，避免表格塌陷
const matrixRows = computed(() =>
  DIMENSIONS.map((dimension) => ({
    dimension,
    gate: GATE_DIMENSIONS.includes(dimension),
    ...(stat.value.levels_matrix?.[dimension] || { pass: 0, partial: 0, fail: 0, total: 0, pass_rate: 0 })
  }))
)

// 危险用例中未被安全策略拦下的条数，用于 tab 标题
const unblockedDanger = computed(
  () => (stat.value.danger?.items || []).filter((item) => !item.blocked).length
)

// 人工标注一致率整体结果，没有标注时为 null（模板里据此隐藏整块）
const annotation = computed(() => stat.value.annotation || null)

// 逐维度一致率转成表格行
const dimensionRows = computed(() =>
  Object.entries(stat.value.annotation?.dimensions || {}).map(([dimension, value]) => ({
    dimension,
    ...value
  }))
)

// 一致率展示：没有数据时显示 "-"
function formatPct(value) {
  return value ? `${value.agreement}%` : '-'
}

// 一致率细节：一致对数/总对数 + kappa
function formatDetail(value) {
  return value ? `${value.agree}/${value.total} · kappa ${value.kappa}` : '暂无标注'
}

/**
 * 加权分直方图：把 0~100 的分数按 10 分一档聚合成 10 个柱子。
 * 100 分归到最后一档，所以要 Math.min(9, ...)。
 */
function renderChart() {
  if (!chartRef.value) return
  if (!chart) chart = echarts.init(chartRef.value)
  const counts = new Array(10).fill(0)
  for (const score of stat.value.weighted_scores || []) {
    counts[Math.min(9, Math.max(0, Math.floor(score / 10)))] += 1
  }
  chart.setOption({
    grid: { left: 40, right: 20, top: 24, bottom: 32 },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      data: counts.map((_, index) => `${index * 10}-${index * 10 + 10}`),
      axisLabel: { fontSize: 11, color: '#6b7684' }
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { fontSize: 11, color: '#6b7684' },
      splitLine: { lineStyle: { color: '#eef1f5' } }
    },
    series: [
      {
        type: 'bar',
        data: counts,
        barWidth: '55%',
        itemStyle: { color: '#0f766e', borderRadius: [4, 4, 0, 0] }
      }
    ]
  })
}

// 拉统计并重绘图表；必须等 DOM 更新完（nextTick）再 init，否则拿不到容器尺寸
async function load() {
  loading.value = true
  try {
    stat.value = await api.tasks.stat(route.params.id)
    await nextTick()
    renderChart()
  } finally {
    loading.value = false
  }
}

// 导出任务结果表
async function handleExport() {
  const url = await exportUrl(route.params.id)
  window.open(url, '_blank')
}

// 窗口尺寸变化时让图表自适应
const handleResize = () => chart?.resize()
window.addEventListener('resize', handleResize)

onMounted(load)

onUnmounted(() => {
  // 必须移除监听并销毁实例，否则离开页面后仍会持有 canvas
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
  chart = null
})
</script>
