import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import { initAppearance } from './ui/appearance'
import './style.css'

initAppearance()
createApp(App).use(router).mount('#app')
