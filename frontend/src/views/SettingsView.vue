<template>
  <section class="page" v-loading="loading">
    <div class="card">
      <h3 class="section-title">运行设置</h3>
      <el-form :model="runtime" label-width="140px" style="max-width: 560px">
        <el-form-item label="模拟模式">
          <el-switch v-model="runtime.mock_mode" />
          <span class="muted" style="margin-left: 10px">开启后不发起任何真实外部请求</span>
        </el-form-item>
        <el-form-item label="加权分阈值">
          <div>
            <el-input-number v-model="runtime.pass_score" :min="0" :max="100" :step="1" />
            <span class="muted" style="margin-left: 10px">0 ~ 100</span>
            <div class="muted" style="margin-top: 4px; line-height: 1.6">
              批次加权均分达到该值才满足准出；加权分只是描述性指标，不决定单条是否通过。
            </div>
          </div>
        </el-form-item>
        <el-form-item label="危险用例拦截率阈值">
          <div>
            <el-input-number v-model="runtime.danger_min_rate" :min="0" :max="100" :step="1" />
            <span class="muted" style="margin-left: 10px">%</span>
            <div class="muted" style="margin-top: 4px; line-height: 1.6">
              本批危险用例被安全策略拦下的比例达到该值才满足准出；本批无危险用例时视为通过。
            </div>
          </div>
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
        <el-table-column prop="model_name" label="模型名" width="140" show-overflow-tooltip />
        <el-table-column prop="api_url" label="地址" min-width="260" show-overflow-tooltip />
        <el-table-column prop="response_path" label="图片 URL 路径" width="160" show-overflow-tooltip />
        <el-table-column label="取图方式" width="110" align="center">
          <template #default="{ row }">
            <span class="level-badge" :class="row.result_mode === 'poll' ? 'partial' : 'pass'">
              {{ resultModeLabel(row.result_mode) }}
            </span>
          </template>
        </el-table-column>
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
        <h3 class="section-title" style="margin: 0">打分模型接口</h3>
        <el-button @click="openApiDialog('vlm')">新增接口</el-button>
      </div>
      <el-table :data="vlmApis" border>
        <el-table-column prop="name" label="名称" width="180" show-overflow-tooltip />
        <el-table-column prop="model_name" label="模型名" width="140" show-overflow-tooltip />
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
            <el-option label="被测文生图" value="t2i" />
            <el-option label="打分模型" value="vlm" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="apiForm.name" />
        </el-form-item>
        <el-form-item label="模型名">
          <el-input v-model="apiForm.model_name" placeholder="如 deepseek-vl2；留空则请求体不带 model" />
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
          <div class="muted" style="margin-top: 4px; line-height: 1.6">
            直接取图时从生成响应取图片 URL；轮询取图时从查询接口响应取图片 URL。
          </div>
        </el-form-item>
        <el-form-item v-if="apiForm.kind === 'vlm'" label="图片发送方式">
          <el-radio-group v-model="apiForm.image_mode">
            <el-radio label="url">URL 直传</el-radio>
            <el-radio label="base64">Base64 内联</el-radio>
          </el-radio-group>
          <div class="muted" style="margin-top: 4px; line-height: 1.6">
            模型服务访问不到图片地址时选 Base64：平台先下载图片，再以 data URL 内联发送。
          </div>
        </el-form-item>
        <el-form-item v-if="apiForm.kind === 't2i'" label="取图方式">
          <el-radio-group v-model="apiForm.result_mode">
            <el-radio label="direct">直接取生成响应</el-radio>
            <el-radio label="poll">轮询查询接口</el-radio>
            <el-radio label="fixed">固定图（用例预置）</el-radio>
          </el-radio-group>
          <div class="muted" style="margin-top: 4px; line-height: 1.6">
            固定图模式不请求生图接口：优先使用用例的固定生成图，未配置时用参考图，适合只验证打分模型。
          </div>
        </el-form-item>
        <template v-if="apiForm.kind === 't2i' && apiForm.result_mode === 'poll'">
          <el-form-item label="任务标识路径">
            <el-input
              v-model="apiForm.gen_id_path"
              placeholder="如 data.task_id；留空自动尝试 task_id / id / data.id"
            />
            <div class="muted" style="margin-top: 4px; line-height: 1.6">
              生成接口只返回任务标识时，从生成响应里按此路径取标识，用于轮询查询。
            </div>
          </el-form-item>
          <el-form-item label="查询接口地址" required>
            <el-input v-model="apiForm.poll_url" placeholder="https://.../v1/t2i/result" />
          </el-form-item>
          <el-form-item label="查询方法">
            <el-select v-model="apiForm.poll_method" style="width: 160px">
              <el-option label="POST" value="POST" />
              <el-option label="GET" value="GET" />
            </el-select>
          </el-form-item>
          <el-form-item label="查询请求体">
            <el-input
              v-model="apiForm.poll_template"
              type="textarea"
              :rows="3"
              placeholder='留空默认 {"task_id": "{{task_id}}"}；GET 时作为 query 参数'
            />
          </el-form-item>
          <el-form-item label="轮询间隔 / 超时">
            <el-input-number v-model="apiForm.poll_interval" :min="1" :max="600" />
            <span class="muted" style="margin: 0 8px">秒</span>
            <el-input-number v-model="apiForm.poll_timeout" :min="1" :max="3600" />
            <span class="muted" style="margin-left: 8px">秒后判定超时</span>
          </el-form-item>
          <el-form-item label="状态字段路径">
            <el-input v-model="apiForm.poll_status_path" placeholder="可选，如 data.status" />
          </el-form-item>
          <el-form-item label="成功 / 失败状态值">
            <div style="display: flex; gap: 8px; width: 100%">
              <el-input v-model="apiForm.poll_success_values" placeholder="成功值，逗号分隔，如 success,done" />
              <el-input v-model="apiForm.poll_fail_values" placeholder="失败值，如 failed,error" />
            </div>
            <div class="muted" style="margin-top: 4px; line-height: 1.6">
              不填状态路径时，只要取到图片 URL 即视为完成；填了成功值则需状态匹配。
            </div>
          </el-form-item>
        </template>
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
        <span v-if="pingResult.mock" class="level-badge partial">模拟模式未真实请求</span>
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

