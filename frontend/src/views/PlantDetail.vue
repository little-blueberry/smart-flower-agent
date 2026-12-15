<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowLeft, CalendarDays, Check, ChevronRight, CloudSun, Droplets, Eye, Flower2, Leaf, Loader2, MessageCircleMore, ShieldAlert, Sprout, Sun, Thermometer } from 'lucide-vue-next'
import { getPlantDetail } from '../api/plant'
import { assetUrl, difficultyText } from '../utils/format'

const route = useRoute()
const plant = ref(null)
const loading = ref(true)
const errorText = ref('')
const activeImage = ref('')

const gallery = computed(() => {
  if (!plant.value) return []
  return [...new Set([plant.value.cover_image, ...(plant.value.gallery || [])].filter(Boolean))]
})

const careItems = computed(() => {
  const care = plant.value?.care || {}
  return [
    { label: '光照', value: care.light, icon: Sun, color: 'bg-amber-50 text-amber-500' },
    { label: '水分', value: care.water, icon: Droplets, color: 'bg-sky-50 text-sky-500' },
    { label: '温度', value: care.temperature, icon: Thermometer, color: 'bg-rose-50 text-rose-500' },
    { label: '湿度', value: care.humidity, icon: CloudSun, color: 'bg-cyan-50 text-cyan-500' },
  ]
})

const calendarEntries = computed(() =>
  Object.entries(plant.value?.care_calendar || {}).map(([name, value]) => ({
    name,
    value: formatCalendarValue(value),
  })),
)

function formatCalendarValue(value) {
  if (Array.isArray(value)) return value.join('；')
  if (value && typeof value === 'object') {
    return Object.entries(value).map(([key, item]) => `${key}：${item}`).join('；')
  }
  return String(value)
}

async function loadDetail(id) {
  loading.value = true
  errorText.value = ''
  plant.value = null
  try {
    plant.value = await getPlantDetail(id)
    activeImage.value = gallery.value[0] || ''
  } catch (error) {
    errorText.value = error.message
  } finally {
    loading.value = false
  }
}

// 同一路由组件在相关推荐之间跳转时会复用，因此监听 id 重新加载
watch(() => route.params.id, (id) => id && loadDetail(id), { immediate: true })
</script>

