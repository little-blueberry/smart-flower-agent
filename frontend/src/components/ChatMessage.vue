<script setup>
import { computed } from 'vue'
import { marked } from 'marked'
import { BookOpen, Leaf, RotateCcw } from 'lucide-vue-next'
import { assetUrl } from '../utils/format'

const props = defineProps({ message: { type: Object, required: true } })
const emit = defineEmits(['retry', 'followup'])

const isUser = computed(() => props.message.role === 'user')
const streaming = computed(() => props.message.status === 'streaming')
const failed = computed(() => props.message.status === 'error')
const waiting = computed(() => streaming.value && !props.message.content)

const usageText = computed(() => {
  const usage = props.message.usage
  if (!usage) return ''
  const total = (usage.input_tokens ?? usage.prompt_tokens ?? 0) + (usage.output_tokens ?? usage.completion_tokens ?? 0)
  return total ? `${total} tokens` : ''
})

// 将 Markdown 转换为 HTML
const compiledMarkdown = computed(() => {
  if (!props.message.content) return ''
  
  // 👇 核心修复：把字面量 \n 替换成真实的回车换行
  const cleanText = props.message.content.replace(/\\n/g, '\n')
  
  return marked(cleanText)
})
</script>

<template>
  <div class="flex animate-fade-up gap-3" :class="isUser ? 'flex-row-reverse' : 'flex-row'">
    <span class="mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl shadow-sm" :class="isUser ? 'bg-gradient-to-br from-brand-500 to-brand-600 text-xs font-semibold text-white' : 'border border-brand-100 bg-white text-brand-500'">
      <template v-if="isUser">我</template><Leaf v-else class="h-5 w-5" />
    </span>

    <div class="flex max-w-[82%] flex-col gap-1.5 sm:max-w-[76%]" :class="isUser ? 'items-end' : 'items-start'">
      <!-- 👇 修复了 :class 的语法错误，去掉了导致间距过大的 whitespace-pre-wrap -->
      <div 
        class="break-words rounded-2xl px-4 py-3 text-sm leading-7 sm:text-[15px]" 
        :class="[
          isUser ? 'rounded-br-md bg-gradient-to-br from-brand-500 to-brand-600 text-white shadow-soft' : 'rounded-bl-md border border-brand-100/70 bg-white text-slate-700 shadow-card', 
          failed ? 'border-rose-200 bg-rose-50 text-rose-600' : ''
        ]"
      >
        <div v-if="message.images?.length" class="mb-2 grid gap-2" :class="message.images.length > 1 ? 'grid-cols-2' : 'grid-cols-1'">
          <img v-for="(image, index) in message.images" :key="index" :src="assetUrl(image)" alt="对话中的植物图片" class="max-h-52 rounded-xl object-cover" />
        </div>

        <div v-if="waiting" class="flex items-center gap-1.5 py-1" aria-label="AI 正在思考">
          <span v-for="index in 3" :key="index" class="h-2 w-2 animate-bounce rounded-full bg-brand-300" :style="{ animationDelay: `${(index - 1) * 0.15}s` }"></span>
        </div>

        <template v-else>
          <!-- 如果是 AI 回复，且内容不为空，就渲染 Markdown -->
          <div v-if="!isUser && message.content" class="w-full overflow-x-auto">
            <div 
              class="custom-markdown prose prose-sm max-w-none break-words"
              v-html="compiledMarkdown"
            ></div>
          </div>
          
          <!-- 如果是用户发的，或者出错内容，就纯文本渲染 -->
          <span v-else>{{ message.content || (failed ? '回复失败，请重试' : '') }}</span>
          
          <!-- 光标闪烁 -->
          <span v-if="streaming" class="ml-0.5 inline-block h-4 w-0.5 translate-y-0.5 animate-blink bg-brand-400"></span>
        </template>
      </div>

      <!-- RAG 引用：后端返回植物 ID 时可直接跳详情 -->
      <div v-if="message.references?.length" class="flex flex-wrap gap-2">
        <RouterLink v-for="reference in message.references" :key="reference.plant_id || reference.id" :to="`/plant/${reference.plant_id || reference.id}`" class="inline-flex items-center gap-1 rounded-lg border border-brand-100 bg-white px-2.5 py-1 text-[11px] text-brand-600 hover:bg-brand-50">
          <BookOpen class="h-3 w-3" />{{ reference.name || reference.title || '查看参考资料' }}
        </RouterLink>
      </div>

      <!-- 环境追问以快捷按钮呈现，点击后直接作为下一轮提问 -->
      <div v-if="message.followup?.options?.length" class="flex flex-wrap gap-2">
        <button v-for="option in message.followup.options" :key="option" class="rounded-full border border-brand-200 bg-brand-50 px-3 py-1.5 text-xs text-brand-700 hover:bg-brand-100" @click="emit('followup', option)">{{ option }}</button>
      </div>

      <div class="flex items-center gap-3 px-1 text-[11px] text-slate-400">
        <button v-if="failed" class="inline-flex items-center gap-1 text-brand-600 hover:text-brand-700" @click="emit('retry', message)"><RotateCcw class="h-3 w-3" />重试</button>
        <span v-if="!isUser && message.latencyMs">{{ (message.latencyMs / 1000).toFixed(1) }}s<template v-if="usageText"> · {{ usageText }}</template></span>
      </div>
    </div>
  </div>
</template>