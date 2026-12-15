<script setup>
import { computed, nextTick, ref } from 'vue'
import { ImagePlus, Loader2, Send, X } from 'lucide-vue-next'

const props = defineProps({
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['send'])

const MAX_IMAGES = 2
const MAX_SIZE = 4 * 1024 * 1024 // 4MB，base64 后体积还会涨约 1/3

const text = ref('')
const images = ref([])
const errorText = ref('')
const textarea = ref(null)
const fileInput = ref(null)

const canSend = computed(
  () => !props.disabled && Boolean(text.value.trim() || images.value.length),
)

/** 输入框随内容自动增高，最多到 140px 后内部滚动 */
function autoGrow() {
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 140)}px`
}

function pickImage() {
  fileInput.value?.click()
}

/** 选图：校验类型与体积后转成 Base64 Data URL */
async function onFilesChange(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = '' // 允许重复选同一个文件
  errorText.value = ''

  for (const file of files) {
    if (images.value.length >= MAX_IMAGES) {
      errorText.value = `最多上传 ${MAX_IMAGES} 张图片`
      break
    }
    if (!file.type.startsWith('image/')) {
      errorText.value = '只支持 JPG / PNG / WebP 图片'
      continue
    }
    if (file.size > MAX_SIZE) {
      errorText.value = '单张图片不能超过 4MB'
      continue
    }
    images.value.push({ name: file.name, dataUrl: await readAsDataURL(file) })
  }
}

function readAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('图片读取失败'))
    reader.readAsDataURL(file)
  })
}

function removeImage(index) {
  images.value.splice(index, 1)
  errorText.value = ''
}

function submit() {
  if (!canSend.value) return
  emit('send', {
    text: text.value,
    images: images.value.map((item) => item.dataUrl),
  })
  // 发送后立刻清空，输入框高度复位
  text.value = ''
  images.value = []
  errorText.value = ''
  nextTick(autoGrow)
}

/** Enter 发送；Shift+Enter 换行；输入法组合状态下不拦截 */
function onKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}
</script>

<template>
  <div class="border-t border-sky-100/80 bg-white/80 shadow-bar backdrop-blur-md">
    <div class="mx-auto w-full max-w-3xl px-4 py-3">
      <!-- 待发送图片预览 -->
      <div v-if="images.length" class="mb-2 flex gap-2">
        <div
          v-for="(image, index) in images"
          :key="`${image.name}-${index}`"
          class="group relative"
        >
          <img
            :src="image.dataUrl"
            alt="待发送图片"
            class="h-16 w-16 rounded-xl border border-sky-100 object-cover"
          />
          <button
            class="absolute -right-1.5 -top-1.5 rounded-full bg-slate-700/80 p-0.5 text-white opacity-0 transition group-hover:opacity-100"
            title="移除图片"
            @click="removeImage(index)"
          >
            <X class="h-3 w-3" />
          </button>
        </div>
      </div>

      <!-- 输入框容器 -->
      <div
        class="flex items-end gap-2 rounded-3xl border border-sky-100 bg-white px-2 py-2 shadow-soft transition focus-within:border-brand-300 focus-within:ring-4 focus-within:ring-brand-100/70"
      >
        <button
          class="mb-0.5 rounded-2xl p-2 text-slate-400 transition hover:bg-brand-50 hover:text-brand-600 disabled:cursor-not-allowed disabled:opacity-40"
          :disabled="disabled || images.length >= MAX_IMAGES"
          title="上传图片"
          @click="pickImage"
        >
          <ImagePlus class="h-5 w-5" />
        </button>

        <textarea
          ref="textarea"
          v-model="text"
          rows="1"
          :disabled="disabled"
          class="max-h-36 flex-1 resize-none bg-transparent px-1 py-2 text-[15px] leading-6 text-slate-700 outline-none placeholder:text-slate-400 disabled:opacity-60"
          placeholder="描述你的植物问题，例如：绿萝叶子发黄怎么办？"
          @input="autoGrow"
          @keydown="onKeydown"
        ></textarea>

        <button
          class="mb-0.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-600 text-white shadow-sm transition hover:from-brand-600 hover:to-brand-700 disabled:cursor-not-allowed disabled:from-slate-200 disabled:to-slate-300 disabled:text-slate-400"
          :disabled="!canSend"
          title="发送"
          @click="submit"
        >
          <Loader2 v-if="disabled" class="h-5 w-5 animate-spin" />
          <Send v-else class="h-5 w-5" />
        </button>
      </div>

      <!-- 提示行 -->
      <div class="mt-1.5 flex items-center justify-between gap-4 px-2 text-[11px]">
        <span :class="errorText ? 'text-rose-500' : 'text-slate-400'">
          {{ errorText || 'AI 建议仅供参考，请结合自家环境判断' }}
        </span>
        <span class="hidden shrink-0 text-slate-400 sm:inline">
          Enter 发送 · Shift + Enter 换行
        </span>
      </div>

      <input
        ref="fileInput"
        type="file"
        accept="image/png,image/jpeg,image/webp"
        multiple
        class="hidden"
        @change="onFilesChange"
      />
    </div>
  </div>
</template>