<template>
  <div class="min-h-screen bg-gradient-to-b from-brand-50/70 to-slate-50">
    <header class="border-b border-brand-100/60 bg-white/80 backdrop-blur-xl">
      <div class="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 lg:px-8">
        <button class="flex items-center gap-2 text-sm text-slate-500 transition hover:text-brand-600" @click="$router.back()"><ArrowLeft class="h-4 w-4" /> 返回百科</button>
        <RouterLink to="/" class="flex items-center gap-2 font-semibold text-slate-800"><Leaf class="h-5 w-5 text-brand-500" /> 智能花卉</RouterLink>
        <RouterLink to="/chat" class="flex items-center gap-1.5 text-sm font-medium text-brand-600"><MessageCircleMore class="h-4 w-4" /><span class="hidden sm:inline">问问 AI</span></RouterLink>
      </div>
    </header>

    <main class="mx-auto max-w-6xl px-4 py-7 lg:px-8">
      <div v-if="loading" class="flex min-h-[55vh] items-center justify-center text-brand-500"><Loader2 class="h-7 w-7 animate-spin" /></div>
      <div v-else-if="errorText" class="rounded-3xl bg-white py-20 text-center shadow-card"><p class="text-rose-500">{{ errorText }}</p><button class="mt-4 rounded-full bg-brand-600 px-5 py-2 text-sm text-white" @click="loadDetail(route.params.id)">重新加载</button></div>

      <template v-else-if="plant">
        <div class="grid gap-7 lg:grid-cols-[1.05fr_0.95fr]">
          <!-- 图集 -->
          <section>
            <div class="relative aspect-[4/3] overflow-hidden rounded-[28px] bg-gradient-to-br from-brand-100 to-leaf-50 shadow-soft">
              <Leaf class="absolute left-1/2 top-1/2 h-16 w-16 -translate-x-1/2 -translate-y-1/2 text-brand-200" />
              <img v-if="activeImage" :src="assetUrl(activeImage)" :alt="plant.name" class="relative h-full w-full object-cover" @error="$event.target.style.display = 'none'" />
              <span class="absolute left-4 top-4 rounded-full bg-white/85 px-3 py-1.5 text-xs font-medium text-brand-700 backdrop-blur">{{ plant.category?.name || '植物图鉴' }}</span>
              <span class="absolute bottom-4 right-4 flex items-center gap-1 rounded-full bg-slate-900/45 px-3 py-1 text-[11px] text-white backdrop-blur"><Eye class="h-3 w-3" /> {{ plant.view_count }}</span>
            </div>
            <div v-if="gallery.length > 1" class="scrollbar-thin mt-3 flex gap-3 overflow-x-auto pb-1">
              <button v-for="image in gallery" :key="image" class="h-20 w-24 shrink-0 overflow-hidden rounded-2xl border-2 transition" :class="activeImage === image ? 'border-brand-500' : 'border-transparent opacity-70 hover:opacity-100'" @click="activeImage = image"><img :src="assetUrl(image)" class="h-full w-full object-cover" :alt="`${plant.name}图集`" /></button>
            </div>
          </section>

          <!-- 名称与核心信息 -->
          <section class="flex flex-col justify-center">
            <div class="flex flex-wrap items-center gap-2">
              <span v-if="plant.is_indoor" class="inline-flex items-center gap-1 rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-leaf-700"><Check class="h-3.5 w-3.5" /> 适合家养</span>
              <span v-else class="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-600">更适合户外</span>
              <span class="rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-600">{{ difficultyText[plant.difficulty] }}</span>
            </div>
            <h1 class="mt-5 text-3xl font-bold tracking-tight text-slate-800 sm:text-4xl">{{ plant.name }}</h1>
            <p v-if="plant.alias" class="mt-2 text-sm text-slate-500">别名：{{ plant.alias }}</p>
            <p v-if="plant.latin_name" class="mt-1 font-serif text-sm italic text-slate-400">{{ plant.latin_name }}</p>
            <p v-if="plant.summary" class="mt-5 text-sm leading-7 text-slate-600">{{ plant.summary }}</p>

            <div class="mt-5 flex flex-wrap gap-2"><span v-for="tag in plant.tags || []" :key="tag" class="rounded-lg bg-white px-2.5 py-1 text-xs text-brand-600 shadow-sm"># {{ tag }}</span></div>
            <div class="mt-5 flex flex-wrap gap-2 text-xs">
              <span v-if="plant.air_purifying" class="inline-flex items-center gap-1 text-leaf-600"><Sprout class="h-4 w-4" /> 有助净化空气</span>
              <span v-if="plant.toxicity" class="inline-flex items-center gap-1 text-amber-600"><ShieldAlert class="h-4 w-4" /> {{ plant.toxicity }}</span>
            </div>

            <RouterLink :to="{ path: '/chat', query: { plant: plant.name } }" class="mt-7 flex w-fit items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-medium text-white shadow-soft transition hover:bg-brand-700">咨询这株植物的养护 <ChevronRight class="h-4 w-4" /></RouterLink>
          </section>
        </div>

        <!-- 养护参数 -->
        <section class="mt-10">
          <div class="mb-4 flex items-center gap-2"><Flower2 class="h-5 w-5 text-brand-500" /><h2 class="text-lg font-semibold text-slate-800">养护关键参数</h2></div>
          <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <article v-for="item in careItems" :key="item.label" class="rounded-3xl border border-white bg-white p-5 shadow-card">
              <span class="flex h-10 w-10 items-center justify-center rounded-2xl" :class="item.color"><component :is="item.icon" class="h-5 w-5" /></span>
              <h3 class="mt-4 text-xs font-medium text-slate-400">{{ item.label }}要求</h3>
              <p class="mt-1.5 text-sm font-medium leading-6 text-slate-700">{{ item.value || '暂无详细数据' }}</p>
            </article>
          </div>
          <div v-if="plant.care?.soil || plant.care?.fertilizer" class="mt-4 grid gap-4 rounded-3xl border border-brand-100/60 bg-brand-50/50 p-5 text-sm leading-7 sm:grid-cols-2">
            <p v-if="plant.care.soil"><span class="font-semibold text-brand-700">土壤：</span>{{ plant.care.soil }}</p>
            <p v-if="plant.care.fertilizer"><span class="font-semibold text-brand-700">施肥：</span>{{ plant.care.fertilizer }}</p>
          </div>
        </section>

        <!-- 详细介绍 -->
        <section class="mt-10 grid gap-6 lg:grid-cols-[1.4fr_0.8fr]">
          <article class="rounded-3xl border border-white bg-white p-6 shadow-card sm:p-8">
            <h2 class="text-lg font-semibold text-slate-800">植物介绍</h2>
            <p class="mt-4 whitespace-pre-line text-sm leading-8 text-slate-600">{{ plant.description || plant.summary || '详细介绍正在整理中。' }}</p>
          </article>
          <article class="rounded-3xl border border-white bg-white p-6 shadow-card">
            <div class="flex items-center gap-2"><CalendarDays class="h-5 w-5 text-leaf-500" /><h2 class="text-lg font-semibold text-slate-800">养护日历</h2></div>
            <div v-if="calendarEntries.length" class="mt-5 space-y-5">
              <div v-for="entry in calendarEntries" :key="entry.name" class="relative border-l-2 border-brand-100 pl-4">
                <span class="absolute -left-[5px] top-1 h-2 w-2 rounded-full bg-brand-400"></span>
                <h3 class="text-sm font-semibold text-slate-700">{{ entry.name }}</h3>
                <p class="mt-1 text-xs leading-6 text-slate-500">{{ entry.value }}</p>
              </div>
            </div>
            <p v-else class="mt-5 text-sm text-slate-400">暂无季节性养护数据</p>
          </article>
        </section>

        <!-- 相关推荐 -->
        <section v-if="plant.related?.length" class="mt-10">
          <h2 class="mb-4 text-lg font-semibold text-slate-800">你可能还喜欢</h2>
          <div class="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <RouterLink v-for="item in plant.related" :key="item.id" :to="`/plant/${item.id}`" class="group overflow-hidden rounded-2xl bg-white shadow-card">
              <div class="aspect-[4/3] overflow-hidden bg-brand-50"><img :src="assetUrl(item.cover_image)" :alt="item.name" class="h-full w-full object-cover transition group-hover:scale-105" /></div>
              <p class="p-3 text-center text-sm font-medium text-slate-700 group-hover:text-brand-600">{{ item.name }}</p>
            </RouterLink>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>
