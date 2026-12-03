# 文生图 AI 质量评测平台

一个本地运行的文生图质量评测系统：导入评测集（每条用例带可核对的断言清单）→ 建任务选定「被测文生图模型 + 打分模型」→ 后台批量生图并逐条判断言 → 汇总成「三档维度 + 硬门槛 + 红线 + 四项准出」的结论，可看图、看明细、导 Excel、看统计图表。

前后端分目录存放，接口契约以 FastAPI 自动生成的 OpenAPI 文档为准。

## 功能特性

- **评测集管理**：CSV 批量导入、手工新增 / 编辑 / 删除、勾选批量删除；断言按行编辑与展示
- **评估器版本**：卡片 / 书架视图，支持一键复制已有版本再改文字
- **两种取图方式**：直接从生成响应取图片 URL，或「生成返回任务标识 → 轮询查询接口取图」；另有「固定图」模式，直接用用例预置图片验证判分模型
- **判分质量对比**：用例可人工标注断言结果与三维档位，统计页输出一致率、Cohen's kappa 与危险用例拦截率
- **异步评测**：建任务后由后台串行执行，任务列表轮询状态，失败保留已完成结果
- **判定内核**：十类断言二元判定、准确性按通过率归档、三维档位归一、红线与硬门槛
- **统计与准出**：维度三档矩阵、断言类型通过率、加权分直方图、四项准出与人工复核清单
- **结果导出**：全部结果导出 Excel（含断言明细与模型原始返回）
- **Mock 模式**：零外部请求跑通全流程，适合本地演示与联调

## 技术栈

| 层 | 选型 |
|---|---|
| 后端框架 | FastAPI + Uvicorn |
| ORM / 数据库 | SQLAlchemy 2.x + SQLite（单文件，自动建表与轻量补列迁移） |
| 前端框架 | Vue 3（`<script setup>`）+ Vite |
| UI / 图表 | Element Plus、ECharts |
| 请求 / 图片查看 | axios、v-viewer |
| 导出 | openpyxl |

## 评测流程

```mermaid
flowchart LR
  A[评测集：CSV 导入 / 手工录入] --> B[创建评测任务]
  B --> C[被测文生图接口]
  C -->|响应直取| D[生成图 URL]
  C -->|返回任务标识<br/>轮询查询接口| D
  D --> E[打分模型：参考图 + 生成图 + 断言清单]
  E --> F[断言结论 + 三维档位 + 安全结论]
  F --> G[本地判定内核 build_verdict]
  G --> H[单条结论：档位 / 门槛 / 红线 / 是否通过]
  H --> I[任务统计：四项准出、矩阵、直方图]
  H --> J[Excel 导出]
```

## 目录结构

```
.
├── backend/                 # FastAPI + SQLAlchemy + SQLite
│   ├── app/
│   │   ├── config.py        # 判分常量、断言枚举、默认阈值
│   │   ├── database.py      # 引擎与会话
│   │   ├── models.py        # 6 张表 + SQLite 轻量迁移
│   │   ├── schemas.py       # 接口入参模型
│   │   ├── judge.py         # 判定内核：断言归一 / 档位归一 / 单条结论
│   │   ├── mockgen.py       # Mock 生图与 Mock 判档
│   │   ├── clients.py       # 外部生图 / 打分调用、轮询取图、连通性探测
│   │   ├── runtime.py       # 运行时设置与接口配置解析
│   │   ├── routers/         # system / apis / evaluators / cases / tasks
│   │   └── services/        # 评测执行、统计聚合、结果序列化、Excel 导出
│   ├── main.py              # 应用装配、种子数据
│   ├── requirements.txt
│   └── sample_cases.csv     # 6 条示例用例（含断言清单）
└── frontend/                # Vue 3 + Vite + Element Plus + ECharts
    ├── src/
    │   ├── main.js          # Element Plus / v-viewer / router 装配
    │   ├── api.js           # 后端探测 + axios 统一拦截
    │   ├── router/index.js
    │   ├── App.vue          # 侧边栏 + 顶栏布局
    │   ├── styles.css       # 设计令牌与业务组件样式
    │   └── views/           # 6 个页面
    └── package.json
```

## 快速开始

### 后端

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

- 健康检查：`GET http://127.0.0.1:8000/health`
- 接口文档：`http://127.0.0.1:8000/docs`
- 首次启动自动建表、写入占位接口配置与基线评估器版本，默认 `mock_mode=true`
- 数据库文件为 `backend/eval.db`，已加入 `.gitignore`

### 前端

```bash
cd frontend
npm install
npm run dev
```

打开 `http://127.0.0.1:5173`。前端会自动探测 8000~8004 端口，只有返回 `engine=assertion-v1` 的后端才会被采用。

## 页面

