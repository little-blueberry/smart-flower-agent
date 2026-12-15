export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

/** 数据库中的 /static 相对地址补全为可访问地址；Base64 图片不做处理。 */
export function assetUrl(value) {
  if (!value) return ''
  if (/^(https?:|data:|blob:)/.test(value)) return value
  return `${API_BASE_URL}${value.startsWith('/') ? value : `/${value}`}`
}

export function formatDate(value, withTime = false) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  }).format(date)
}

export const difficultyText = { 1: '新手友好', 2: '养护一般', 3: '进阶挑战' }
