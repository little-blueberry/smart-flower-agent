import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/Login.vue'), meta: { title: '登录' } },
    { path: '/', name: 'home', component: () => import('../views/Home.vue'), meta: { title: '植物百科' } },
    { path: '/plant/:id', name: 'plant-detail', component: () => import('../views/PlantDetail.vue'), meta: { title: '植物详情' } },
    { path: '/chat', name: 'chat', component: () => import('../views/Chat.vue'), meta: { title: 'AI 智能助手' } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.afterEach((to) => {
  document.title = `${to.meta.title || '智能花卉'} - 智能花卉 Agent`
})

export default router
