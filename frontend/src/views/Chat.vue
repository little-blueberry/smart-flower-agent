<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  ArrowUp, Bot, ChevronUp, Home, ImagePlus, Leaf, Loader2,
  MessageSquareText, MoreHorizontal, PanelLeft, Pencil, Pin, PinOff,
  Plus, Sparkles, Square, Trash2, X,
} from 'lucide-vue-next'
import ChatMessage from '../components/ChatMessage.vue'
import {
  createSession, deleteSession, getHistory, getSessions,
  streamAgentChat, updateSession,
} from '../api/chat'
import { uploadImage } from '../api/upload'
import { authStore } from '../stores/auth'
import { formatDate } from '../utils/format'
import { toast } from '../utils/toast'

const ACTIVE_KEY = 'plant_active_session_id'
const route = useRoute()
const sessions = ref([])
const activeSessionId = ref(null)
const currentTitle = ref('新对话')
const messages = ref([])
const input = ref('')
const images = ref([])
const loadingSessions = ref(true)
const loadingHistory = ref(false)
const creatingSession = ref(false)
const isStreaming = ref(false)
const sidebarOpen = ref(false)
const hasMore = ref(false)
const nextBeforeId = ref(null)
const openMenuId = ref(null)
const sessionActionId = ref(null)
const scroller = ref(null)
const textarea = ref(null)
const fileInput = ref(null)
const renameInput = ref(null)
const stickToBottom = ref(true)
const lastPayload = ref(null)
const renaming = ref(false)
const renameDialog = reactive({ show: false, sessionId: null, title: '' })
let controller = null

const isEmpty = computed(() => !messages.value.length && !loadingHistory.value)
const hasPendingUpload = computed(() => images.value.some((item) => item.status !== 'done'))
const canSend = computed(() =>
  !isStreaming.value &&
  !creatingSession.value &&
  !hasPendingUpload.value &&
  Boolean(input.value.trim() || images.value.length),
)
const quickPrompts = ['绿萝叶子发黄怎么办？', '北向阳台适合养什么植物？', '多肉植物多久浇一次水？', '帮我诊断这盆植物的问题']

function localId() {
  return `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`
}

function mapHistoryMessage(item) {
  return {
    id: item.id,
    role: item.role,
    content: item.content || '',
    images: item.image_urls || [],
    references: item.references || [],
    followup: item.followup || null,
    status: 'done',
  }
}

/** 拉取会话列表；后台刷新时不展示整栏 loading，避免打断阅读。 */
async function loadSessions(selectFirst = true, showLoading = true) {
  if (showLoading) loadingSessions.value = true
  try {
    const data = await getSessions()
    sessions.value = data.items || []
    if (!selectFirst || activeSessionId.value) return

    const cachedId = Number(localStorage.getItem(ACTIVE_KEY))
    const target = sessions.value.find((item) => item.id === cachedId) || sessions.value[0]
    if (target) await selectSession(target)
  } catch {
    // 拦截器已提示错误；后台刷新失败时保留当前列表，不覆盖页面状态
  } finally {
    if (showLoading) loadingSessions.value = false
  }
}

async function selectSession(session) {
  if (isStreaming.value) stopStreaming()
  openMenuId.value = null
  activeSessionId.value = session.id
  currentTitle.value = session.title || '未命名对话'
  localStorage.setItem(ACTIVE_KEY, String(session.id))
  sidebarOpen.value = false
  await loadHistory(session.id)
}

async function loadHistory(sessionId, beforeId = null) {
  loadingHistory.value = true
  try {
    const data = await getHistory(sessionId, { before_id: beforeId || undefined, limit: 50 })
    const items = (data.items || []).map(mapHistoryMessage)
    messages.value = beforeId ? [...items, ...messages.value] : items
    hasMore.value = data.has_more
    nextBeforeId.value = data.next_before_id
    currentTitle.value = data.session.title || currentTitle.value
    if (!beforeId) scrollToBottom(true)
  } catch {
    if (!beforeId) messages.value = []
  } finally {
    loadingHistory.value = false
  }
}

/** 新建会话：先调用后端落库，再刷新侧栏并自动选中。 */
async function newChat() {
  if (creatingSession.value) return
  stopStreaming()
  creatingSession.value = true
  try {
    const created = await createSession('新对话')
    await loadSessions(false, false)
    const session = sessions.value.find((item) => item.id === created.id) || created
    messages.value = []
    images.value = []
    input.value = ''
    hasMore.value = false
    lastPayload.value = null
    await selectSession(session)
    nextTick(() => textarea.value?.focus())
  } catch {
    // 创建失败时保留当前会话和输入内容
  } finally {
    creatingSession.value = false
  }
}

