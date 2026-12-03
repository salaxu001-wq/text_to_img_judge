<template>
  <section class="page">
    <div class="toolbar">
      <div class="toolbar-hint">任务创建后由后端串行执行，列表每 3 秒自动刷新状态。</div>
      <el-button type="primary" @click="openDialog">新建任务</el-button>
    </div>

    <div class="card">
      <el-table v-loading="loading" :data="tasks" border>
        <el-table-column prop="task_name" label="任务名" min-width="180" show-overflow-tooltip />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <span class="status-pill" :class="row.status">{{ statusLabel(row.status) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="判定进度" width="120" align="center">
          <template #default="{ row }">{{ row.judged_count }} / {{ row.total_count }}</template>
        </el-table-column>
        <el-table-column label="准出通过 / 非危险用例" width="180" align="center">
          <template #default="{ row }">
            {{ row.pass_count }} / {{ row.non_danger_count }}
          </template>
        </el-table-column>
        <el-table-column label="危险用例" width="96" align="center">
          <template #default="{ row }">
            <span :class="{ 'danger-text': row.danger_count > 0 }">{{ row.danger_count }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170" />
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/task/${row.id}`)">详情</el-button>
            <el-button link type="primary" @click="router.push(`/stat/${row.id}`)">统计</el-button>
            <el-button link type="primary" @click="handleExport(row.id)">导出</el-button>
            <el-tooltip v-if="row.error_message" :content="row.error_message" placement="top">
              <el-button link type="danger">失败原因</el-button>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="visible" title="新建评测任务" width="860px">
      <el-form :model="form" label-width="104px">
        <el-form-item label="任务名" required>
          <el-input v-model="form.task_name" placeholder="如 8 月首批回归" />
        </el-form-item>
        <el-form-item label="评估器版本">
          <el-select v-model="form.evaluator_version_id" style="width: 260px" @change="loadDialogCases">
            <el-option v-for="item in versions" :key="item.id" :label="item.version_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="被测模型">
          <el-select v-model="form.model_id" clearable placeholder="使用默认配置" style="width: 260px">
            <el-option v-for="item in modelApis" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="打分接口">
          <el-select v-model="form.vlm_id" clearable placeholder="使用默认配置" style="width: 260px">
            <el-option v-for="item in vlmApis" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="选择用例">
          <div style="width: 100%">
            <div class="muted" style="margin-bottom: 8px">
              已选 {{ selectedIds.length }} 条，共 {{ dialogCases.length }} 条
            </div>
            <el-table
              :data="dialogCases"
              border
              max-height="320"
              size="small"
              @selection-change="onSelectionChange"
            >
              <el-table-column type="selection" width="46" />
              <el-table-column prop="case_uid" label="用例标识" width="110" />
              <el-table-column prop="prompt" label="评测描述" min-width="240" show-overflow-tooltip />
              <el-table-column label="类型" width="90">
                <template #default="{ row }">
                  <span class="type-tag" :class="row.case_type">
                    {{ CASE_TYPE_LABELS[row.case_type] || row.case_type }}
                  </span>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">创建并执行</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api, CASE_TYPE_LABELS, exportUrl } from '../api'

const router = useRouter()

const tasks = ref([])
const versions = ref([])
const modelApis = ref([])
const vlmApis = ref([])
const dialogCases = ref([])
const selectedIds = ref([])
const loading = ref(false)
const saving = ref(false)
const visible = ref(false)
let timer = null

const form = reactive({
  task_name: '',
  evaluator_version_id: null,
  model_id: null,
  vlm_id: null
})

const STATUS_LABELS = {
  pending: '排队中',
  running: '执行中',
  finish: '已完成',
  failed: '失败'
}

const statusLabel = (status) => STATUS_LABELS[status] || status

function onSelectionChange(rows) {
  selectedIds.value = rows.map((row) => row.id)
}

async function load() {
  loading.value = true
  try {
    tasks.value = await api.tasks.list()
  } finally {
    loading.value = false
  }
}

async function loadOptions() {
  versions.value = await api.evaluators.list()
  const enabled = await api.apis.list({ enabled: true })
  modelApis.value = enabled.filter((item) => item.kind === 't2i')
  vlmApis.value = enabled.filter((item) => item.kind === 'vlm')
}

async function loadDialogCases() {
  selectedIds.value = []
  if (!form.evaluator_version_id) {
    dialogCases.value = []
    return
  }
  dialogCases.value = await api.cases.list(form.evaluator_version_id)
}

async function openDialog() {
  Object.assign(form, {
    task_name: '',
    evaluator_version_id: versions.value[0]?.id ?? null,
    model_id: modelApis.value.find((item) => item.is_default)?.id ?? null,
    vlm_id: vlmApis.value.find((item) => item.is_default)?.id ?? null
  })
  visible.value = true
  await loadDialogCases()
}

async function submit() {
  if (!form.task_name.trim()) {
    ElMessage.warning('请填写任务名')
    return
  }
  if (!form.evaluator_version_id) {
    ElMessage.warning('请选择评估器版本')
    return
  }
  if (!selectedIds.value.length) {
    ElMessage.warning('请至少选择一条用例')
    return
  }
  saving.value = true
  try {
    const result = await api.tasks.create({
      task_name: form.task_name.trim(),
      evaluator_version_id: form.evaluator_version_id,
      case_ids: selectedIds.value,
      model_id: form.model_id || null,
      vlm_id: form.vlm_id || null
    })
    ElMessage.success(`任务已创建，共 ${result.total_count} 条用例`)
    visible.value = false
    await load()
    router.push(`/task/${result.id}`)
  } finally {
    saving.value = false
  }
}

async function handleExport(taskId) {
  const url = await exportUrl(taskId)
  window.open(url, '_blank')
}

onMounted(async () => {
  await loadOptions()
  await load()
  timer = setInterval(load, 3000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>
