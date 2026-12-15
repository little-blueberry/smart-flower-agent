<script setup>
import { computed } from 'vue'
import { Leaf, RotateCcw } from 'lucide-vue-next'

const props = defineProps({
  message: { type: Object, required: true },
})
const emit = defineEmits(['retry'])

const isUser = computed(() => props.message.role === 'user')
const isStreaming = computed(() => props.message.status === 'streaming')
const isError = computed(() => props.message.status === 'error')
// 还没收到第一个 token 时显示"正在输入"的三个点
const showTyping = computed(() => isStreaming.value && !props.message.content)

// 后端不同模型返回的用量字段名不统一，这里两种都兼容
const usageText = computed(() => {
  const usage = props.message.usage
  if (!usage) return ''
  const prompt = usage.input_tokens ?? usage.prompt_tokens ?? 0
  const completion = usage.output_tokens ?? usage.completion_tokens ?? 0
  const total = prompt + completion
  return total > 0 ? `${total} tokens` : ''
})
</script>

<template>
  <div
    class="flex w-full animate-fade-up gap-3"
    :class="isUser ? 'flex-row-reverse' : 'flex-row'"
  >
    <!-- 头像：用户用文字，AI 用叶子图标 -->
    <div
      class="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl shadow-sm"
      :class="
        isUser
          ? 'bg-gradient-to-br from-brand-400 to-brand-600 text-white'
          : 'border border-sky-100 bg-white text-brand-500'
      "
    >
      <span v-if="isUser" class="text-xs font-semibold">我</span>
      <Leaf v-else class="h-5 w-5" />
    </div>

    <div
      class="flex max-w-[78%] flex-col gap-1"
      :class="isUser ? 'items-end' : 'items-start'"
    >
      <!-- 气泡主体 -->
      <div
        class="whitespace-pre-wrap break-words rounded-2xl px-4 py-3 text-[15px] leading-7"
        :class="[
          isUser
            ? 'rounded-br-md bg-gradient-to-br from-brand-500 to-brand-600 text-white shadow-soft'
            : 'rounded-bl-md border border-sky-100/80 bg-white/90 text-slate-700 shadow-soft backdrop-blur',
          isError ? 'border-rose-200 bg-rose-50/90 text-rose-600' : '',
        ]"
      >
        <!-- 用户上传的图片 -->
        <div
          v-if="message.images?.length"
          class="mb-2 grid gap-2"
          :class="message.images.length > 1 ? 'grid-cols-2' : 'grid-cols-1'"
        >
          <img
            v-for="(src, index) in message.images"
            :key="index"
            :src="src"
            alt="用户上传的植物图片"
            class="max-h-44 w-full rounded-xl object-cover"
          />
        </div>

        <!-- 等待首个 token：跳动的小圆点 -->
        <div v-if="showTyping" class="flex items-center gap-1.5 py-1">
          <span
            v-for="index in 3"
            :key="index"
            class="h-2 w-2 animate-bounce rounded-full bg-brand-300"
            :style="{ animationDelay: `${(index - 1) * 0.15}s` }"
          ></span>
        </div>

        <!-- 正文 + 打字机光标 -->
        <template v-else>
          <span>{{ message.content }}</span>
          <span
            v-if="isStreaming"
            class="ml-0.5 inline-block h-4 w-[2px] translate-y-0.5 animate-blink bg-brand-400 align-middle"
          ></span>
        </template>
      </div>

      <!-- 气泡下方的辅助信息 -->
      <div class="flex items-center gap-3 px-1 text-[11px] text-slate-400">
        <button
          v-if="isError"
          class="inline-flex items-center gap-1 text-brand-600 transition hover:text-brand-700"
          @click="emit('retry', message)"
        >
          <RotateCcw class="h-3.5 w-3.5" />
          重试
        </button>
        <span v-if="!isUser && message.latencyMs">
          {{ (message.latencyMs / 1000).toFixed(1) }}s
          <template v-if="usageText"> · {{ usageText }}</template>
        </span>
      </div>
    </div>
  </div>
</template>
