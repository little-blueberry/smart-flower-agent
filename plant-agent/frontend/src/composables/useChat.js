import { reactive, ref } from 'vue'
import { streamAgentChat } from '../api/chat'

const SESSION_KEY = 'plant_agent_session_id'

/** 从本地缓存恢复会话 ID：刷新页面还能接着聊 */
function loadSessionId() {
  const raw = localStorage.getItem(SESSION_KEY)
  return raw ? Number(raw) : null
}

/** 生成前端侧的临时消息 ID（后端 message_id 只用于助手消息） */
function uid() {
  return `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`
}

export function useChat() {
  const messages = ref([])
  const isStreaming = ref(false)
  // null 表示让后端自动建会话，首帧 meta 会回传真实 session_id
  const sessionId = ref(loadSessionId())

  // 保存最后一次提问，失败时用于重试
  const lastPayload = ref(null)
  let controller = null

  /**
   * 发送一条消息：先上屏用户消息，再创建助手气泡并接收流式内容
   */
  async function send({ text, images = [] }) {
    if (isStreaming.value) return
    const content = (text || '').trim()
    if (!content && !images.length) return

    const payload = { text: content || null, images }
    lastPayload.value = payload

    messages.value.push({
      id: uid(),
      role: 'user',
      content,
      images,
      status: 'done',
    })

    await runAssistant(payload)
  }

  /**
   * 真正调用后端并消费 SSE。
   * 助手气泡先以 streaming 状态上屏，token 到达后不断追加内容。
   */
  async function runAssistant({ text, images }) {
    const assistant = reactive({
      id: uid(),
      role: 'assistant',
      content: '',
      images: [],
      status: 'streaming',
      messageId: null,
      usage: null,
      latencyMs: 0,
    })
    messages.value.push(assistant)
    isStreaming.value = true

    // done 事件后端会推两次，用这个标记保证只收尾一次
    let finalized = false
    const finalize = () => {
      if (finalized) return
      finalized = true
      assistant.status = 'done'
      isStreaming.value = false
    }

    controller = new AbortController()

    try {
      await streamAgentChat(
        {
          session_id: sessionId.value,
          text,
          image_urls: images,
          stream: true,
        },
        {
          signal: controller.signal,

          // 首帧：拿到会话 ID 并落本地缓存
          onMeta: (data) => {
            if (data?.session_id) {
              sessionId.value = data.session_id
              localStorage.setItem(SESSION_KEY, String(data.session_id))
            }
            assistant.messageId = data?.message_id ?? null
          },

          // 增量文本：直接拼接到气泡里，形成打字机效果
          onToken: (data) => {
            assistant.content += data?.t ?? ''
          },

          // 结束帧：记录用量与耗时
          onDone: (data) => {
            assistant.messageId = data?.message_id ?? assistant.messageId
            assistant.usage = data?.usage ?? null
            assistant.latencyMs = data?.latency_ms ?? assistant.latencyMs
            finalize()
          },

          // 业务错误帧：后端已经无法改 HTTP 状态码，只能通过 error 事件告知
          onError: (data) => {
            if (finalized) return
            assistant.status = 'error'
            assistant.content = data?.message || '模型服务暂时不可用，请稍后重试'
            finalized = true
            isStreaming.value = false
          },
        },
      )

      // 流正常结束但没收到 done（例如后端提前关闭）：兜底收尾
      if (!finalized) finalize()
    } catch (error) {
      // 用户主动中断不当作错误处理
      if (error?.name === 'AbortError') return
      finalized = true
      assistant.status = 'error'
      assistant.content = error?.message || '网络异常，请确认后端已启动'
      isStreaming.value = false
    } finally {
      controller = null
    }
  }

  /** 重试：删掉失败的助手气泡，用上一次的提问重新请求 */
  function retry(assistantMessage) {
    if (isStreaming.value || !lastPayload.value) return
    const index = messages.value.findIndex((item) => item.id === assistantMessage.id)
    if (index !== -1) messages.value.splice(index, 1)
    runAssistant(lastPayload.value)
  }

  /** 清空当前对话：中断请求并让后端下次新建会话 */
  function reset() {
    if (controller) controller.abort()
    messages.value = []
    sessionId.value = null
    lastPayload.value = null
    isStreaming.value = false
    localStorage.removeItem(SESSION_KEY)
  }

  return { messages, isStreaming, sessionId, send, retry, reset }
}
