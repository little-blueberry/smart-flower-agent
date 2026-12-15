<script setup>
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { ChevronRight, Eye, ImageOff, Leaf, Loader2, SearchX, Sparkles, Sprout } from 'lucide-vue-next'
import SiteHeader from '../components/SiteHeader.vue'
import { getCategories, getPlants } from '../api/plant'
import { assetUrl, difficultyText } from '../utils/format'

const keyword = ref('')
const categories = ref([])
const activeCategory = ref('')
const plants = ref([])
const page = ref(1)
const total = ref(0)
const hasNext = ref(false)
const loading = ref(true)
const loadingMore = ref(false)
const errorText = ref('')
let searchTimer = null

async function loadCategories() {
  try {
    const data = await getCategories()
    categories.value = data.items || []
  } catch {
    // 分类失败不阻断植物列表，错误由拦截器提示
  }
}

async function loadPlants(append = false) {
  if (append) loadingMore.value = true
  else loading.value = true
  errorText.value = ''

  try {
    const targetPage = append ? page.value + 1 : 1
    const data = await getPlants({
      category_id: activeCategory.value || undefined,
      keyword: keyword.value.trim() || undefined,
      page: targetPage,
      page_size: 20,
    })
    plants.value = append ? [...plants.value, ...(data.items || [])] : data.items || []
    page.value = data.page
    total.value = data.total
    hasNext.value = data.has_next
  } catch (error) {
    errorText.value = error.message
    if (!append) plants.value = []
  } finally {
    loading.value = false
    loadingMore.value = false
  }
}

function selectCategory(id) {
  if (activeCategory.value === id) return
  activeCategory.value = id
  loadPlants()
}

// 输入停顿 350ms 后自动搜索，避免每次按键都请求后端
watch(keyword, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => loadPlants(), 350)
})

onMounted(() => {
  loadCategories()
  loadPlants()
})
onUnmounted(() => clearTimeout(searchTimer))
</script>