/** 直接发送时也可能还没有会话，此时先创建，失败则不发送、不清空输入。 */
async function ensureSession(text) {
  if (activeSessionId.value) return activeSessionId.value

  creatingSession.value = true
  try {
    const title = text?.trim() ? text.trim().slice(0, 20) : '图片咨询'
    const created = await createSession(title)
    activeSessionId.value = created.id
    currentTitle.value = created.title || title
    localStorage.setItem(ACTIVE_KEY, String(created.id))
    await loadSessions(false, false)
    return created.id
  } catch {
    return null
  } finally {
    creatingSession.value = false
  }
}

async function sendMessage(payload) {
  if (isStreaming.value || creatingSession.value) return

  const text = (payload?.text ?? input.value).trim()
  const sourceImages = payload?.images ?? images.value
  const imageList = sourceImages
    .map((item) => (typeof item === 'string' ? item : item.url))
    .filter(Boolean)

  // 空消息和未上传完成的图片都不发请求
  if (hasPendingUpload.value) {
    toast.info('图片正在上传，请稍候')
    return
  }
  if (!text && !imageList.length) {
    toast.info('请输入问题或上传植物图片')
    return
  }

  const sessionId = await ensureSession(text)
  if (!sessionId) return

  lastPayload.value = { sessionId, text: text || null, images: imageList }
  messages.value.push({ id: localId(), role: 'user', content: text, images: imageList, status: 'done' })
  input.value = ''
  images.value = []
  stickToBottom.value = true
  nextTick(autoGrow)
  await runAssistant(lastPayload.value)
}

async function runAssistant(payload) {
  const assistant = reactive({
    id: localId(), role: 'assistant', content: '', images: [],
    status: 'streaming', usage: null, latencyMs: 0, messageId: null,
  })
  messages.value.push(assistant)
  isStreaming.value = true
  controller = new AbortController()
  let finalized = false

  const finalize = () => {
    if (finalized) return
    finalized = true
    assistant.status = 'done'
    isStreaming.value = false
  }

  try {
    await streamAgentChat(
      // sessionId 在发送前确定，避免流式期间切换会话造成串话
      { session_id: payload.sessionId, text: payload.text, image_urls: payload.images },
      {
        signal: controller.signal,
        onMeta: (data) => { assistant.messageId = data?.message_id ?? null },
        onToken: (text) => { assistant.content += text , console.log("前端收到字了：", text)},
        onDone: (data) => {
          assistant.messageId = data?.message_id ?? assistant.messageId
          assistant.usage = data?.usage || assistant.usage
          assistant.latencyMs = data?.latency_ms || assistant.latencyMs
          finalize() // 后端可能重复发送 done，只收尾一次
        },
        onError: (data) => {
          if (finalized) return
          assistant.status = 'error'
          assistant.content = data?.message || '模型服务暂时不可用，请稍后重试'
          finalized = true
          isStreaming.value = false
        },
      },
    )
    if (!finalized) finalize()
  } catch (error) {
    if (error.name === 'AbortError') return
    finalized = true
    assistant.status = 'error'
    assistant.content = error.message || '网络异常，请确认后端服务已启动'
  } finally {
    isStreaming.value = false
    controller = null
    if (assistant.status === 'streaming') assistant.status = 'done'

    // 对话结束后刷新侧栏，让标题、预览、消息数和最后时间保持最新
    if (activeSessionId.value) {
      getSessions().then((data) => {
        sessions.value = data.items || []
        const active = sessions.value.find((item) => item.id === activeSessionId.value)
        if (active?.title) currentTitle.value = active.title
      }).catch(() => {})
    }
  }
}

function retry(message) {
  if (!lastPayload.value || isStreaming.value || creatingSession.value) return
  const index = messages.value.findIndex((item) => item.id === message.id)
  if (index !== -1) messages.value.splice(index, 1)
  runAssistant(lastPayload.value)
}

function stopStreaming() {
  controller?.abort()
  controller = null
  isStreaming.value = false
}

// ==================== 会话重命名 / 置顶 / 删除 ====================

