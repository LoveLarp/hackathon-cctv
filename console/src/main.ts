import { createApp } from 'vue'
import { createPinia } from 'pinia'
import './styles/fonts.css'
import './styles/tokens.css'
import './styles/base.css'
import App from './App.vue'
import { initApi } from './api'
import { setUnauthorizedHandler } from './api/auth'
import { i18n } from './i18n'

await initApi()

const { router } = await import('./router')
const app = createApp(App)
app.use(createPinia())
app.use(i18n)
app.use(router)

setUnauthorizedHandler(() => {
  void import('./stores/session').then(({ useSession }) => {
    useSession().logout()
    void router.replace({ name: 'login' })
  })
})

app.mount('#app')
