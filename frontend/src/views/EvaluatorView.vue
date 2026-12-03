<template>
  <section class="page">
    <div class="toolbar">
      <div class="toolbar-hint">
        评估器版本保存评测提示词与评分规则快照，任务创建后不受后续修改影响。点击卡片查看完整内容。
      </div>
      <div style="display: flex; align-items: center; gap: 10px">
        <el-radio-group v-model="viewMode" size="small">
          <el-radio-button label="card">卡片</el-radio-button>
          <el-radio-button label="shelf">书架</el-radio-button>
        </el-radio-group>
        <el-button type="primary" @click="openDialog">新建版本</el-button>
      </div>
    </div>

    <div v-loading="loading" class="shelf-grid" :class="`mode-${viewMode}`">
      <div v-for="item in versions" :key="item.id" class="version-card" @click="showDetail(item)">
        <div class="name">{{ item.version_name }}</div>
        <div class="desc">{{ item.description || item.prompt_content || '暂无描述' }}</div>
        <div class="meta">
          <span>{{ item.case_count }} 条用例 · {{ item.created_at }}</span>
          <el-button link type="primary" @click.stop="copyVersion(item)">复制</el-button>
        </div>
      </div>
    </div>

    <div v-if="!loading && !versions.length" class="card muted">
      暂无评估器版本，点击右上角「新建版本」创建。
    </div>

    <el-dialog v-model="detailVisible" :title="detail.version_name" width="720px">
      <div class="meta-line" style="margin-bottom: 12px">
        创建时间 {{ detail.created_at }} · {{ detail.case_count }} 条用例
      </div>
      <h3 class="section-title">评测提示词</h3>
      <div class="text-block">{{ detail.prompt_content || '未填写' }}</div>
      <h3 class="section-title" style="margin-top: 14px">评分规则</h3>
      <div class="text-block">{{ detail.score_rule || '未填写' }}</div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
        <el-button type="primary" @click="copyVersion(detail)">复制为新版本</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="visible" :title="dialogTitle" width="680px">
      <el-form :model="form" label-width="96px">
        <el-form-item label="版本名" required>
          <el-input v-model="form.version_name" placeholder="如 v1.1 断言三档" />
        </el-form-item>
        <el-form-item label="评测提示词">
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

// 版本列表、视图模式（卡片/书架）、两个弹窗（详情 / 新建）的开关与表单
const versions = ref([])
const loading = ref(false)
const viewMode = ref('card')
const visible = ref(false)
const detailVisible = ref(false)
const saving = ref(false)
const detail = ref({})
const dialogTitle = ref('新建评估器版本')

// 新建与复制共用同一个表单结构
const emptyForm = () => ({
  version_name: '',
  prompt_content: '',
  score_rule: '',
  description: ''
})
const form = reactive(emptyForm())

// 拉取全部评估器版本（后端按 id 倒序，最新版本在最前）
async function load() {
  loading.value = true
  try {
    versions.value = await api.evaluators.list()
  } finally {
    loading.value = false
  }
}

// 点击卡片：弹窗展示完整的提示词与评分规则
function showDetail(item) {
  detail.value = item
  detailVisible.value = true
}

// 新建：清空表单后打开弹窗
function openDialog() {
  dialogTitle.value = '新建评估器版本'
  Object.assign(form, emptyForm())
  visible.value = true
}

// 复制：把当前版本内容带进新建表单，版本名追加「-副本」后缀
function copyVersion(item) {
  detailVisible.value = false
  dialogTitle.value = `复制 ${item.version_name}`
  Object.assign(form, emptyForm(), {
    version_name: `${item.version_name}-副本`,
    prompt_content: item.prompt_content || '',
    score_rule: item.score_rule || '',
    description: item.description || ''
  })
  visible.value = true
}

// 保存新版本；版本名必填，前后空格会去掉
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
