/**
 * 前端入口：装配 Element Plus（中文语言包）、图片预览插件与路由。
 */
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

// 中文语言包：分页、空数据等内置文案显示为中文
app.use(ElementPlus, { locale: zhCn })

// 图片点击放大预览；zIndex 抬高，避免被弹窗遮罩盖住
app.use(Viewer, { defaultOptions: { zIndex: 3000 } })

app.use(router)
app.mount('#app')
