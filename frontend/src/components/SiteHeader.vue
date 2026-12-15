<script setup>
import { onMounted } from 'vue'
import { Leaf, MessageCircleMore, Search, UserRound } from 'lucide-vue-next'
import { getCurrentUser } from '../api/auth'
import { authStore } from '../stores/auth'

const props = defineProps({
  keyword: { type: String, default: '' },
})
const emit = defineEmits(['update:keyword', 'search'])

onMounted(async () => {
  if (authStore.state.accessToken && !authStore.state.user) {
    try {
      authStore.setUser(await getCurrentUser())
    } catch {
      // 错误提示由 axios 拦截器统一处理
    }
  }
})
</script>

<template>
  <header class="sticky top-0 z-40 border-b border-brand-100/70 bg-white/85 backdrop-blur-xl">
    <div class="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:gap-6 lg:px-8">
      <RouterLink to="/" class="flex shrink-0 items-center gap-2.5">
        <span class="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-leaf-500 text-white shadow-soft">
          <Leaf class="h-5 w-5" />
        </span>
        <span class="hidden sm:block">
          <span class="block text-base font-bold tracking-tight text-slate-800">智能花卉</span>
          <span class="block text-[10px] tracking-widest text-brand-500">PLANT AGENT</span>
        </span>
      </RouterLink>

      <div class="relative mx-auto w-full max-w-xl">
        <Search class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          :value="keyword"
          class="h-10 w-full rounded-full border border-slate-200 bg-slate-50 pl-10 pr-4 text-sm outline-none transition placeholder:text-slate-400 focus:border-brand-300 focus:bg-white focus:ring-4 focus:ring-brand-100"
          placeholder="搜索植物名称或别名"
          @input="emit('update:keyword', $event.target.value)"
          @keyup.enter="emit('search')"
        />
      </div>

      <div class="flex shrink-0 items-center gap-1.5 sm:gap-3">
        <RouterLink
          to="/chat"
          class="flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-2 text-sm font-medium text-brand-700 transition hover:bg-brand-100"
        >
          <MessageCircleMore class="h-4 w-4" />
          <span class="hidden md:inline">AI 助手</span>
        </RouterLink>

        <RouterLink v-if="!authStore.isLoggedIn.value" to="/login" class="rounded-full border border-slate-200 px-3 py-2 text-sm text-slate-600 hover:border-brand-200 hover:text-brand-600">
          登录
        </RouterLink>
        <div v-else class="flex items-center gap-2 rounded-full bg-white py-1 pl-1 pr-1 sm:pr-3">
          <img v-if="authStore.state.user?.avatar_url" :src="authStore.state.user.avatar_url" class="h-8 w-8 rounded-full object-cover" alt="用户头像" />
          <span v-else class="flex h-8 w-8 items-center justify-center rounded-full bg-brand-100 text-brand-600">
            <UserRound class="h-4 w-4" />
          </span>
          <span class="hidden max-w-24 truncate text-xs font-medium text-slate-600 sm:block">{{ authStore.displayName.value }}</span>
        </div>
      </div>
    </div>
  </header>
</template>