<template>
  <div class="min-h-screen bg-gradient-to-b from-brand-50/80 via-slate-50 to-slate-50">
    <SiteHeader v-model:keyword="keyword" />

    <!-- 简洁的首页引导区 -->
    <section class="relative overflow-hidden border-b border-brand-100/60">
      <div class="pointer-events-none absolute right-[8%] top-0 h-48 w-48 rounded-full bg-leaf-100/70 blur-3xl"></div>
      <div class="relative mx-auto flex max-w-7xl items-center justify-between gap-6 px-4 py-9 lg:px-8">
        <div>
          <span class="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1 text-xs font-medium text-brand-600 shadow-sm"><Sparkles class="h-3.5 w-3.5" /> 你的家庭园艺知识库</span>
          <h1 class="mt-4 text-2xl font-bold tracking-tight text-slate-800 sm:text-3xl">发现适合你的那一抹绿</h1>
          <p class="mt-2 text-sm text-slate-500">从认识一株植物开始，让科学养护变得简单。</p>
        </div>
        <RouterLink to="/chat" class="group hidden items-center gap-2 rounded-2xl bg-white px-5 py-3 text-sm font-medium text-brand-700 shadow-card transition hover:-translate-y-0.5 sm:flex">
          问问 AI 养护助手 <ChevronRight class="h-4 w-4 transition group-hover:translate-x-0.5" />
        </RouterLink>
      </div>
    </section>

    <main class="mx-auto max-w-7xl px-4 py-7 lg:px-8">
      <!-- 分类 Tab：小屏幕横向滚动 -->
      <div class="scrollbar-thin -mx-1 flex gap-2 overflow-x-auto px-1 pb-3">
        <button class="flex shrink-0 items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium transition" :class="activeCategory === '' ? 'bg-brand-600 text-white shadow-soft' : 'border border-slate-200/80 bg-white text-slate-600 hover:border-brand-200 hover:text-brand-600'" @click="selectCategory('')">
          <Leaf class="h-4 w-4" /> 全部植物
        </button>
        <button v-for="category in categories" :key="category.id" class="flex shrink-0 items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium transition" :class="activeCategory === category.id ? 'bg-brand-600 text-white shadow-soft' : 'border border-slate-200/80 bg-white text-slate-600 hover:border-brand-200 hover:text-brand-600'" @click="selectCategory(category.id)">
          <Sprout class="h-4 w-4" />{{ category.name }}
          <span class="text-[11px] opacity-60">{{ category.plant_count }}</span>
        </button>
      </div>

      <div class="mb-5 mt-4 flex items-center justify-between">
        <h2 class="text-lg font-semibold text-slate-800">{{ keyword ? `“${keyword}”的搜索结果` : '植物图鉴' }}</h2>
        <span v-if="!loading" class="text-xs text-slate-400">共 {{ total }} 种植物</span>
      </div>

      <!-- 加载骨架 -->
      <div v-if="loading" class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
        <div v-for="index in 10" :key="index" class="animate-pulse overflow-hidden rounded-3xl bg-white shadow-card">
          <div class="aspect-[4/3] bg-slate-100"></div><div class="space-y-3 p-4"><div class="h-4 w-2/3 rounded bg-slate-100"></div><div class="h-3 w-full rounded bg-slate-100"></div></div>
        </div>
      </div>

      <!-- 错误与空状态 -->
      <div v-else-if="errorText" class="rounded-3xl border border-rose-100 bg-white py-16 text-center shadow-card">
        <p class="text-sm text-rose-500">{{ errorText }}</p>
        <button class="mt-4 rounded-full bg-brand-600 px-5 py-2 text-sm text-white" @click="loadPlants()">重新加载</button>
      </div>
      <div v-else-if="!plants.length" class="rounded-3xl border border-dashed border-brand-200 bg-white/70 py-16 text-center">
        <SearchX class="mx-auto h-10 w-10 text-brand-300" />
        <p class="mt-3 text-sm text-slate-500">暂时没有匹配的植物，换个关键词试试吧</p>
      </div>

      <!-- 植物卡片网格 -->
      <template v-else>
        <div class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          <RouterLink v-for="plant in plants" :key="plant.id" :to="`/plant/${plant.id}`" class="group overflow-hidden rounded-3xl border border-white bg-white shadow-card transition duration-300 hover:-translate-y-1 hover:shadow-soft">
            <div class="relative aspect-[4/3] overflow-hidden bg-gradient-to-br from-brand-50 to-leaf-50">
              <Leaf class="absolute left-1/2 top-1/2 h-10 w-10 -translate-x-1/2 -translate-y-1/2 text-brand-200" />
              <img :src="assetUrl(plant.cover_image)" :alt="plant.name" loading="lazy" class="relative h-full w-full object-cover transition duration-500 group-hover:scale-105" @error="$event.target.style.display = 'none'" />
              <span class="absolute left-3 top-3 rounded-full bg-white/90 px-2.5 py-1 text-[11px] font-medium text-brand-700 backdrop-blur">{{ plant.category_name || '植物' }}</span>
              <span v-if="plant.is_indoor" class="absolute right-3 top-3 rounded-full bg-leaf-500/90 px-2.5 py-1 text-[11px] font-medium text-white backdrop-blur">适合家养</span>
            </div>
            <div class="p-4">
              <div class="flex items-center justify-between gap-2">
                <h3 class="truncate text-base font-semibold text-slate-800 group-hover:text-brand-700">{{ plant.name }}</h3>
                <ChevronRight class="h-4 w-4 shrink-0 text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-brand-500" />
              </div>
              <p class="mt-1 truncate text-xs text-slate-400">{{ plant.alias || plant.summary || difficultyText[plant.difficulty] }}</p>
              <div class="mt-3 flex h-5 flex-wrap gap-1.5 overflow-hidden">
                <span v-for="tag in (plant.tags || []).slice(0, 2)" :key="tag" class="rounded-md bg-brand-50 px-2 py-0.5 text-[11px] text-brand-600">{{ tag }}</span>
                <span v-if="!plant.tags?.length" class="rounded-md bg-leaf-50 px-2 py-0.5 text-[11px] text-leaf-700">{{ difficultyText[plant.difficulty] }}</span>
              </div>
              <div class="mt-3 flex items-center gap-1 border-t border-slate-50 pt-2.5 text-[11px] text-slate-400"><Eye class="h-3 w-3" /> {{ plant.view_count }} 次浏览</div>
            </div>
          </RouterLink>
        </div>

        <div v-if="hasNext" class="mt-9 text-center">
          <button :disabled="loadingMore" class="inline-flex items-center gap-2 rounded-full border border-brand-200 bg-white px-6 py-2.5 text-sm font-medium text-brand-600 shadow-sm transition hover:bg-brand-50 disabled:opacity-60" @click="loadPlants(true)">
            <Loader2 v-if="loadingMore" class="h-4 w-4 animate-spin" />{{ loadingMore ? '加载中…' : '加载更多植物' }}
          </button>
        </div>
      </template>
    </main>
  </div>
</template>
