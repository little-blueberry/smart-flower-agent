/**
 * Agent 对话的传输层：负责发请求 + 解析 SSE。
 * 只做"发什么、收什么"，不关心界面状态。
 */

// 后端地址：可通过 .env 里的 VITE_API_BASE 覆盖
const BASE_URL = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000'

// 暂时写死为 1，后续接入 JWT 后换成真实用户
export const USER_ID = 1

/**
 * 调用后端流式对话接口。
 *
 * 后端（sse_starlette）会依次推送 4 种事件：
 *   meta  {session_id, session_uuid, message_id}
 *   token {t}          增量文本
 *   done  {message_id, usage, latency_ms}
 *   error {code, message}
 *
 * 注意：当前后端实现里 done 会发两次，调用方需要自己做幂等处理。
 *
 * @param {{session_id: number|null, text: string|null, image_urls: string[], stream: boolean}} payload
 * @param {{onMeta: Function, onToken: Function, onDone: Function, onError: Function, signal?: AbortSignal}} handlers
 */
export async function streamAgentChat(payload, handlers = {}) {
  const response = await fetch(`${BASE_URL}/api/v1/agent/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      accept: 'text/event-stream',
      'x-user-id': String(USER_ID),
    },
    body: JSON.stringify(payload),
    signal: handlers.signal,
  })

  // 非 2xx：后端返回的是统一 JSON 错误体，先把 message 取出来再抛
  if (!response.ok) {
    let message = `请求失败（${response.status}）`
    try {
      const body = await response.json()
      message = body?.message || message
    } catch {
      // 忽略解析失败，用默认文案
    }
    throw new Error(message)
  }

  // 理论上 SSE 一定会有 body；少数代理会返回空体，这里兜底
  if (!response.body) {
    throw new Error('当前浏览器不支持流式响应')
  }

  await readSSE(response.body, handlers)
}

/**
 * 逐块读取并解析 SSE 报文。
 * SSE 以空行分隔事件块，块内是 `event: xxx` 与 `data: {...}`。
 */
async function readSSE(body, handlers) {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break

    // 统一换行符，兼容 \r\n
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')

    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      const chunk = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      dispatchEvent(chunk, handlers)
      boundary = buffer.indexOf('\n\n')
    }
  }

  // 流结束时可能还剩最后一个没有空行结尾的块
  if (buffer.trim()) dispatchEvent(buffer, handlers)
}

/** 解析单个事件块并派发到对应回调 */
function dispatchEvent(chunk, handlers) {
  let event = 'message'
  const dataLines = []

  for (const line of chunk.split('\n')) {
    // 以冒号开头的是注释行（sse_starlette 的 ping 心跳）
    if (!line || line.startsWith(':')) continue
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
  }

  if (!dataLines.length) return

  const raw = dataLines.join('\n')
  let data = raw
  try {
    data = JSON.parse(raw)
  } catch {
    // 不是 JSON 就按纯文本透传
  }

  const handler = handlers[`on${event.charAt(0).toUpperCase()}${event.slice(1)}`]
  if (typeof handler === 'function') handler(data)
}
