<template>
  <section class="page">
    <div class="toolbar">
      <div class="toolbar-hint">
        评估器版本保存评测 Prompt 与评分规则快照，任务创建后不受后续修改影响。
      </div>
      <el-button type="primary" @click="openDialog">新建版本</el-button>
    </div>

    <div class="card">
      <el-table v-loading="loading" :data="versions" border>
        <el-table-column prop="version_name" label="版本名" width="200" />
        <el-table-column prop="prompt_content" label="评测 Prompt" min-width="260" show-overflow-tooltip />
        <el-table-column prop="score_rule" label="评分规则" min-width="220" show-overflow-tooltip />
        <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
        <el-table-column prop="case_count" label="用例数" width="90" align="center" />
        <el-table-column prop="created_at" label="创建时间" width="170" />
      </el-table>
    </div>

    <el-dialog v-model="visible" title="新建评估器版本" width="680px">
      <el-form :model="form" label-width="96px">
        <el-form-item label="版本名" required>
          <el-input v-model="form.version_name" placeholder="如 v1.1 断言三档" />
        </el-form-item>
        <el-form-item label="评测 Prompt">
          <el-input v-model="form.prompt_content" type="textarea" :rows="5" placeholder="给打分模型的角色设定与判定口径" />
        </el-form-item>
        <el-form-item label="评分规则">
          <el-input v-model="form.score_rule" type="textarea" :rows="5" placeholder="三档 rubric 与红线口径" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" placeholder="用途备注" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const versions = ref([])
const loading = ref(false)
const visible = ref(false)
const saving = ref(false)

const emptyForm = () => ({
  version_name: '',
  prompt_content: '',
  score_rule: '',
  description: ''
})
const form = reactive(emptyForm())

async function load() {
  loading.value = true
  try {
    versions.value = await api.evaluators.list()
  } finally {
    loading.value = false
  }
}

function openDialog() {
  Object.assign(form, emptyForm())
  visible.value = true
}

async function submit() {
  if (!form.version_name.trim()) {
    ElMessage.warning('请填写版本名')
    return
  }
  saving.value = true
  try {
    await api.evaluators.create({ ...form, version_name: form.version_name.trim() })
    ElMessage.success('评估器版本已创建')
    visible.value = false
    load()
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
