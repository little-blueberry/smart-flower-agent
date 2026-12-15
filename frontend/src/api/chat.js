import http from './http'
import { authStore } from '../stores/auth'
import { API_BASE_URL } from '../utils/format'

export function getSessions(params = { page: 1, page_size: 50 }) {
  return http.get('/api/v1/chat/sessions', { params })
}

export function createSession(title = '新对话') {
  return http.post('/api/v1/chat/sessions', { title, session_type: 'chat' })
}

/** 按需只传 title 或 is_pinned，避免覆盖其他字段。 */
export function updateSession(sessionId, payload) {
  return http.patch(`/api/v1/chat/sessions/${sessionId}`, payload)
}

export function deleteSession(sessionId) {
  return http.delete(`/api/v1/chat/sessions/${sessionId}`)
}

export function getHistory(sessionId, params = { limit: 50 }) {
  return http.get(`/api/v1/chat/sessions/${sessionId}/messages`, { params })
}

/**
 * 使用 fetch + ReadableStream 接收 SSE；axios 不适合浏览器里的逐 token 流式读取。
 * 回调只负责通知，消息状态的更新放在 Chat.vue 中。
 */
export async function streamAgentChat(payload, handlers = {}) {
  const headers = {
    'Content-Type': 'application/json',
    accept: 'text/event-stream',
    'x-user-id': '1',
  }
  if (authStore.state.accessToken) {
    headers.Authorization = `Bearer ${authStore.state.accessToken}`
  }

  const response = await fetch(`${API_BASE_URL}/api/v1/agent/chat`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ ...payload, stream: true }),
    signal: handlers.signal,
  })

  if (!response.ok) {
    let message = `请求失败（${response.status}）`
    try {
      message = (await response.json()).message || message
    } catch {
      // 非 JSON 错误响应使用默认提示
    }
    throw new Error(message)
  }
  if (!response.body) throw new Error('当前浏览器不支持流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')

    // 一个 SSE 事件以空行结束；网络分包可能把事件切断，所以必须保留 buffer
    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      dispatchSSE(buffer.slice(0, boundary), handlers)
      buffer = buffer.slice(boundary + 2)
      boundary = buffer.indexOf('\n\n')
    }
  }
  if (buffer.trim()) dispatchSSE(buffer, handlers)
}

// function dispatchSSE(block, handlers) {
//   let event = 'message'
//   const dataLines = []

//   for (const line of block.split('\n')) {
//     if (!line || line.startsWith(':')) continue // 忽略 ping 心跳和空行
//     if (line.startsWith('event:')) event = line.slice(6).trim()
//     if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
//       let text = line.slice(5).trimStart()
//       if (text.startsWith("data='")) {
//         text = text.slice(6)
//       }
//     // 如果结尾有单引号，也一并切掉
//       if (text.endsWith("'")) {
//           text = text.slice(0, -1)
//       }
//       dataLines.push(text)
//   }
//   if (!dataLines.length) return

//   // meta 和 done 不是聊天正文，直接忽略，避免原始对象被渲染到气泡中
//   if (event === 'meta' || event === 'done') return

//   let data
//   try {
//     data = JSON.parse(dataLines.join('\n'))
//   } catch {
//     return // 非 JSON 数据不参与正文渲染
//   }
//   if (event === 'meta') {
//     handlers.onMeta?.(data) 
//     return
//   }
  
//   if (event === 'done') {
//     handlers.onDone?.(data)
//     return
//   }

//   if (event === 'error') {
//     handlers.onError?.(data)
//     return
//   }

//   // 只有 token 事件的字符串 t 字段才能追加到聊天气泡
//   if (event === 'token' && typeof data?.t === 'string') {
//     handlers.onToken?.(data.t)
//   }
// }


// function dispatchSSE(block, handlers) {
//   let event = 'message'
//   const dataLines = []

//   for (const line of block.split('\n')) {
//     if (!line || line.startsWith(':')) continue // 忽略 ping 心跳和空行
    
//     if (line.startsWith('event:')) {
//       event = line.slice(6).trim()
//     }
    
//     if (line.startsWith('data:')) {
//       let text = line.slice(5).trimStart()
//       // 兼容 FastAPI 默认包装的 data='...' 格式
//       if (text.startsWith("data='")) {
//         text = text.slice(6)
//       }
//       if (text.endsWith("'")) {
//         text = text.slice(0, -1)
//       }
//       dataLines.push(text)
//     }
//   }
  
//   if (!dataLines.length) return

//   let data
//   try {
//     // 把多行 data 拼起来解析 JSON
//     data = JSON.parse(dataLines.join('\n'))
//   } catch {
//     return // 非 JSON 数据直接忽略
//   }

//   // 👇 顺序很重要，先处理 meta 和 done，再处理 token
//   if (event === 'meta') {
//     handlers.onMeta?.(data)
//     return
//   }
  
//   if (event === 'done') {
//     handlers.onDone?.(data)
//     return
//   }

//   if (event === 'error') {
//     handlers.onError?.(data)
//     return
//   }

//   // 只有 token 事件的字符串 t 字段才能追加到聊天气泡
//   if (event === 'token' && typeof data?.t === 'string') {
//     handlers.onToken?.(data.t)
//   }
// }

function dispatchSSE(block, handlers) {
  if (!block.trim()) return

  // 1. 暴力截取大括号内的 JSON 字符串
  const jsonStart = block.indexOf('{')
  const jsonEnd = block.lastIndexOf('}')
  
  if (jsonStart === -1 || jsonEnd === -1 || jsonEnd < jsonStart) return
  
  const jsonString = block.slice(jsonStart, jsonEnd + 1)

  // 2. 尝试解析 JSON
  let data
  try {
    data = JSON.parse(jsonString)
  } catch (e) {
    // 如果解析失败（比如被截断了），直接忽略这一块，不报错
    return
  }

  // 3. 根据数据内容判断事件类型（因为文本里写了 event，我们直接看数据特征）
  if (data.session_id && data.message_id) {
    // 这是 meta 首帧
    handlers.onMeta?.(data)
    return
  }

  if (data.latency_ms !== undefined) {
    // 这是 done 结束帧（因为包含耗时字段）
    handlers.onDone?.(data)
    return
  }

  if (data.code && data.message) {
    // 这是 error 错误帧
    handlers.onError?.(data)
    return
  }

  // 4. 如果包含 t 字段，说明是正文 token
  if (typeof data?.t === 'string') {
    handlers.onToken?.(data.t)
    return
  }
}