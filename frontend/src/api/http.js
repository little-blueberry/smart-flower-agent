import axios from 'axios'
import { authStore } from '../stores/auth'
import { API_BASE_URL } from '../utils/format'
import { toast } from '../utils/toast'

const http = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
})

// 请求拦截：登录后自动携带 Bearer Token
http.interceptors.request.use((config) => {
  // 会话接口当前使用 x-user-id 鉴权，先固定为 1；登录令牌同时保留给 /auth/me 等接口
  config.headers['x-user-id'] = '1'
  if (authStore.state.accessToken) {
    config.headers.Authorization = `Bearer ${authStore.state.accessToken}`
  }
  return config
})

// 响应拦截：拆开统一 ResponseModel，并集中处理业务错误和网络错误
http.interceptors.response.use(
  (response) => {
    const body = response.data
    if (body && typeof body.code !== 'undefined' && body.code !== 0) {
      const error = new Error(body.message || '请求失败')
      error.code = body.code
      toast.error(error.message)
      return Promise.reject(error)
    }
    return body?.data
  },
  (error) => {
    const status = error.response?.status
    const message =
      error.response?.data?.message ||
      (error.code === 'ECONNABORTED' ? '请求超时，请稍后重试' : '网络异常，请确认后端服务已启动')

    if (status === 401) {
      authStore.clear()
      if (!window.location.pathname.startsWith('/login')) {
        window.location.assign('/login')
      }
    }
    toast.error(message)
    return Promise.reject(new Error(message))
  },
)

export default http
