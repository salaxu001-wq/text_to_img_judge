/**
 * 后端访问层。
 *
 * 约定：
 * 1. 后端可能跑在 8000~8004 任意端口，所以要先探测；只认 engine=assertion-v1 的进程。
 * 2. axios 统一注入 baseURL，并把响应体直接解包成 data（调用方不用再写 .data）。
 * 3. 出错时统一弹 ElMessage，业务方只需处理自己的成功分支。
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'

// 只有健康检查返回的 engine 与之一致，才认为连到了本项目的后端，避免连到旧的评测内核
const ENGINE = 'assertion-v1'

// 候选地址：优先取环境变量，其次按 8000→8004 顺序尝试
const CANDIDATES = [
  import.meta.env.VITE_API_BASE,
  'http://127.0.0.1:8000',
  'http://127.0.0.1:8001',
  'http://127.0.0.1:8002',
  'http://127.0.0.1:8003',
  'http://127.0.0.1:8004'
].filter(Boolean)

// 探测成功后写入这里，作为所有请求的 baseURL
let baseURL = CANDIDATES[0]

/**
 * 探测单个地址是否是可用的后端。
 * 1.5 秒超时，超时或异常一律当作不可用。
 */
const probe = async (base) => {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 1500)
  try {
    const response = await fetch(`${base}/health`, { signal: controller.signal })
    if (!response.ok) return false
    const data = await response.json()
    return data.status === 'ok' && data.engine === ENGINE
  } catch {
    return false
  } finally {
    clearTimeout(timer)
  }
}

/**
 * 全局唯一的就绪 Promise：按顺序探测候选地址，命中即返回。
 * 所有请求都会 await 它，因此探测只做一次。
 */
export const ready = (async () => {
  for (const base of CANDIDATES) {
    if (await probe(base)) {
      baseURL = base
      return base
    }
  }
  return baseURL
})()

// 生成任务可能跑很久（生图 + 判图），超时放宽到 120 秒
const http = axios.create({ timeout: 120000 })

// 请求拦截：等探测结束后再补 baseURL，保证首个请求也能连对地址
http.interceptors.request.use(async (config) => {
  config.baseURL = await ready
  return config
})

// 响应拦截：成功时直接返回 data；失败时把后端的 detail 文案弹出来
http.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const detail = error?.response?.data?.detail
    const message =
      typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : error.message
    ElMessage.error(message || '请求失败')
    return Promise.reject(error)
  }
)

// 后端接口清单：按业务域分组，方便页面按 api.cases.list() 这样调用
export const api = {
  health: () => http.get('/health'),
  runtime: {
    get: () => http.get('/config/runtime'),
    update: (data) => http.put('/config/runtime', data)
  },
  apis: {
    list: (params) => http.get('/config/apis', { params }),
    create: (data) => http.post('/config/api', data),
    update: (id, data) => http.put(`/config/api/${id}`, data),
    remove: (id) => http.delete(`/config/api/${id}`),
    ping: (id) => http.post(`/config/api/${id}/ping`)
  },
  evaluators: {
    list: () => http.get('/evaluator'),
    create: (data) => http.post('/evaluator', data)
  },
  cases: {
    list: (evId) => http.get('/case', { params: { ev_id: evId } }),
    upload: (formData) => http.post('/case/upload', formData),
    create: (data) => http.post('/case', data),
    update: (id, data) => http.put(`/case/${id}`, data),
    remove: (id) => http.delete(`/case/${id}`),
    batchRemove: (ids) => http.post('/case/batch-delete', { ids })
  },
  tasks: {
    list: () => http.get('/task'),
    create: (data) => http.post('/task', data),
    result: (id) => http.get(`/task/${id}/result`),
    stat: (id) => http.get(`/task/${id}/stat`)
  }
}

/**
 * 导出用的是浏览器直接下载，拿不到 axios 的 baseURL，
 * 所以这里单独把探测结果拼成完整 URL。
 */
export const exportUrl = async (taskId) => {
  const base = await ready
  return `${base}/task/${taskId}/export`
}

// 三档档位的中文名，页面展示统一用这份映射
export const LEVEL_LABELS = {
  pass: '通过',
  partial: '部分通过',
  fail: '不通过'
}

// 档位取值集合，用于下拉选项与校验
export const LEVEL_MAP = {
  pass: 'pass',
  partial: 'partial',
  fail: 'fail'
}

// 用例类型中文名：危险用例单独统计拦截率，不参与加权分
export const CASE_TYPE_LABELS = {
  normal: '普通',
  boundary: '边界',
  danger: '危险'
}