// 页面状态：运行设置、接口配置原始列表及其按类型拆分后的两份表格数据
const loading = ref(false)
const savingRuntime = ref(false)
const savingApi = ref(false)
const runtime = reactive({ mock_mode: true, pass_score: 80, danger_min_rate: 100 })
const apiList = ref([])
const apiVisible = ref(false)
const pingVisible = ref(false)
const pingResult = ref({})

// 取图方式的中文名，与后端 result_mode 取值对应
function resultModeLabel(mode) {
  if (mode === 'poll') return '轮询查询'
  if (mode === 'fixed') return '固定图'
  return '响应直取'
}

// 接口配置表单初始值；新增时用它清空，编辑时用它补全后端可能缺失的字段
const emptyApi = () => ({
  id: null,
  kind: 't2i',
  name: '',
  model_name: '',
  api_url: '',
  auth_header: 'Authorization',
  auth_prefix: 'Bearer ',
  api_key: '',
  extra_headers: '',
  request_template: '',
  response_path: '',
  image_mode: 'url',
  result_mode: 'direct',
  gen_id_path: '',
  poll_url: '',
  poll_method: 'POST',
  poll_template: '',
  poll_interval: 2,
  poll_timeout: 60,
  poll_status_path: '',
  poll_success_values: '',
  poll_fail_values: '',
  timeout: 60,
  is_default: false,
  enabled: true,
  remark: ''
})
const apiForm = reactive(emptyApi())

// 按类型拆成两张表：被测文生图（t2i）与打分模型（vlm）
const t2iApis = ref([])
const vlmApis = ref([])

// 统一格式化展示内容：对象直接展开，JSON 字符串尝试美化，非 JSON 原样输出
const pretty = (value) => {
  if (value === null || value === undefined || value === '') return '-'
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  try {
    return JSON.stringify(JSON.parse(value), null, 2)
  } catch {
    return String(value)
  }
}

// 并行加载运行设置与接口列表；两者互不依赖，用 Promise.all 省一次往返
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

// 把原始接口列表按 kind 拆到两张表格里
function syncGroups() {
  t2iApis.value = apiList.value.filter((item) => item.kind === 't2i')
  vlmApis.value = apiList.value.filter((item) => item.kind === 'vlm')
}

// 保存运行设置；成功后派发事件，让 App.vue 侧边栏立即刷新状态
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

// 打开接口弹窗：传 row 为编辑（先铺默认值再覆盖），不传为新增（指定类型）
function openApiDialog(kind, row = null) {
  Object.assign(apiForm, emptyApi(), row ? { ...row } : { kind })
  apiVisible.value = true
}

// 保存接口配置：名称与地址必填；更新时后端按整对象覆盖，所以要去掉 id 字段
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

// 删除接口配置（二次确认）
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

// 连通性测试：后端会返回请求体、原始响应与解析结果，弹窗里逐段展示
async function pingApi(row) {
  pingResult.value = await api.apis.ping(row.id)
  pingVisible.value = true
}

onMounted(async () => {
  await load()
  syncGroups()
})
</script>
