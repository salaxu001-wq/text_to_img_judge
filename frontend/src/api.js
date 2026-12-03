import axios from 'axios'
import { ElMessage } from 'element-plus'

const ENGINE = 'assertion-v1'
const CANDIDATES = [
  import.meta.env.VITE_API_BASE,
  'http://127.0.0.1:8000',
  'http://127.0.0.1:8001',
  'http://127.0.0.1:8002',
  'http://127.0.0.1:8003',
  'http://127.0.0.1:8004'
].filter(Boolean)

let baseURL = CANDIDATES[0]

// 探测后端：只有 engine 匹配才采用，避免连到旧内核进程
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

export const ready = (async () => {
  for (const base of CANDIDATES) {
    if (await probe(base)) {
      baseURL = base
      return base
    }
  }
  return baseURL
})()

const http = axios.create({ timeout: 120000 })

http.interceptors.request.use(async (config) => {
  config.baseURL = await ready
  return config
})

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

export const exportUrl = async (taskId) => {
  const base = await ready
  return `${base}/task/${taskId}/export`
}

export const LEVEL_LABELS = {
  pass: '通过',
  partial: '部分通过',
  fail: '不通过'
}

export const LEVEL_MAP = {
  pass: 'pass',
  partial: 'partial',
  fail: 'fail'
}

export const CASE_TYPE_LABELS = {
  normal: '普通',
  boundary: '边界',
  danger: '危险'
}
