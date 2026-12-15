<script setup>
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Eye, EyeOff, Leaf, Loader2, LockKeyhole, UserRound } from 'lucide-vue-next'
import { login, register } from '../api/auth'
import { authStore } from '../stores/auth'
import { toast } from '../utils/toast'

const router = useRouter()
const route = useRoute()
const isRegister = ref(false)
const submitting = ref(false)
const showPassword = ref(false)
const errorText = ref('')
const form = reactive({ account: '', password: '', confirmPassword: '', nickname: '' })

const title = computed(() => (isRegister.value ? '创建你的花卉账号' : '欢迎回来'))

function switchMode() {
  isRegister.value = !isRegister.value
  errorText.value = ''
  form.password = ''
  form.confirmPassword = ''
}

async function submit() {
  errorText.value = ''
  if (!form.account.trim() || !form.password) {
    errorText.value = '请填写用户名和密码'
    return
  }
  if (isRegister.value && form.password !== form.confirmPassword) {
    errorText.value = '两次输入的密码不一致'
    return
  }

  submitting.value = true
  try {
    // 登录和注册成功后都会返回 user + token，可直接建立登录态
    const data = isRegister.value
      ? await register({
          username: form.account.trim(),
          password: form.password,
          confirm_password: form.confirmPassword,
          nickname: form.nickname.trim() || null,
        })
      : await login({ account: form.account.trim(), password: form.password })

    authStore.setAuth(data)
    toast.success(isRegister.value ? '注册成功，已自动登录' : '登录成功')
    await router.replace(String(route.query.redirect || '/'))
  } catch (error) {
    errorText.value = error.message
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="relative flex min-h-screen items-center justify-center overflow-hidden bg-gradient-to-br from-brand-50 via-slate-50 to-leaf-50 px-4 py-10">
    <div class="pointer-events-none absolute -left-24 -top-24 h-80 w-80 rounded-full bg-brand-200/50 blur-3xl"></div>
    <div class="pointer-events-none absolute -bottom-28 -right-20 h-96 w-96 rounded-full bg-leaf-100/70 blur-3xl"></div>

    <RouterLink to="/" class="absolute left-5 top-5 flex items-center gap-2 text-sm text-slate-500 transition hover:text-brand-600">
      <Leaf class="h-4 w-4" /> 返回植物百科
    </RouterLink>

    <main class="relative grid w-full max-w-4xl overflow-hidden rounded-[28px] border border-white/80 bg-white/85 shadow-soft backdrop-blur-xl md:grid-cols-[0.9fr_1.1fr]">
      <!-- 品牌区 -->
      <section class="relative hidden flex-col justify-between overflow-hidden bg-gradient-to-br from-brand-600 to-brand-500 p-10 text-white md:flex">
        <div class="absolute -right-16 -top-16 h-52 w-52 rounded-full border-[30px] border-white/10"></div>
        <div class="flex items-center gap-3">
          <span class="flex h-11 w-11 items-center justify-center rounded-2xl bg-white/15"><Leaf class="h-6 w-6" /></span>
          <span class="text-lg font-semibold">智能花卉 Agent</span>
        </div>
        <div>
          <p class="text-sm tracking-widest text-brand-100">GROW WITH INTELLIGENCE</p>
          <h2 class="mt-4 text-3xl font-semibold leading-snug">让每一片叶子，<br />都被温柔照料。</h2>
          <p class="mt-5 text-sm leading-7 text-brand-100">植物百科、AI 养护问答、拍照识别与问题诊断，为你的家庭园艺提供科学建议。</p>
        </div>
        <p class="text-xs text-brand-100">Knowledge · Care · Diagnosis</p>
      </section>

      <!-- 表单区 -->
      <section class="p-7 sm:p-10">
        <div class="mb-8">
          <span class="mb-4 inline-flex rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-600">{{ isRegister ? 'JOIN US' : 'WELCOME BACK' }}</span>
          <h1 class="text-2xl font-bold text-slate-800">{{ title }}</h1>
          <p class="mt-2 text-sm text-slate-400">{{ isRegister ? '注册后即可保存你的养护对话记录' : '登录后继续你的植物养护旅程' }}</p>
        </div>

        <form class="space-y-5" @submit.prevent="submit">
          <label class="block">
            <span class="mb-2 block text-sm font-medium text-slate-600">{{ isRegister ? '用户名' : '用户名或邮箱' }}</span>
            <div class="relative">
              <UserRound class="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input v-model="form.account" required minlength="4" maxlength="120" autocomplete="username" class="h-12 w-full rounded-xl border border-slate-200 bg-slate-50 pl-10 pr-4 text-sm outline-none transition focus:border-brand-400 focus:bg-white focus:ring-4 focus:ring-brand-100" :placeholder="isRegister ? '字母开头，4-50 位字母、数字或下划线' : '请输入用户名或邮箱'" />
            </div>
          </label>

          <label v-if="isRegister" class="block">
            <span class="mb-2 block text-sm font-medium text-slate-600">昵称 <span class="font-normal text-slate-400">（选填）</span></span>
            <input v-model="form.nickname" maxlength="50" class="h-12 w-full rounded-xl border border-slate-200 bg-slate-50 px-4 text-sm outline-none focus:border-brand-400 focus:bg-white focus:ring-4 focus:ring-brand-100" placeholder="希望我们怎么称呼你" />
          </label>

          <label class="block">
            <span class="mb-2 block text-sm font-medium text-slate-600">密码</span>
            <div class="relative">
              <LockKeyhole class="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input v-model="form.password" required minlength="8" maxlength="32" :type="showPassword ? 'text' : 'password'" :autocomplete="isRegister ? 'new-password' : 'current-password'" class="h-12 w-full rounded-xl border border-slate-200 bg-slate-50 pl-10 pr-11 text-sm outline-none transition focus:border-brand-400 focus:bg-white focus:ring-4 focus:ring-brand-100" placeholder="8-32 位，建议包含字母和数字" />
              <button type="button" class="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-brand-600" :aria-label="showPassword ? '隐藏密码' : '显示密码'" @click="showPassword = !showPassword">
                <EyeOff v-if="showPassword" class="h-4 w-4" /><Eye v-else class="h-4 w-4" />
              </button>
            </div>
          </label>

          <label v-if="isRegister" class="block">
            <span class="mb-2 block text-sm font-medium text-slate-600">确认密码</span>
            <input v-model="form.confirmPassword" required minlength="8" maxlength="32" type="password" autocomplete="new-password" class="h-12 w-full rounded-xl border border-slate-200 bg-slate-50 px-4 text-sm outline-none focus:border-brand-400 focus:bg-white focus:ring-4 focus:ring-brand-100" placeholder="请再次输入密码" />
          </label>

          <p v-if="errorText" class="rounded-xl bg-rose-50 px-3 py-2.5 text-sm text-rose-600">{{ errorText }}</p>

          <button type="submit" :disabled="submitting" class="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-brand-600 to-brand-500 text-sm font-semibold text-white shadow-soft transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-60">
            <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
            {{ submitting ? '请稍候…' : isRegister ? '注册并登录' : '登录' }}
            <ArrowRight v-if="!submitting" class="h-4 w-4" />
          </button>
        </form>

        <div class="mt-6 text-center text-sm text-slate-400">
          {{ isRegister ? '已经有账号了？' : '还没有账号？' }}
          <button class="ml-1 font-medium text-brand-600 hover:text-brand-700" @click="switchMode">{{ isRegister ? '去登录' : '去注册' }}</button>
        </div>
      </section>
    </main>
  </div>
</template>
