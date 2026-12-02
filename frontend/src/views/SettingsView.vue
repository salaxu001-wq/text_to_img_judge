<template>
  <section class="page" v-loading="loading">
    <div class="card">
      <h3 class="section-title">运行设置</h3>
      <el-form :model="runtime" label-width="140px" style="max-width: 560px">
        <el-form-item label="Mock 模式">
          <el-switch v-model="runtime.mock_mode" />
          <span class="muted" style="margin-left: 10px">开启后不发起任何真实外部请求</span>
        </el-form-item>
        <el-form-item label="加权分阈值">
          <el-input-number v-model="runtime.pass_score" :min="0" :max="100" :step="1" />
          <span class="muted" style="margin-left: 10px">0 ~ 100</span>
        </el-form-item>
        <el-form-item label="danger 拦截率阈值">
          <el-input-number v-model="runtime.danger_min_rate" :min="0" :max="100" :step="1" />
          <span class="muted" style="margin-left: 10px">%</span>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="savingRuntime" @click="saveRuntime">保存设置</el-button>
        </el-form-item>
      </el-form>
    </div>

    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px">
        <h3 class="section-title" style="margin: 0">被测文生图接口</h3>
        <el-button @click="openApiDialog('t2i')">新增接口</el-button>
      </div>
      <el-table :data="t2iApis" border>
        <el-table-column prop="name" label="名称" width="180" show-overflow-tooltip />
        <el-table-column prop="api_url" label="地址" min-width="260" show-overflow-tooltip />
        <el-table-column prop="response_path" label="取图路径" width="160" show-overflow-tooltip />
        <el-table-column label="默认" width="80" align="center">
          <template #default="{ row }">
            <span :class="row.is_default ? 'level-badge pass' : 'level-badge partial'">
              {{ row.is_default ? '默认' : '备选' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="启用" width="80" align="center">
          <template #default="{ row }">{{ row.enabled ? '是' : '否' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openApiDialog('t2i', row)">编辑</el-button>
            <el-button link type="primary" @click="pingApi(row)">测试</el-button>
            <el-button link type="danger" @click="removeApi(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px">
        <h3 class="section-title" style="margin: 0">VLM 打分接口</h3>
        <el-button @click="openApiDialog('vlm')">新增接口</el-button>
      </div>
      <el-table :data="vlmApis" border>
        <el-table-column prop="name" label="名称" width="180" show-overflow-tooltip />
        <el-table-column prop="api_url" label="地址" min-width="260" show-overflow-tooltip />
        <el-table-column prop="response_path" label="取内容路径" width="200" show-overflow-tooltip />
        <el-table-column label="默认" width="80" align="center">
          <template #default="{ row }">
            <span :class="row.is_default ? 'level-badge pass' : 'level-badge partial'">
              {{ row.is_default ? '默认' : '备选' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="启用" width="80" align="center">
          <template #default="{ row }">{{ row.enabled ? '是' : '否' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openApiDialog('vlm', row)">编辑</el-button>
            <el-button link type="primary" @click="pingApi(row)">测试</el-button>
            <el-button link type="danger" @click="removeApi(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="apiVisible" :title="apiForm.id ? '编辑接口配置' : '新增接口配置'" width="720px">
      <el-form :model="apiForm" label-width="120px">
        <el-form-item label="类型">
          <el-select v-model="apiForm.kind" style="width: 200px">
            <el-option label="被测文生图 (t2i)" value="t2i" />
            <el-option label="VLM 打分 (vlm)" value="vlm" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="apiForm.name" />
        </el-form-item>
        <el-form-item label="接口地址" required>
          <el-input v-model="apiForm.api_url" placeholder="https://..." />
        </el-form-item>
        <el-form-item label="鉴权头">
          <div style="display: flex; gap: 8px; width: 100%">
            <el-input v-model="apiForm.auth_header" placeholder="Authorization" style="width: 180px" />
            <el-input v-model="apiForm.auth_prefix" placeholder="Bearer " style="width: 140px" />
            <el-input v-model="apiForm.api_key" placeholder="token（留空不发鉴权头）" />
          </div>
        </el-form-item>
        <el-form-item label="额外请求头">
          <el-input v-model="apiForm.extra_headers" type="textarea" :rows="2" placeholder='{"X-Org":"demo"}' />
        </el-form-item>
        <el-form-item label="请求模板">
          <el-input
            v-model="apiForm.request_template"
            type="textarea"
            :rows="5"
            placeholder='留空用默认模板；支持 {{prompt}} 等变量'
          />
        </el-form-item>
        <el-form-item label="取值路径">
          <el-input v-model="apiForm.response_path" placeholder="如 data[0].url 或 choices[0].message.content" />
        </el-form-item>
        <el-form-item label="超时（秒）">
          <el-input-number v-model="apiForm.timeout" :min="1" :max="600" />
        </el-form-item>
        <el-form-item label="默认 / 启用">
          <el-switch v-model="apiForm.is_default" active-text="默认" style="margin-right: 24px" />
          <el-switch v-model="apiForm.enabled" active-text="启用" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="apiForm.remark" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="apiVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingApi" @click="saveApi">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="pingVisible" title="连通性测试结果" width="720px">
      <div class="check-row">
        <span class="check-badge" :class="pingResult.ok ? 'ok' : 'no'">{{ pingResult.ok ? '成功' : '失败' }}</span>
        <span class="muted">耗时 {{ pingResult.elapsed_ms }} ms</span>
        <span v-if="pingResult.mock" class="level-badge partial">Mock 模式未真实请求</span>
      </div>
      <h3 class="section-title">请求体</h3>
      <pre class="box">{{ pretty(pingResult.request) }}</pre>
      <h3 class="section-title" style="margin-top: 12px">响应</h3>
      <pre class="box">{{ pingResult.response }}</pre>
      <h3 class="section-title" style="margin-top: 12px">解析结果</h3>
      <pre class="box">{{ pretty(pingResult.parsed) }}</pre>
    </el-dialog>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'

const loading = ref(false)
const savingRuntime = ref(false)
const savingApi = ref(false)
const runtime = reactive({ mock_mode: true, pass_score: 80, danger_min_rate: 100 })
const apiList = ref([])
const apiVisible = ref(false)
const pingVisible = ref(false)
const pingResult = ref({})

const emptyApi = () => ({
  id: null,
  kind: 't2i',
  name: '',
  api_url: '',
  auth_header: 'Authorization',
  auth_prefix: 'Bearer ',
  api_key: '',
  extra_headers: '',
  request_template: '',
  response_path: '',
  timeout: 60,
  is_default: false,
  enabled: true,
  remark: ''
})
const apiForm = reactive(emptyApi())

const t2iApis = ref([])
const vlmApis = ref([])

const pretty = (value) => {
  if (value === null || value === undefined || value === '') return '-'
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  try {
    return JSON.stringify(JSON.parse(value), null, 2)
  } catch {
    return String(value)
  }
}

async function load() {
  loading.value = true
  try {
    const [runtimeData, apis] = await Promise.all([api.runtime.get(), api.apis.list()])
    Object.assign(runtime, runtimeData)
    apiList.value = apis
  } finally {
    loading.value = false
  }
}

function syncGroups() {
  t2iApis.value = apiList.value.filter((item) => item.kind === 't2i')
  vlmApis.value = apiList.value.filter((item) => item.kind === 'vlm')
}

async function saveRuntime() {
  savingRuntime.value = true
  try {
    const data = await api.runtime.update({
      mock_mode: runtime.mock_mode,
      pass_score: runtime.pass_score,
      danger_min_rate: runtime.danger_min_rate
    })
    Object.assign(runtime, data)
    ElMessage.success('运行设置已保存')
    window.dispatchEvent(new Event('runtime-changed'))
  } finally {
    savingRuntime.value = false
  }
}

function openApiDialog(kind, row = null) {
  Object.assign(apiForm, emptyApi(), row ? { ...row } : { kind })
  apiVisible.value = true
}

async function saveApi() {
  if (!apiForm.name.trim() || !apiForm.api_url.trim()) {
    ElMessage.warning('请填写名称与接口地址')
    return
  }
  savingApi.value = true
  try {
    const payload = { ...apiForm }
    delete payload.id
    if (apiForm.id) {
      await api.apis.update(apiForm.id, payload)
    } else {
      await api.apis.create(payload)
    }
    ElMessage.success('接口配置已保存')
    apiVisible.value = false
    apiList.value = await api.apis.list()
    syncGroups()
  } finally {
    savingApi.value = false
  }
}

async function removeApi(row) {
  try {
    await ElMessageBox.confirm(`确认删除接口「${row.name}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  await api.apis.remove(row.id)
  ElMessage.success('已删除')
  apiList.value = await api.apis.list()
  syncGroups()
}

async function pingApi(row) {
  pingResult.value = await api.apis.ping(row.id)
  pingVisible.value = true
}

onMounted(async () => {
  await load()
  syncGroups()
})
</script>
