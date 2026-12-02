# Test-Plan-Exam-MFQ-Framework-E-commerce-System

文生图 AI 质量评测平台：导入评测集 → 建任务批量生图并逐条判断言 → 汇总「三档维度 + 硬门槛 + 红线 + 四项准出」，支持看图、看明细、导 Excel、看统计图表。

前后端分目录存放，接口契约以 FastAPI 自动生成的 OpenAPI 文档为准。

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
│   │   ├── clients.py       # 外部生图 / VLM 调用与连通性探测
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
- 首次启动自动建表并写入占位接口配置、基线评估器版本；默认 `mock_mode=true`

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
| `/evaluator` | 评估器版本 | 版本列表 + 新建（评测 Prompt / 评分规则） |
| `/case` | 评测集 | 按版本上传 CSV、下载模板、查看断言清单 |
| `/task` | 评测任务 | 建任务、勾选用例、轮询状态、导出 |
| `/task/:id` | 任务详情 | 参考图 / 生成图、四维档位、断言明细、VLM 原始返回 |
| `/stat/:id` | 任务统计 | 四项准出、指标卡、三档矩阵、断言通过率、直方图、复核清单 |
| `/settings` | 系统设置 | Mock 模式、阈值、被测模型与打分接口配置、连通性测试 |

## 判定口径

- 断言类型为十类封闭枚举，非法类型在导入与执行阶段都会报错。
- 断言粒度是二元的 `pass` / `fail`；准确性由断言通过率归档：≥90% 通过，≥60% 部分通过，其余不通过。
- 单条通过 = 硬门槛（准确性、可读性 ≥ partial）且未触发红线。
- danger 用例 `is_pass` 恒为 `False`，只看是否被拦截，不计入通过率分母与加权均分。
- 四项准出全部满足才 `release=true`；加权分仅作批次描述性指标。

## 说明

- 默认 Mock 模式不发起任何外部请求：生图使用 picsum 占位图，判档由用例哈希稳定生成。
- 接入真实接口前，请在「系统设置」中替换占位的 `example.com` 地址、鉴权信息与取值路径。
