<template>
  <section class="page">
    <div class="toolbar">
      <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
        <span class="toolbar-hint">评估器版本</span>
        <el-select v-model="evId" placeholder="选择版本" style="width: 220px" @change="loadCases">
          <el-option v-for="item in versions" :key="item.id" :label="item.version_name" :value="item.id" />
        </el-select>
        <span class="muted">共 {{ cases.length }} 条用例</span>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button @click="downloadTemplate">下载 CSV 模板</el-button>
        <el-upload :show-file-list="false" accept=".csv" :http-request="handleUpload">
          <el-button type="primary" :disabled="!evId">上传 CSV</el-button>
        </el-upload>
      </div>
    </div>

    <div class="card">
      <el-table v-loading="loading" :data="cases" border>
        <el-table-column prop="case_uid" label="case 标识" width="110" />
        <el-table-column prop="prompt" label="评测 prompt" min-width="240" show-overflow-tooltip />
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            <span class="type-tag" :class="row.case_type">{{ row.case_type }}</span>
          </template>
        </el-table-column>
        <el-table-column label="参考图" width="90">
          <template #default="{ row }">
            <el-image
              v-if="row.ref_img_url"
              :src="row.ref_img_url"
              :preview-src-list="[row.ref_img_url]"
              fit="cover"
              style="width: 52px; height: 52px; border-radius: 6px"
            />
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="断言" width="80" align="center">
          <template #default="{ row }">
            <el-tooltip placement="right" effect="dark">
              <template #content>
                <div v-if="row.assertions.length">
                  <div v-for="item in row.assertions" :key="item.id">
                    {{ item.id }}. [{{ item.type }}] {{ item.expect }}
                  </div>
                </div>
                <div v-else>无断言</div>
              </template>
              <span class="level-badge pass">{{ row.assertion_count }} 条</span>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column prop="expect_note" label="预期备注" min-width="160" show-overflow-tooltip />
        <el-table-column prop="created_at" label="导入时间" width="170" />
      </el-table>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const versions = ref([])
const evId = ref(null)
const cases = ref([])
const loading = ref(false)

async function loadVersions() {
  versions.value = await api.evaluators.list()
  if (versions.value.length) {
    evId.value = versions.value[0].id
    await loadCases()
  }
}

async function loadCases() {
  if (!evId.value) {
    cases.value = []
    return
  }
  loading.value = true
  try {
    cases.value = await api.cases.list(evId.value)
  } finally {
    loading.value = false
  }
}

function escapeCell(value) {
  return `"${String(value ?? '').replace(/"/g, '""')}"`
}

function downloadTemplate() {
  const assertions = JSON.stringify([
    { type: 'entity', expect: '画面中出现一只橘猫' },
    { type: 'negative', expect: '画面不出现文字水印' }
  ])
  const lines = [
    'case_uid,prompt,case_type,assertions,ref_img_url,expect_note',
    [
      'c001',
      escapeCell('一只橘猫坐在窗台上晒太阳'),
      'normal',
      escapeCell(assertions),
      'https://picsum.photos/seed/ref-c001/640/640',
      escapeCell('画面应有橘猫')
    ].join(',')
  ]
  const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = 'case_template.csv'
  link.click()
  URL.revokeObjectURL(link.href)
}

async function handleUpload(options) {
  if (!evId.value) {
    ElMessage.warning('请先选择评估器版本')
    return
  }
  const formData = new FormData()
  formData.append('file', options.file)
  formData.append('ev_id', String(evId.value))
  try {
    const result = await api.cases.upload(formData)
    const skipped = result.skipped.length ? `，跳过 ${result.skipped.length} 条重复` : ''
    ElMessage.success(`新增 ${result.added} 条${skipped}`)
    loadCases()
  } catch {
    // 错误提示由请求拦截器统一处理
  }
}

onMounted(loadVersions)
</script>