function toggleMenu(sessionId) {
  openMenuId.value = openMenuId.value === sessionId ? null : sessionId
}

function openRename(session) {
  openMenuId.value = null
  renameDialog.sessionId = session.id
  renameDialog.title = session.title || ''
  renameDialog.show = true
  nextTick(() => {
    renameInput.value?.focus()
    renameInput.value?.select()
  })
}

async function submitRename() {
  const title = renameDialog.title.trim()
  if (!title) {
    toast.info('会话标题不能为空')
    return
  }
  const session = sessions.value.find((item) => item.id === renameDialog.sessionId)
  if (!session) return
  if (title === session.title) {
    renameDialog.show = false
    return
  }

  renaming.value = true
  try {
    const updated = await updateSession(session.id, { title })
    session.title = updated.title
    if (activeSessionId.value === session.id) currentTitle.value = updated.title
    renameDialog.show = false
    toast.success('会话已重命名')
  } catch {
    // 请求失败时保留弹窗，便于用户修正后重试
  } finally {
    renaming.value = false
  }
}

async function togglePin(session) {
  if (sessionActionId.value) return
  openMenuId.value = null
  sessionActionId.value = session.id
  try {
    const updated = await updateSession(session.id, { is_pinned: !session.is_pinned })
    session.is_pinned = updated.is_pinned
    await loadSessions(false, false) // 重新按后端排序，置顶项移到前面
    toast.success(updated.is_pinned ? '会话已置顶' : '已取消置顶')
  } catch {
    // 更新失败时保持原列表，错误由拦截器提示
  } finally {
    sessionActionId.value = null
  }
}

async function removeSession(session) {
  openMenuId.value = null
  // 用户点“取消”时直接返回，不调用删除接口
  if (!window.confirm(`确定删除会话“${session.title || '未命名对话'}”吗？此操作无法恢复。`)) return
  if (sessionActionId.value) return

  sessionActionId.value = session.id
  try {
    await deleteSession(session.id)
    sessions.value = sessions.value.filter((item) => item.id !== session.id)

    if (activeSessionId.value === session.id) {
      stopStreaming()
      activeSessionId.value = null
      messages.value = []
      hasMore.value = false
      lastPayload.value = null
      localStorage.removeItem(ACTIVE_KEY)
      const next = sessions.value[0]
      if (next) await selectSession(next)
      else currentTitle.value = '新对话'
    }
    toast.success('会话已删除')
  } catch {
    // 删除失败不移除列表项
  } finally {
    sessionActionId.value = null
  }
}

// ==================== 输入与图片上传 ====================

function askQuickQuestion(text) {
  sendMessage({ text, images: [] })
}

function onScroll() {
  const el = scroller.value
  if (el) stickToBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 100
}

async function scrollToBottom(force = false) {
  if (!force && !stickToBottom.value) return
  await nextTick()
  if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
}

watch(() => [messages.value.length, messages.value[messages.value.length - 1]?.content], () => scrollToBottom())

