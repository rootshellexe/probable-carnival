import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import FindingsView from './views/FindingsView.vue'
import ResourceView from './views/ResourceView.vue'
import SetupView from './views/SetupView.vue'
import ReportsView from './views/ReportsView.vue'
import AuditView from './views/AuditView.vue'
import './style.css'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: FindingsView },
    { path: '/resource/:id', component: ResourceView, props: true },
    { path: '/setup', component: SetupView },
    { path: '/reports', component: ReportsView },
    { path: '/audit', component: AuditView },
  ],
})

createApp(App).use(createPinia()).use(router).mount('#app')
