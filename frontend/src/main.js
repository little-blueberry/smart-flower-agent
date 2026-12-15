import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './style.css'
import 'github-markdown-css/github-markdown.css'

createApp(App).use(router).mount('#app')
