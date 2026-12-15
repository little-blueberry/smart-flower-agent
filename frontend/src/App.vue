<script setup>
import { CircleAlert, CircleCheck, Info, X } from 'lucide-vue-next'
import { removeToast, toastState } from './utils/toast'

const icons = { success: CircleCheck, error: CircleAlert, info: Info }
</script>

<template>
  <RouterView v-slot="{ Component }">
    <Transition name="page" mode="out-in">
      <component :is="Component" />
    </Transition>
  </RouterView>

  <!-- 全局轻提示：axios 拦截器和页面共用 -->
  <div class="pointer-events-none fixed right-4 top-4 z-[100] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2">
    <TransitionGroup name="toast">
      <div v-for="item in toastState.items" :key="item.id" class="pointer-events-auto flex items-start gap-2.5 rounded-2xl border bg-white/95 px-4 py-3 text-sm shadow-soft backdrop-blur" :class="item.type === 'error' ? 'border-rose-100 text-rose-600' : item.type === 'success' ? 'border-leaf-100 text-leaf-700' : 'border-brand-100 text-brand-700'">
        <component :is="icons[item.type]" class="mt-0.5 h-4 w-4 shrink-0" />
        <span class="flex-1 leading-5">{{ item.message }}</span>
        <button class="text-slate-400 hover:text-slate-600" aria-label="关闭提示" @click="removeToast(item.id)"><X class="h-4 w-4" /></button>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.page-enter-active, .page-leave-active { transition: opacity 0.16s ease; }
.page-enter-from, .page-leave-to { opacity: 0; }
.toast-enter-active, .toast-leave-active { transition: all 0.2s ease; }
.toast-enter-from, .toast-leave-to { opacity: 0; transform: translateX(16px); }
</style>
