<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { Leaf, RotateCcw, Sparkles } from 'lucide-vue-next'
import MessageBubble from './components/MessageBubble.vue'
import ChatComposer from './components/ChatComposer.vue'
import { useChat } from './composables/useChat'
import { USER_ID } from './api/chat'

const { messages, isStreaming, sessionId, send, retry, reset } = useChat()

const scroller = ref(null)
// 用户往上翻历史时不要强行拉回底部
const stickToBottom = ref(true)

const isEmpty = computed(() => messages.value.length === 0)

const quickPrompts = [
  { emoji: '🌿', label: '养护问答', text: '绿萝叶子发黄、边缘干枯，是什么原因？' },
  { emoji: '☀️', label: '环境匹配', text: '我家北向阳台、冬天有地暖，适合养什么植物？' },
  { emoji: '🔍', label: '品种识别', text: '帮我看看这盆植物是什么品种，适合家养吗？' },
  { emoji: '💧', label: '问题诊断', text: '龟背竹新叶不开裂，是不是缺水或缺光？' },
]

function onScroll() {
  const el = scroller.value
  if (!el) return
  stickToBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 80
}

async function scrollToBottom(force = false) {
  if (!force && !stickToBottom.value) return
  await nextTick()
  const el = scroller.value
  if (el) el.scrollTop = el.scrollHeight
}

// 消息条数或最后一条内容变化（含流式 token）时跟随滚动
watch(
  () => [messages.value.length, messages.value[messages.value.length - 1]?.content],
  () => scrollToBottom(),
)

function handleSend(payload) {
  stickToBottom.value = true
  send(payload)
}

onMounted(() => scrollToBottom(true))
</script>

<template>
  <div
    class="relative flex h-full flex-col overflow-hidden bg-gradient-to-b from-sky-50 via-blue-50 to-white"
  >
    <!-- 背景装饰光斑：浅蓝科技感，不影响交互 -->
    <div
      class="pointer-events-none absolute -left-24 top-8 h-72 w-72 rounded-full bg-brand-200/40 blur-3xl"
    ></div>
    <div
      class="pointer-events-none absolute -right-20 top-1/3 h-64 w-64 animate-float rounded-full bg-sky-200/40 blur-3xl"
    ></div>

    <!-- 顶部 Header -->
    <header class="relative z-10 border-b border-white/60 bg-white/60 backdrop-blur-md">
      <div class="mx-auto flex h-16 w-full max-w-3xl items-center justify-between px-4">
        <!-- 左侧：标题 -->
        <div class="flex items-center gap-2.5">
          <div
            class="flex h-9 w-9 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-400 to-brand-600 text-white shadow-soft"
          >
            <Leaf class="h-5 w-5" />
          </div>
          <div class="leading-tight">
            <h1 class="text-[15px] font-semibold text-slate-800">智能花卉 Agent</h1>
            <p class="text-[11px] text-slate-400">家养绿植 · 识别 / 养护 / 诊断</p>
          </div>
        </div>

        <!-- 右侧：会话信息 + 用户 -->
        <div class="flex items-center gap-2">
          <span
            class="hidden rounded-full bg-brand-50 px-2.5 py-1 text-[11px] text-brand-600 sm:inline"
          >
            {{ sessionId ? `会话 #${sessionId}` : '新会话' }}
          </span>
          <button
            class="rounded-full p-2 text-slate-400 transition hover:bg-white hover:text-brand-600"
            title="清空对话"
            @click="reset"
          >
            <RotateCcw class="h-4 w-4" />
          </button>
          <div
            class="flex h-9 items-center gap-2 rounded-full border border-white bg-white/80 pl-1 pr-3 shadow-sm"
          >
            <div
              class="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-brand-400 to-brand-600 text-[11px] font-semibold text-white"
            >
              {{ USER_ID }}
            </div>
            <span class="text-xs text-slate-500">用户 {{ USER_ID }}</span>
          </div>
        </div>
      </div>
    </header>

    <!-- 聊天主区域 -->
    <main
      ref="scroller"
      class="scrollbar-soft relative z-10 flex-1 overflow-y-auto"
      @scroll="onScroll"
    >
      <div class="mx-auto w-full max-w-3xl px-4 py-6">
        <!-- 空状态：引导 + 快捷提问 -->
        <div v-if="isEmpty" class="flex flex-col items-center pt-8 text-center">
          <div
            class="flex h-16 w-16 items-center justify-center rounded-3xl bg-white shadow-soft"
          >
            <Sparkles class="h-7 w-7 text-brand-500" />
          </div>
          <h2 class="mt-5 text-xl font-semibold text-slate-800">
            你好，我是你的智能花卉助手
          </h2>
          <p class="mt-2 max-w-md text-sm leading-6 text-slate-500">
            可以问我植物识别、养护方法、环境适配或叶片诊断，也可以直接上传照片让我看看。
          </p>

          <div class="mt-8 grid w-full max-w-xl grid-cols-1 gap-3 sm:grid-cols-2">
            <button
              v-for="prompt in quickPrompts"
              :key="prompt.label"
              class="group flex items-start gap-3 rounded-2xl border border-sky-100 bg-white/80 p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-soft"
              @click="handleSend({ text: prompt.text, images: [] })"
            >
              <span class="text-xl leading-6">{{ prompt.emoji }}</span>
              <span class="flex-1">
                <span
                  class="block text-[13px] font-medium text-slate-700 group-hover:text-brand-700"
                >
                  {{ prompt.label }}
                </span>
                <span class="mt-0.5 block text-xs leading-5 text-slate-400">
                  {{ prompt.text }}
                </span>
              </span>
            </button>
          </div>
        </div>

        <!-- 消息列表 -->
        <div v-else class="space-y-6">
          <MessageBubble
            v-for="message in messages"
            :key="message.id"
            :message="message"
            @retry="retry"
          />
        </div>
      </div>
    </main>

    <!-- 底部输入区 -->
    <ChatComposer :disabled="isStreaming" @send="handleSend" />
  </div>
</template>