function autoGrow() {
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 140)}px`
}

function onKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    sendMessage()
  }
}

async function onFilesChange(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!files.length) return

  // 上传接口使用 get_current_user 鉴权，必须登录，不能只带 x-user-id
  if (!authStore.state.accessToken) {
    toast.info('请先登录后上传图片')
    return
  }

  for (const file of files) {
    if (images.value.length >= 2) {
      toast.info('一次最多上传 2 张图片')
      break
    }
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      toast.error('只支持 JPG / PNG / WebP 图片')
      continue
    }
    if (file.size > 5 * 1024 * 1024) {
      toast.error('单张图片不能超过 5MB')
      continue
    }

    // 先用本地 Base64 做预览，但发送给 Agent 的是上传接口返回的 URL
    const image = reactive({ name: file.name, dataUrl: await readFile(file), url: '', status: 'uploading' })
    images.value.push(image)
    try {
      image.url = await uploadImage(file)
      image.status = 'done'
    } catch {
      const index = images.value.findIndex((item) => item === image)
      if (index !== -1) images.value.splice(index, 1)
    }
  }
}

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

function closeMenus() {
  openMenuId.value = null
}

onMounted(async () => {
  window.addEventListener('click', closeMenus)
  if (route.query.plant) input.value = `我想了解${route.query.plant}的家养方法和注意事项。`
  await loadSessions()
})
onUnmounted(() => {
  stopStreaming()
  window.removeEventListener('click', closeMenus)
})
</script>

<template>
  <div class="flex h-screen overflow-hidden bg-brand-50/50">
    <button v-if="sidebarOpen" class="fixed inset-0 z-40 bg-slate-900/20 backdrop-blur-sm lg:hidden" aria-label="关闭会话列表" @click="sidebarOpen = false"></button>

    <!-- 左侧会话历史 -->
    <aside class="fixed inset-y-0 left-0 z-50 flex w-72 -translate-x-full flex-col border-r border-brand-100/70 bg-white/95 shadow-soft backdrop-blur-xl transition-transform duration-300 lg:static lg:translate-x-0 lg:bg-white/75 lg:shadow-none" :class="{ 'translate-x-0': sidebarOpen }">
      <div class="flex h-16 items-center justify-between border-b border-brand-100/70 px-5">
        <RouterLink to="/" class="flex items-center gap-2 font-semibold text-slate-800"><span class="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-leaf-500 text-white"><Leaf class="h-5 w-5" /></span>智能花卉</RouterLink>
        <button class="p-2 text-slate-400 lg:hidden" aria-label="关闭侧栏" @click="sidebarOpen = false"><X class="h-5 w-5" /></button>
      </div>

      <div class="flex items-center justify-between px-5 pb-3 pt-5"><span class="text-xs font-semibold tracking-wider text-slate-400">对话记录</span><span class="text-[11px] text-slate-400">{{ sessions.length }} 个会话</span></div>
      <div class="scrollbar-thin flex-1 space-y-1 overflow-y-auto px-3 pb-4">
        <div v-if="loadingSessions" class="flex justify-center py-8"><Loader2 class="h-5 w-5 animate-spin text-brand-400" /></div>

        <div v-for="session in sessions" v-else :key="session.id" role="button" tabindex="0" class="group relative rounded-2xl px-3.5 py-3 text-left transition" :class="activeSessionId === session.id ? 'bg-brand-100/80 text-brand-700' : 'text-slate-600 hover:bg-brand-50'" @click="selectSession(session)" @keyup.enter="selectSession(session)">
          <div class="flex items-center gap-2">
            <MessageSquareText class="h-4 w-4 shrink-0" :class="activeSessionId === session.id ? 'text-brand-500' : 'text-slate-300'" />
            <span class="min-w-0 flex-1 truncate text-sm font-medium">{{ session.title || '未命名对话' }}</span>
            <Pin v-if="session.is_pinned" class="h-3.5 w-3.5 shrink-0 fill-brand-100 text-brand-500" />
            <button class="rounded-lg p-1 text-slate-400 transition hover:bg-white hover:text-brand-600" :class="openMenuId === session.id ? 'bg-white text-brand-600 opacity-100' : 'opacity-60 group-hover:opacity-100'" :aria-label="`管理会话 ${session.title}`" @click.stop="toggleMenu(session.id)">
              <Loader2 v-if="sessionActionId === session.id" class="h-4 w-4 animate-spin" /><MoreHorizontal v-else class="h-4 w-4" />
            </button>
          </div>
          <p class="mt-1 truncate pl-6 pr-4 text-[11px] text-slate-400">{{ session.last_message_preview || '暂无消息' }}</p>
          <p class="mt-1 pl-6 text-[10px] text-slate-300">{{ formatDate(session.last_message_at || session.created_at, true) }}</p>

          <!-- 会话操作菜单 -->
          <div v-if="openMenuId === session.id" class="absolute right-2 top-11 z-30 w-36 overflow-hidden rounded-xl border border-brand-100 bg-white p-1.5 text-xs shadow-soft" @click.stop>
            <button class="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-slate-600 hover:bg-brand-50 hover:text-brand-600" @click="openRename(session)"><Pencil class="h-3.5 w-3.5" />重命名</button>
            <button class="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-slate-600 hover:bg-brand-50 hover:text-brand-600" @click="togglePin(session)">
              <PinOff v-if="session.is_pinned" class="h-3.5 w-3.5" /><Pin v-else class="h-3.5 w-3.5" />{{ session.is_pinned ? '取消置顶' : '置顶会话' }}
            </button>
            <div class="mx-2 my-1 border-t border-slate-100"></div>
            <button class="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-rose-500 hover:bg-rose-50" @click="removeSession(session)"><Trash2 class="h-3.5 w-3.5" />删除会话</button>
          </div>
        </div>
        <div v-if="!loadingSessions && !sessions.length" class="px-4 py-10 text-center text-xs leading-6 text-slate-400">还没有历史对话<br />点击下方按钮开始吧</div>
      </div>

      <div class="border-t border-brand-100/70 p-4">
        <button :disabled="creatingSession" class="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-3 text-sm font-medium text-white shadow-soft transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60" @click="newChat"><Loader2 v-if="creatingSession" class="h-4 w-4 animate-spin" /><Plus v-else class="h-4 w-4" />{{ creatingSession ? '正在创建…' : '新建对话' }}</button>
        <RouterLink to="/" class="mt-2 flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-xs text-slate-400 hover:bg-brand-50 hover:text-brand-600"><Home class="h-3.5 w-3.5" />返回植物百科</RouterLink>
      </div>
    </aside>

    <!-- 右侧聊天主区域 -->
    <section class="relative flex min-w-0 flex-1 flex-col">
      <div class="pointer-events-none absolute right-0 top-20 h-64 w-64 rounded-full bg-brand-100/50 blur-3xl"></div>
      <header class="relative z-10 flex h-16 items-center gap-3 border-b border-brand-100/60 bg-white/70 px-4 backdrop-blur-xl sm:px-6">
        <button class="rounded-xl p-2 text-slate-500 hover:bg-brand-50 lg:hidden" aria-label="打开会话列表" @click="sidebarOpen = true"><PanelLeft class="h-5 w-5" /></button>
        <span class="hidden h-9 w-9 items-center justify-center rounded-xl bg-brand-100 text-brand-600 sm:flex"><Bot class="h-5 w-5" /></span>
        <div class="min-w-0 flex-1"><h1 class="truncate text-sm font-semibold text-slate-800">{{ currentTitle }}</h1><p class="mt-0.5 flex items-center gap-1.5 text-[11px] text-slate-400"><span class="h-1.5 w-1.5 rounded-full bg-leaf-500"></span>{{ isStreaming ? 'AI 正在回答…' : '智能花卉 Agent 在线' }}</p></div>
        <span v-if="activeSessionId" class="hidden rounded-full bg-brand-50 px-2.5 py-1 text-[10px] text-brand-500 sm:inline">会话 #{{ activeSessionId }}</span>
      </header>

      <main ref="scroller" class="scrollbar-thin relative z-10 flex-1 overflow-y-auto" @scroll="onScroll">
        <div class="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6">
          <button v-if="hasMore" :disabled="loadingHistory" class="mx-auto mb-6 flex items-center gap-1 rounded-full border border-brand-100 bg-white px-4 py-1.5 text-xs text-brand-600 shadow-sm" @click="loadHistory(activeSessionId, nextBeforeId)"><ChevronUp class="h-3.5 w-3.5" />加载更早消息</button>
          <div v-if="loadingHistory && !messages.length" class="flex justify-center py-20"><Loader2 class="h-6 w-6 animate-spin text-brand-400" /></div>
          <div v-else-if="isEmpty" class="flex flex-col items-center pb-6 pt-10 text-center sm:pt-16">
            <span class="flex h-16 w-16 items-center justify-center rounded-3xl bg-white text-brand-500 shadow-soft"><Sparkles class="h-7 w-7" /></span>
            <h2 class="mt-5 text-xl font-semibold text-slate-800">今天想了解哪株植物？</h2>
            <p class="mt-2 max-w-md text-sm leading-6 text-slate-400">告诉我植物名称、养护环境，或上传叶片照片，我会为你提供针对性建议。</p>
            <div class="mt-7 grid w-full max-w-xl gap-2.5 sm:grid-cols-2"><button v-for="prompt in quickPrompts" :key="prompt" class="rounded-2xl border border-brand-100/70 bg-white/80 px-4 py-3 text-left text-xs leading-5 text-slate-500 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-200 hover:text-brand-700" @click="askQuickQuestion(prompt)">{{ prompt }}</button></div>
          </div>
          <div v-else class="space-y-6"><ChatMessage v-for="message in messages" :key="message.id" :message="message" @retry="retry" @followup="askQuickQuestion" /></div>
        </div>
      </main>

      <!-- 底部输入区 -->
      <footer class="relative z-10 border-t border-brand-100/60 bg-white/80 px-4 py-3 shadow-[0_-8px_30px_-22px_rgba(30,64,175,0.4)] backdrop-blur-xl sm:px-6">
        <div class="mx-auto max-w-3xl">
          <div v-if="images.length" class="mb-2 flex gap-2">
            <div v-for="(image, index) in images" :key="`${image.name}-${index}`" class="group relative">
              <img :src="image.dataUrl" class="h-16 w-16 rounded-xl border border-brand-100 object-cover" :class="{ 'opacity-50': image.status === 'uploading' }" alt="待上传植物图片" />
              <Loader2 v-if="image.status === 'uploading'" class="absolute left-1/2 top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 animate-spin text-brand-600" />
              <button class="absolute -right-1.5 -top-1.5 rounded-full bg-slate-700/80 p-1 text-white opacity-0 transition group-hover:opacity-100" aria-label="移除图片" @click="images.splice(index, 1)"><X class="h-3 w-3" /></button>
            </div>
          </div>
          <div class="flex items-end gap-2 rounded-3xl border border-brand-100 bg-white p-2 shadow-soft transition focus-within:border-brand-300 focus-within:ring-4 focus-within:ring-brand-100/60">
            <button :disabled="isStreaming || creatingSession || images.length >= 2" class="mb-0.5 rounded-xl p-2.5 text-slate-400 transition hover:bg-brand-50 hover:text-brand-600 disabled:cursor-not-allowed disabled:opacity-40" title="上传植物图片" @click="fileInput.click()"><ImagePlus class="h-5 w-5" /></button>
            <textarea ref="textarea" v-model="input" rows="1" :disabled="isStreaming || creatingSession" class="max-h-36 flex-1 resize-none bg-transparent px-1 py-2.5 text-sm leading-6 outline-none placeholder:text-slate-400 disabled:opacity-50" placeholder="输入你的问题，或上传植物照片…" @input="autoGrow" @keydown="onKeydown"></textarea>
            <button v-if="isStreaming" class="mb-0.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-slate-700 text-white" title="停止生成" @click="stopStreaming"><Square class="h-4 w-4 fill-current" /></button>
            <button v-else :disabled="!canSend" class="mb-0.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-600 text-white shadow-sm transition hover:brightness-105 disabled:cursor-not-allowed disabled:from-slate-200 disabled:to-slate-300 disabled:text-slate-400" title="发送" @click="sendMessage()"><Loader2 v-if="creatingSession" class="h-5 w-5 animate-spin" /><ArrowUp v-else class="h-5 w-5" /></button>
          </div>
          <div class="mt-1.5 flex justify-between px-2 text-[10px] text-slate-400"><span>{{ hasPendingUpload ? '图片上传中，完成后即可发送' : 'AI 建议仅供参考，请结合实际环境判断' }}</span><span class="hidden sm:inline">Enter 发送 · Shift + Enter 换行</span></div>
          <input ref="fileInput" type="file" accept="image/png,image/jpeg,image/webp" multiple class="hidden" @change="onFilesChange" />
        </div>
      </footer>
    </section>

    <!-- 重命名弹窗 -->
    <Teleport to="body">
      <div v-if="renameDialog.show" class="fixed inset-0 z-[80] flex items-center justify-center bg-slate-900/25 px-4 backdrop-blur-sm" @click.self="renameDialog.show = false">
        <form class="w-full max-w-sm rounded-3xl border border-white bg-white p-6 shadow-soft" @submit.prevent="submitRename">
          <div class="flex items-center justify-between"><h2 class="text-base font-semibold text-slate-800">重命名会话</h2><button type="button" class="rounded-lg p-1 text-slate-400 hover:bg-slate-50" aria-label="关闭" @click="renameDialog.show = false"><X class="h-4 w-4" /></button></div>
          <input ref="renameInput" v-model="renameDialog.title" maxlength="100" class="mt-5 h-11 w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 text-sm outline-none focus:border-brand-400 focus:bg-white focus:ring-4 focus:ring-brand-100" placeholder="请输入会话标题" @keyup.esc="renameDialog.show = false" />
          <div class="mt-5 flex justify-end gap-2"><button type="button" class="rounded-xl px-4 py-2 text-sm text-slate-500 hover:bg-slate-50" @click="renameDialog.show = false">取消</button><button type="submit" :disabled="renaming" class="flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60"><Loader2 v-if="renaming" class="h-4 w-4 animate-spin" />保存</button></div>
        </form>
      </div>
    </Teleport>
  </div>
</template>
