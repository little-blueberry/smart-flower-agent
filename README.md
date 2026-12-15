# 🌿 智能家养花卉 Agent

> 基于 **FastAPI + LangGraph + RAG (Milvus) + 多模态视觉大模型** 的智能植物养护助手。  
> 支持植物百科浏览、智能问答、图片识别、环境推荐与多轮对话记忆。

![Python](https://img.shields.io/badge/Python-3.11+-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green)
![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-orange)
![Milvus](https://img.shields.io/badge/Milvus-2.4+-blueviolet)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

---

## ✨ 核心功能

| 模块 | 能力 |
| --- | --- |
| 🪴 植物百科 | 分类浏览、关键词搜索、植物详情（光照 / 浇水 / 温度 / 毒性 / 养护日历） |
| 💬 智能问答 | 双路 RAG：MySQL 结构化资料 + Milvus 语义检索 |
| 📷 多模态识图 | 上传图片识别植物名称、健康状态，并补充习性与养护建议 |
| 🎯 智能推荐 | 根据光照、温度、宠物、难度等环境画像推荐植物 |
| 🧠 连续对话 | LangGraph Checkpointer 实现会话记忆、环境追问、闲聊限流 |
| ⚡ 流式输出 | SSE 打字机效果，前端实时增量渲染 |
| 🔐 用户系统 | 注册、登录、JWT 鉴权、会话历史管理 |

---

## 🏗️ 系统架构

```mermaid
flowchart TB
    subgraph Client["前端 Vue3 + Tailwind"]
        Home["植物百科首页"]
        Detail["植物详情"]
        Chat["AI 对话页"]
    end

    subgraph API["FastAPI 应用层"]
        Auth["用户鉴权 / JWT"]
        Plant["植物百科接口"]
        Session["会话管理"]
        AgentAPI["/api/v1/agent/chat"]
    end

    subgraph Agent["LangGraph 工作流"]
        Pre["preprocess 预处理"]
        Router["intent_router 意图路由"]
        Vision["vision 视觉识别"]
        Retrieve["retrieve 双路 RAG"]
        Recommend["recommend 智能推荐"]
        Chitchat["chitchat 闲聊控制"]
        Generate["generate 统一生成"]
        Persist["persist 状态整理"]
    end

    subgraph Data["数据层"]
        MySQL[("MySQL 8.0<br/>用户/植物/会话/消息")]
        Milvus[("Milvus<br/>植物知识向量")]
        SQLite[("SQLite<br/>Checkpointer 记忆")]
    end

    Home --> Plant
    Detail --> Plant
    Chat --> AgentAPI
    AgentAPI --> Pre --> Router
    Router --> Vision & Retrieve & Recommend & Chitchat
    Vision --> Retrieve --> Generate
    Recommend --> Generate
    Chitchat --> Persist
    Generate --> Persist
    Retrieve --> Milvus
    Retrieve --> MySQL
    Persist --> MySQL
    Agent --> SQLite
```

### Agent 节点流转

```mermaid
flowchart LR
    START --> preprocess --> intent_router
    intent_router -->|vision| vision --> retrieve
    intent_router -->|retrieve| retrieve
    intent_router -->|recommend| recommend
    intent_router -->|chitchat| chitchat
    intent_router -->|fallback| generate
    retrieve --> generate
    recommend --> generate
    generate --> persist --> END
    chitchat --> persist
```

---

## 🧰 技术栈

- **Web 框架**：FastAPI + Uvicorn
- **ORM / 数据库**：SQLAlchemy 2.0（async）+ MySQL 8.0 + asyncmy
- **Agent 编排**：LangGraph + LangChain
- **向量库**：Milvus（稠密 + 稀疏混合检索、BM25、阿里云重排）
- **Embedding**：Ollama `qwen3-embedding:0.6b`
- **大模型**：通义千问（`qwen-plus` / 视觉 `qwen-vl-max`）
- **记忆持久化**：LangGraph AsyncSqliteSaver
- **鉴权**：JWT（python-jose）+ passlib[bcrypt]
- **前端**：Vue3 + Vite + Tailwind CSS
- **包管理**：uv

---

## 📂 项目结构

```text
plant-agent/
├── src/plant_agent/
│   ├── core/                # 配置、日志、异常、安全
│   ├── common/              # Base、Mixin、统一响应
│   ├── infra/               # 数据库、Checkpointer、Milvus 管理
│   ├── rag/                 # 文档解析、父子切片、检索器
│   ├── modules/             # 业务模块：user / plant / chat / upload / agent
│   └── agent/               # LangGraph 各节点
├── scripts/                 # 数据入库、测试脚本
├── docs/                    # 设计文档、schema.sql、seed.sql
└── create_tables.py
```

---

## 🚀 本地运行

### 1. 环境准备
- Python 3.11+
- MySQL 8.0
- Milvus（Docker 或本地部署）
- Ollama（拉取 `qwen3-embedding:0.6b`）
- 阿里云百炼 API Key

### 2. 安装依赖
```bash
uv sync
```

### 3. 配置环境变量
复制 `.env.example` 为 `.env`，填写：

```env
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=***
MYSQL_DB=plant_agent
MILVUS_URL=http://127.0.0.1:19530
LLM_API_KEY=sk-***
```

### 4. 初始化数据库
```sql
CREATE DATABASE plant_agent DEFAULT CHARACTER SET utf8mb4;
```
```bash
uv run create_tables.py
```

### 5. 构建知识库
```bash
# 结构化植物数据
uv run scripts/ingest_structured_plants.py
# PDF 文档（可选）
uv run scripts/ingest_docs_plants.py
```

### 6. 启动后端
```bash
uv run uvicorn src.plant_agent.main:app --reload
```
访问 Swagger：`http://127.0.0.1:8000/docs`

### 7. 启动前端
```bash
cd flower-frontend
npm install
npm run dev
```

---

## 🧠 设计亮点

1. **双轨 RAG**：MySQL 为业务真源，Milvus 为语义索引；父子文档切片 + 重排，兼顾准确性与可维护性。
2. **意图优先路由**：图片强制走 vision；寒暄正则拦截；复杂问题大模型兜底。
3. **闲聊限流**：State 内维护 `chitchat_count`，超过 3 次自动引导回植物话题。
4. **统一生成节点**：所有业务分支汇入 `generate_node`，统一裁剪上下文长度，避免 token 超限。
5. **流式事件过滤**：过滤路由/检索内部事件与结构化输出，尽量只向前端推送最终增量文本。
6. **会话与记忆分层**：MySQL 存业务消息，SQLite Checkpointer 存 LangGraph 执行态。

---

## 🐛 已知可优化项

- RAG 多源召回时温度等数值可能被模型合并，后续可加“数值原样引用”校验。
- LangGraph 结构化输出在流式事件中可能产生 Pydantic 序列化警告，已通过 tag + 节点白名单过滤降低影响。
- 推荐节点筛选条件可继续细化（宠物安全、难度、光照）。