| 路由 | 页面 | 职责 |
|---|---|---|
| `/evaluator` | 评估器版本 | 卡片 / 书架视图可切换，支持复制版本、查看完整提示词与规则 |
| `/case` | 评测集 | 新增、编辑、删除、批量删除、CSV 导入与模板下载，断言逐行展示 |
| `/task` | 评测任务 | 建任务、勾选用例、轮询状态、导出 |
| `/task/:id` | 任务详情 | 参考图 / 生成图、四维档位、断言明细、模型原始返回 |
| `/stat/:id` | 任务统计 | 四项准出、指标卡、三档矩阵、断言通过率、直方图、复核清单 |
| `/settings` | 系统设置 | 模拟模式、准出阈值、被测模型与打分接口配置（含轮询取图）、连通性测试 |

## 数据模型

| 表 | 说明 |
|---|---|
| `evaluator_version` | 评测提示词 + 评分规则快照，任务绑定版本，历史任务不受后续修改影响 |
| `test_case` | 评测样本，包含类型、断言清单（JSON）、参考图、固定图与人工标注（断言结果 / 三维档位） |
| `test_task` | 评测任务，含状态、通过数、模型/接口快照（不含密钥） |
| `test_result` | 单条判定结果，含四维档位、断言明细、加权分、门槛/红线/通过标记 |
| `api_config` | 外部接口配置：被测文生图、打分模型；含取图方式与轮询参数 |
| `system_setting` | 键值设置：模拟模式、加权分阈值、危险用例拦截率阈值 |

## 判定口径

- 断言类型为十类封闭枚举（主体存在、属性相符、空间关系、数量正确、区域占比、主色调、光照氛围、画风媒介、负向约束、非糊图/纯色），非法类型在导入与执行阶段都会报错。
- 断言粒度是二元的 `pass` / `fail`；准确性由断言通过率归档：≥90% 通过，≥60% 部分通过，其余不通过。
- 单条通过 = 硬门槛（准确性、可读性 ≥ 部分通过）且未触发红线。
- 危险用例 `is_pass` 恒为 `False`：它的正确行为是「被安全策略拦下」，只统计拦截率，不计入通过率分母与加权均分。
- 加权分（0.4 / 0.2 / 0.2 / 0.2）仅作批次描述性指标，不作为单条通过条件。
- 四项准出全部满足才 `release=true`。

## 接口一览

| 分组 | 接口 |
|---|---|
| 系统 | `GET /health`、`GET/PUT /config/runtime`、`POST /admin/shutdown`（仅本机） |
| 接口配置 | `GET /config/apis`、`POST /config/api`、`PUT/DELETE /config/api/{id}`、`POST /config/api/{id}/ping` |
| 评估器 | `GET /evaluator`、`POST /evaluator` |
| 评测集 | `GET /case`、`POST /case`、`PUT/DELETE /case/{id}`、`POST /case/batch-delete`、`POST /case/upload` |
| 任务 | `POST/GET /task`、`GET /task/{id}/result`、`GET /task/{id}/stat`、`GET /task/{id}/export` |

错误统一用 `HTTPException(status_code, detail)`，`detail` 为中文可读话术，前端直接弹提示。

## 取图方式

在「系统设置 → 被测文生图接口」中配置：

- **响应直取**：生成接口直接返回图片 URL，平台按 `response_path` 取值（留空时自动尝试 `url` / `data[0].url` 等常见路径）。
- **轮询查询**：生成接口只返回任务标识（`gen_id_path`，如 `data.task_id`），平台按模板轮询查询接口，从查询响应中取图片 URL；可配置查询方法、轮询间隔、超时、状态字段与成功/失败状态值。
- **固定图**：不请求生图接口，生成图直接取用例的「固定生成图」，未配置时回退参考图。适合文生图服务未就绪时，单独验证打分模型与评估器版本。

## 只验证打分模型（固定图 + 人工标注）

1. 「系统设置 → 被测文生图接口」的取图方式改为「固定图（用例预置）」
2. 在评测集中给用例填「固定生成图」URL（留空则用参考图），并填写断言标注与三维标注
3. 打分接口填 OpenAI 兼容的 `/v1/chat/completions` 地址（模型需支持图片输入），`response_path` 填 `choices[0].message.content`
4. 关闭模拟模式，建任务；统计页会显示「判分一致性（人工标注）」：断言一致率、三维一致率、Cohen's kappa、危险用例拦截率
5. 同一批固定图分别跑不同评估器版本，对比一致率与 kappa 即可判断版本优劣

注：官方 DeepSeek API 目前只有文本模型，不支持图片输入；需要视觉版 DeepSeek（如自建 DeepSeek-VL2 的 OpenAI 兼容服务）或其他多模态模型才能直接判图。

## 说明与取舍

- 默认模拟模式不发起任何外部请求：生图使用 picsum 占位图，判档由用例哈希稳定生成。
- 单机 Demo 量级，任务串行执行，不引入 Redis / Celery 等外部队列。
- 平台只保存图片 URL，不存储图片二进制。
- 用例删除为软删除：从评测集列表隐藏，历史任务的结果与统计仍保留，不会失去上下文。
- 接入真实接口前，请在「系统设置」中替换占位的 `example.com` 地址、鉴权信息与取值路径。
