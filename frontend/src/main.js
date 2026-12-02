import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import Viewer from 'v-viewer'
import 'viewerjs/dist/viewer.css'

import App from './App.vue'
import router from './router'
import './styles.css'

const app = createApp(App)
app.use(ElementPlus, { locale: zhCn })
app.use(Viewer, { defaultOptions: { zIndex: 3000 } })
app.use(router)
app.mount('#app')
