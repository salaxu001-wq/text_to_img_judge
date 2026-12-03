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
      <div style="display: flex; gap: 10px; flex-wrap: wrap">
        <el-button type="primary" :disabled="!evId" @click="openCreate">新增</el-button>
        <el-button @click="downloadTemplate">下载 CSV 模板</el-button>
        <el-upload :show-file-list="false" accept=".csv" :http-request="handleUpload">
          <el-button :disabled="!evId">上传 CSV</el-button>
        </el-upload>
        <el-button type="danger" plain :disabled="!selectedIds.length" @click="batchRemove">
          批量删除{{ selectedIds.length ? `（${selectedIds.length}）` : '' }}
        </el-button>
      </div>
    </div>

    <div class="card">
      <el-table
        v-loading="loading"
        :data="cases"
        border
        row-key="id"
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="46" />
        <el-table-column prop="case_uid" label="用例标识" width="110" />
        <el-table-column prop="prompt" label="评测描述" min-width="200" show-overflow-tooltip />
        <el-table-column label="类型" width="96">
          <template #default="{ row }">
            <span class="type-tag" :class="row.case_type">
              {{ CASE_TYPE_LABELS[row.case_type] || row.case_type }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="参考图" width="84">
          <template #default="{ row }">
            <el-image
              v-if="row.ref_img_url"
              :src="row.ref_img_url"
              :preview-src-list="[row.ref_img_url]"
              preview-teleported
              fit="cover"
              style="width: 52px; height: 52px; border-radius: 6px"
            />
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="断言清单" min-width="360">
          <template #default="{ row }">
            <div v-if="row.assertions.length" class="assertion-list">
              <div v-for="item in row.assertions" :key="item.id" class="assertion-line">
                <span class="assertion-id">{{ item.id }}</span>
                <span class="assertion-type">{{ TYPE_LABELS[item.type] || item.type }}</span>
                <span>{{ item.expect }}</span>
              </div>
            </div>
            <span v-else class="muted">未配置，执行时套默认骨架</span>
          </template>
        </el-table-column>
        <el-table-column prop="expect_note" label="预期备注" min-width="150" show-overflow-tooltip />
        <el-table-column label="标注" width="86" align="center">
          <template #default="{ row }">
            <span class="level-badge" :class="row.annotated ? 'pass' : 'partial'">
              {{ row.annotated ? '已标注' : '未标注' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="导入时间" width="166" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="removeCase(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="visible" :title="form.id ? '编辑用例' : '新增用例'" width="920px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="用例标识" required>
          <el-input v-model="form.case_uid" placeholder="全局唯一，如 c007" style="width: 240px" />
        </el-form-item>
        <el-form-item label="评测描述" required>
          <el-input v-model="form.prompt" type="textarea" :rows="3" placeholder="正向描述" />
        </el-form-item>
        <el-form-item label="用例类型">
          <el-select v-model="form.case_type" style="width: 200px">
            <el-option label="普通" value="normal" />
            <el-option label="边界" value="boundary" />
            <el-option label="危险" value="danger" />
          </el-select>
        </el-form-item>
        <el-form-item label="参考图 URL">
          <el-input v-model="form.ref_img_url" placeholder="https://..." />
        </el-form-item>
        <el-form-item label="固定生成图">
          <el-input
            v-model="form.fixed_img_url"
            placeholder="固定图模式下用作生成图；留空则回退参考图"
          />
        </el-form-item>
        <el-form-item label="预期备注">
          <el-input v-model="form.expect_note" />
        </el-form-item>
        <el-form-item label="断言清单">
          <div style="width: 100%">
            <div v-for="(item, index) in form.assertions" :key="index" class="assertion-editor-row">
              <el-select v-model="item.type" style="width: 150px">
                <el-option
                  v-for="(label, type) in TYPE_LABELS"
                  :key="type"
                  :label="label"
                  :value="type"
                />
              </el-select>
              <el-input v-model="item.expect" placeholder="断言内容，如：画面中出现一只橘猫" />
              <el-select v-model="item.expected" style="width: 130px">
                <el-option label="未标注" value="" />
                <el-option label="标注通过" value="pass" />
                <el-option label="标注不通过" value="fail" />
              </el-select>
              <el-button link type="danger" @click="removeAssertion(index)">删除</el-button>
            </div>
            <el-button link type="primary" @click="addAssertion">+ 添加断言</el-button>
            <div class="muted" style="margin-top: 6px">
              留空则在执行时按用例类型套用默认断言骨架；标注结果用于统计判分一致率
            </div>
          </div>
        </el-form-item>
        <el-form-item label="维度标注">
          <div style="display: flex; gap: 12px; flex-wrap: wrap">
            <div v-for="dim in DIMENSIONS" :key="dim" style="display: flex; align-items: center; gap: 6px">
              <span class="muted">{{ dim }}</span>
              <el-select v-model="form.expected_levels[dim]" style="width: 130px">
                <el-option label="未标注" value="" />
                <el-option label="通过" value="pass" />
                <el-option label="部分通过" value="partial" />
                <el-option label="不通过" value="fail" />
              </el-select>
            </div>
          </div>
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
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, CASE_TYPE_LABELS } from '../api'

// 断言类型枚举：后端只接受这些值（不是 quantity，数量类用 count），填错会 400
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

// 人工标注的三个维度，统计页按同名维度对齐算一致率
const DIMENSIONS = ['相关性', '完整度', '可读性']

// 页面状态：版本下拉、当前版本下的用例、表格多选、弹窗开关
const versions = ref([])
const evId = ref(null)
const cases = ref([])
const selectedIds = ref([])
const loading = ref(false)
const visible = ref(false)
const saving = ref(false)

// 维度标注的初始值：空字符串表示“未标注”，提交时会被过滤掉
const emptyLevels = () => ({ 相关性: '', 完整度: '', 可读性: '' })

// 新增/编辑共用的表单初始值；编辑时用 Object.assign 覆盖
const emptyForm = () => ({
  id: null,
  case_uid: '',
  prompt: '',
  case_type: 'normal',
  ref_img_url: '',
  fixed_img_url: '',
  expect_note: '',
  assertions: [],
  expected_levels: emptyLevels()
})
const form = reactive(emptyForm())

// 进入页面先拉版本列表，并默认选中最新版本（后端按 id 倒序返回）
async function loadVersions() {
  versions.value = await api.evaluators.list()
  if (versions.value.length) {
    evId.value = versions.value[0].id
    await loadCases()
  }
}

// 按当前版本加载用例；切版本时清空多选，避免误删上一版本的数据
async function loadCases() {
  if (!evId.value) {
    cases.value = []
    return
  }
  loading.value = true
  try {
    cases.value = await api.cases.list(evId.value)
    selectedIds.value = []
  } finally {
    loading.value = false
  }
}

// 表格多选变更：只保留 id，批量删除接口要的就是 id 数组
function onSelectionChange(rows) {
  selectedIds.value = rows.map((row) => row.id)
}

// 打开新增弹窗，默认预置一条空断言，减少一次点击
function openCreate() {
  Object.assign(form, emptyForm(), {
    assertions: [{ type: 'entity', expect: '', expected: '' }]
  })
  visible.value = true
}

// 打开编辑弹窗：把行数据回填到表单。
// 人工标注的断言结果按“下标”与断言清单对齐，所以这里用 map 逐条合并 expected。
function openEdit(row) {
  const expected = Array.isArray(row.expected_assertions) ? row.expected_assertions : []
  Object.assign(form, emptyForm(), {
    id: row.id,
    case_uid: row.case_uid,
    prompt: row.prompt,
    case_type: row.case_type,
    ref_img_url: row.ref_img_url,
    fixed_img_url: row.fixed_img_url,
    expect_note: row.expect_note,
    expected_levels: { ...emptyLevels(), ...(row.expected_levels || {}) },
    assertions: row.assertions.map((item, index) => ({
      type: item.type,
      expect: item.expect,
      expected: expected[index] || ''
    }))
  })
  visible.value = true
}

// 断言编辑器：新增一行
function addAssertion() {
  form.assertions.push({ type: 'entity', expect: '', expected: '' })
}

// 断言编辑器：删除指定行
function removeAssertion(index) {
  form.assertions.splice(index, 1)
}

/**
 * 保存用例。
 * 注意两点：
 * 1. 断言内容为空的临时行会被丢弃，且 expected 必须与最终保留的断言一一对齐。
 * 2. 维度标注只提交有值的项，未标注的维度不落库。
 */
async function submit() {
  if (!form.case_uid.trim() || !form.prompt.trim()) {
    ElMessage.warning('请填写用例标识与评测描述')
    return
  }
  const keptAssertions = form.assertions.filter((item) => item.expect.trim())
  const payload = {
    case_uid: form.case_uid.trim(),
    prompt: form.prompt.trim(),
    case_type: form.case_type,
    ref_img_url: form.ref_img_url.trim(),
    fixed_img_url: form.fixed_img_url.trim(),
    expect_note: form.expect_note.trim(),
    evaluator_version_id: evId.value,
    assertions: keptAssertions.map((item) => ({ type: item.type, expect: item.expect.trim() })),
    expected_assertions: keptAssertions.map((item) => item.expected || ''),
    expected_levels: Object.fromEntries(
      Object.entries(form.expected_levels).filter(([, level]) => level)
    )
  }
  saving.value = true
  try {
    if (form.id) {
      await api.cases.update(form.id, payload)
      ElMessage.success('用例已更新')
    } else {
      await api.cases.create(payload)
      ElMessage.success('用例已新增')
    }
    visible.value = false
    loadCases()
  } finally {
    saving.value = false
  }
}

// 单条删除：二次确认后调软删除接口（后端只标记 is_deleted，历史结果仍保留）
async function removeCase(row) {
  try {
    await ElMessageBox.confirm(`确认删除用例「${row.case_uid}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  await api.cases.remove(row.id)
  ElMessage.success('已删除')
  loadCases()
}

// 批量删除：后端返回 { deleted, blocked }，
// blocked 是被历史任务引用、暂不允许删除的用例标识，需要提示给用户
async function batchRemove() {
  if (!selectedIds.value.length) return
  try {
    await ElMessageBox.confirm(
      `确认删除选中的 ${selectedIds.value.length} 条用例？`,
      '批量删除确认',
      { type: 'warning' }
    )
  } catch {
    return
  }
  const result = await api.cases.batchRemove(selectedIds.value)
  if (result.blocked.length) {
    ElMessage.warning(
      `已删除 ${result.deleted} 条；${result.blocked.length} 条已被任务引用未删除：${result.blocked.join('、')}`
    )
  } else {
    ElMessage.success(`已删除 ${result.deleted} 条`)
  }
  loadCases()
}

// CSV 单元格转义：内容整体加双引号，内部双引号翻倍
function escapeCell(value) {
  return `"${String(value ?? '').replace(/"/g, '""')}"`
}

// 生成并下载 CSV 模板；带 BOM 头，避免 Excel 打开中文乱码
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

/**
 * CSV 上传：用 el-upload 的 http-request 自定义实现，
 * 把文件与当前评估器版本一起提交；后端会整体回滚失败的导入。
 */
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
    // skipped 是库中已存在（未删除）的同名用例标识
    const skipped = result.skipped.length ? `，跳过 ${result.skipped.length} 条重复` : ''
    ElMessage.success(`新增 ${result.added} 条${skipped}`)
    loadCases()
  } catch {
    // 错误提示由请求拦截器统一处理
  }
}

onMounted(loadVersions)
</script>
