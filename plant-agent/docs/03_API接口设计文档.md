# 智能家养花卉 Agent —— API 接口设计文档

> 文档版本：v1.0
> 风格：RESTful + JSON；流式使用 SSE
> Base URL：`/api/v1`
> 鉴权：`Authorization: Bearer <access_token>`
> 在线文档：FastAPI 自动生成 `/docs`（Swagger UI）、`/redoc`

---

## 1. 通用约定

### 1.1 统一响应结构

**普通接口**

```json
{
  "code": 0,
  "message": "ok",
  "data": {},
  "request_id": "7f3a1c2b9d4e"
}
```

**分页数据**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [],
    "total": 128,
    "page": 1,
    "page_size": 20,
    "has_next": true
  },
  "request_id": "7f3a1c2b9d4e"
}
```

**错误响应**

```json
{
  "code": 40101,
  "message": "登录已过期，请重新登录",
  "data": null,
  "request_id": "7f3a1c2b9d4e"
}
```

### 1.2 约定细则

| 项 | 约定 |
| --- | --- |
| HTTP 状态码 | 语义化：200 成功、201 创建、400 参数错、401 未登录、403 无权、404 不存在、409 冲突、422 校验失败、429 限流、500 服务端错误 |
| 业务 code | `0` 成功；其余见 1.3；前端以 `code === 0` 判定成功 |
| 时间格式 | `YYYY-MM-DD HH:mm:ss`（本地时间 UTC+8） |
| ID 类型 | JSON 中统一为字符串，避免 JS 大整数精度丢失（后端 `int` → 序列化为 `str`） |
| 布尔 | `true` / `false`，不用 0/1 |
| 图片 URL | 返回相对路径（`/static/uploads/...`），前端拼接 `VITE_API_BASE` |
| 幂等 | 写接口支持 `Idempotency-Key` 头（可选，用于对话创建防重复） |
| 分页 | `page` 从 1 开始，`page_size` 默认 20、最大 100 |

### 1.3 业务错误码表

| code | HTTP | 含义 |
| --- | --- | --- |
| `0` | 200 | 成功 |
| `40000` | 400 | 参数错误 |
| `40100` | 401 | 未提供凭证 |
| `40101` | 401 | Token 过期/无效 |
| `40102` | 401 | 用户名或密码错误 |
| `40103` | 401 | Refresh Token 无效 |
| `40300` | 403 | 无权访问该资源 |
| `40401` | 404 | 植物不存在 |
| `40402` | 404 | 会话不存在 |
| `40403` | 404 | 消息不存在 |
| `40404` | 404 | 诊断记录不存在 |
| `40901` | 409 | 用户名已存在 |
| `40902` | 409 | 邮箱已注册 |
| `42200` | 422 | Pydantic 校验失败（`data.errors` 返回字段级信息） |
| `42901` | 429 | 请求过于频繁 |
| `42902` | 429 | Agent 调用次数超限 |
| `50000` | 500 | 服务器内部错误 |
| `50201` | 502 | LLM 服务不可用 |
| `50202` | 502 | 向量库不可用 |
| `50401` | 504 | 模型调用超时 |

### 1.4 接口总览

| # | 方法 | 路径 | 描述 | 鉴权 |
| --- | --- | --- | --- | --- |
| 1 | POST | `/auth/register` | 用户注册 | 否 |
| 2 | POST | `/auth/login` | 用户登录 | 否 |
| 3 | POST | `/auth/refresh` | 刷新 Access Token | 否（用 refresh） |
| 4 | GET | `/auth/me` | 获取当前用户信息 | 是 |
| 5 | PUT | `/auth/me` | 更新昵称/头像/简介 | 是 |
| 6 | GET | `/categories` | 分类列表 | 否 |
| 7 | GET | `/plants` | 植物列表（分类过滤 + 搜索 + 分页） | 否 |
| 8 | GET | `/plants/{plant_id}` | 植物详情 | 否 |
| 9 | GET | `/plants/search` | 名称搜索直达（联想） | 否 |
| 10 | POST | `/upload/image` | 通用图片上传 | 是 |
| 11 | POST | `/chat/sessions` | 创建会话 | 是 |
| 12 | GET | `/chat/sessions` | 会话列表 | 是 |
| 13 | GET | `/chat/sessions/{session_id}/messages` | 历史消息（游标分页） | 是 |
| 14 | PATCH | `/chat/sessions/{session_id}` | 重命名/置顶 | 是 |
| 15 | DELETE | `/chat/sessions/{session_id}` | 删除会话（软删） | 是 |
| 16 | POST | `/agent/chat` | **Agent 核心对话（支持流式）** | 是 |
| 17 | POST | `/diagnosis` | **智能诊断（上传图片）** | 是 |
| 18 | GET | `/diagnosis/records` | 诊断历史列表 | 是 |
| 19 | GET | `/diagnosis/records/{id}` | 诊断详情 | 是 |
| 20 | POST | `/diagnosis/records/{id}/feedback` | 诊断结果反馈 | 是 |

---

## 2. 用户鉴权模块

### 2.1 用户注册

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/auth/register` |
| 描述 | 用户名 + 密码注册，成功后直接返回 Token（免二次登录） |
| 鉴权 | 否 |
| 限流 | 10 次/分钟/IP |

**请求头**：`Content-Type: application/json`

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `username` | string | 是 | 4~50 位，字母/数字/下划线，字母开头 |
| `password` | string | 是 | 8~32 位，至少含字母和数字 |
| `confirm_password` | string | 是 | 必须与 password 一致 |
| `nickname` | string | 否 | 昵称，默认取 username |
| `email` | string | 否 | 邮箱，需符合邮箱格式 |

**请求示例**

```json
{
  "username": "green_thumb",
  "password": "Flower2026",
  "confirm_password": "Flower2026",
  "nickname": "绿手指",
  "email": "green@example.com"
}
```

**响应示例（201）**

```json
{
  "code": 0,
  "message": "注册成功",
  "data": {
    "user": {
      "id": "1001",
      "username": "green_thumb",
      "nickname": "绿手指",
      "avatar_url": null,
      "bio": null,
      "created_at": "2026-12-03 10:12:30"
    },
    "token": {
      "access_token": "eyJhbGciOiJIUzI1NiIs...",
      "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
      "token_type": "bearer",
      "expires_in": 7200
    }
  },
  "request_id": "a1b2c3"
}
```

**错误示例**

```json
{ "code": 40901, "message": "用户名已存在", "data": null, "request_id": "a1b2c3" }
```

---

### 2.2 用户登录

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/auth/login` |
| 描述 | 用户名/邮箱 + 密码登录，返回 Access/Refresh Token |
| 鉴权 | 否 |
| 限流 | 20 次/分钟/IP；同一账号连续失败 5 次锁定 15 分钟 |

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `account` | string | 是 | 用户名或邮箱 |
| `password` | string | 是 | 密码 |

```json
{ "account": "green_thumb", "password": "Flower2026" }
```

**响应示例（200）**

```json
{
  "code": 0,
  "message": "登录成功",
  "data": {
    "user": {
      "id": "1001",
      "username": "green_thumb",
      "nickname": "绿手指",
      "avatar_url": "/static/uploads/avatar/1001.png",
      "bio": "养了 30 盆绿植",
      "last_login_at": "2026-12-03 10:20:00"
    },
    "token": {
      "access_token": "eyJhbGciOiJIUzI1NiIs...",
      "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
      "token_type": "bearer",
      "expires_in": 7200
    }
  },
  "request_id": "b2c3d4"
}
```

**错误**

```json
{ "code": 40102, "message": "用户名或密码错误", "data": null, "request_id": "b2c3d4" }
```

---

### 2.3 刷新 Token

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/auth/refresh` |
| 描述 | 用 Refresh Token 换取新的 Access Token |
| 鉴权 | 否（body 携带 refresh_token） |

```json
{ "refresh_token": "eyJhbGciOiJIUzI1NiIs..." }
```

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
    "token_type": "bearer",
    "expires_in": 7200
  },
  "request_id": "c3d4e5"
}
```

---

### 2.4 获取当前用户信息（登录后首页展示头像/昵称）

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/auth/me` |
| 描述 | 返回当前登录用户资料，前端用于渲染顶部用户区 |
| 鉴权 | 是 |

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "id": "1001",
    "username": "green_thumb",
    "nickname": "绿手指",
    "avatar_url": "/static/uploads/avatar/1001.png",
    "bio": "养了 30 盆绿植",
    "email": "gre***@example.com",
    "created_at": "2026-11-01 09:00:00",
    "stats": {
      "chat_sessions": 12,
      "diagnosis_count": 5
    }
  },
  "request_id": "d4e5f6"
}
```

### 2.5 更新个人资料

| 项 | 内容 |
| --- | --- |
| 路径 | `PUT /api/v1/auth/me` |
| 鉴权 | 是 |

**请求体（全部可选，传哪个改哪个）**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `nickname` | string | 2~20 字 |
| `avatar_url` | string | 需为 `/upload/image` 返回的 URL |
| `bio` | string | ≤ 100 字 |

```json
{ "nickname": "绿手指阿伟", "avatar_url": "/static/uploads/2026/12/03/a1.jpg" }
```

响应为更新后的用户对象（同 2.4 的 `data`）。

---

## 3. 植物百科模块

### 3.1 分类列表

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/categories` |
| 描述 | 首页分类 Tab 数据，含每个分类下植物数量 |
| 鉴权 | 否 |
| 缓存 | 响应头 `Cache-Control: public, max-age=300` |

**Query 参数**

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `with_children` | bool | 否 | `false` | 是否返回二级分类（嵌套 `children`） |

**响应示例**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "id": "1",
        "name": "观叶植物",
        "slug": "foliage",
        "icon": "/static/icons/foliage.png",
        "description": "以叶片观赏为主的室内绿植",
        "plant_count": 26,
        "children": []
      },
      {
        "id": "2",
        "name": "多肉植物",
        "slug": "succulent",
        "icon": "/static/icons/succulent.png",
        "description": "耐旱好养的小可爱",
        "plant_count": 18,
        "children": []
      }
    ],
    "total": 8
  },
  "request_id": "e5f6a7"
}
```

---

### 3.2 植物列表（分类过滤 + 搜索 + 分页）

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/plants` |
| 描述 | 首页植物卡片网格；支持按分类筛选、关键词搜索、是否家养过滤 |
| 鉴权 | 否 |

**Query 参数**

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `category_id` | int | 否 | - | 分类 ID；不传则全部 |
| `keyword` | string | 否 | - | 名称/别名模糊搜索，≤ 50 字 |
| `is_indoor` | bool | 否 | - | `true` 只看适合家养 |
| `difficulty` | int | 否 | - | 1 新手 / 2 一般 / 3 进阶 |
| `sort` | string | 否 | `default` | `default` / `newest` / `popular`（view_count） |
| `page` | int | 否 | 1 | 页码 |
| `page_size` | int | 否 | 20 | 每页条数，最大 100 |

**请求示例**

```
GET /api/v1/plants?category_id=1&keyword=龟背&is_indoor=true&page=1&page_size=20
```

**响应示例**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "id": "1024",
        "name": "龟背竹",
        "alias": "蓬莱蕉,电线兰",
        "cover_image": "/static/plants/1024_cover.jpg",
        "category_id": "1",
        "category_name": "观叶植物",
        "is_indoor": true,
        "difficulty": 1,
        "summary": "耐阴好养的大型观叶植物，叶片自带天然裂孔",
        "tags": ["耐阴", "易养", "净化空气"],
        "view_count": 3821
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20,
    "has_next": false
  },
  "request_id": "f6a7b8"
}
```

> 实现要点：`keyword` 优先走全文索引 `MATCH(name, alias) AGAINST(? IN BOOLEAN MODE)`，命中为 0 时降级 `LIKE`；`category_id` 若是父分类，需展开为子分类 ID 集合再 `IN`。

---

### 3.3 植物详情

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/plants/{plant_id}` |
| 描述 | 详情页完整数据 |
| 鉴权 | 否 |
| 副作用 | `view_count + 1`（异步，失败不影响响应） |

**路径参数**：`plant_id`（int）

**响应示例**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "id": "1024",
    "name": "龟背竹",
    "alias": "蓬莱蕉,电线兰",
    "latin_name": "Monstera deliciosa",
    "category": { "id": "1", "name": "观叶植物", "slug": "foliage" },
    "cover_image": "/static/plants/1024_cover.jpg",
    "gallery": [
      "/static/plants/1024_1.jpg",
      "/static/plants/1024_2.jpg",
      "/static/plants/1024_3.jpg"
    ],
    "is_indoor": true,
    "difficulty": 1,
    "care": {
      "light": "明亮散射光，避免夏季正午直射",
      "water": "见干见湿，夏季 3~5 天一次，冬季 10 天一次",
      "temperature": "18-28℃",
      "humidity": "60%-80%",
      "soil": "疏松透气的腐叶土 + 珍珠岩",
      "fertilizer": "生长期每半月一次稀薄液肥"
    },
    "toxicity": "汁液有轻微刺激性，避免宠物啃食",
    "air_purifying": true,
    "summary": "耐阴好养的大型观叶植物，叶片自带天然裂孔",
    "description": "龟背竹原产墨西哥热带雨林……（长文本，支持 Markdown）",
    "care_calendar": {
      "spring": "换盆分株，逐步增加光照",
      "summer": "遮阴 50%，勤喷水增湿",
      "autumn": "减少施肥，保持通风",
      "winter": "控水保温，室温不低于 12℃"
    },
    "tags": ["耐阴", "易养", "净化空气"],
    "view_count": 3822,
    "related": [
      { "id": "1031", "name": "春羽", "cover_image": "/static/plants/1031_cover.jpg" }
    ],
    "created_at": "2026-10-01 00:00:00"
  },
  "request_id": "a7b8c9"
}
```

**404**

```json
{ "code": 40401, "message": "植物不存在或已下架", "data": null, "request_id": "a7b8c9" }
```

---

### 3.4 名称搜索直达（搜索框联想）

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/plants/search` |
| 描述 | 输入名称即时联想；返回精简字段 + 是否唯一命中（前端可自动跳详情） |
| 鉴权 | 否 |

**Query**

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `q` | string | 是 | 关键词，1~50 字 |
| `limit` | int | 否 | 默认 10，最大 20 |

```
GET /api/v1/plants/search?q=龟背
```

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      { "id": "1024", "name": "龟背竹", "alias": "蓬莱蕉", "cover_image": "/static/plants/1024_cover.jpg", "is_indoor": true }
    ],
    "exact_hit": true,
    "suggest_jump_id": "1024"
  },
  "request_id": "b8c9d0"
}
```

> `suggest_jump_id` 仅在"名称完全相等且结果唯一"时返回，供前端回车直达详情，满足"输入名称直达详情"的需求。

---

## 4. 图片上传

### 4.1 通用图片上传

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/upload/image` |
| 描述 | 上传头像、聊天图片、诊断图片 |
| Content-Type | `multipart/form-data` |
| 鉴权 | 是 |

**Form 字段**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `file` | file | 是 | jpg/jpeg/png/webp，≤ 5MB |
| `scene` | string | 否 | `avatar` / `chat` / `diagnosis`，默认 `chat`，用于分目录与后续策略 |

**响应**

```json
{
  "code": 0,
  "message": "上传成功",
  "data": {
    "url": "/static/uploads/2026/12/03/9f1c2a.jpg",
    "width": 1280,
    "height": 960,
    "size": 184320,
    "mime": "image/jpeg"
  },
  "request_id": "c9d0e1"
}
```

**错误**

```json
{ "code": 40000, "message": "图片格式不支持，仅允许 jpg/png/webp", "data": null, "request_id": "c9d0e1" }
```

---

## 5. 聊天会话模块

### 5.1 创建会话

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/chat/sessions` |
| 描述 | 新建空会话；也可由 `/agent/chat` 首次调用时自动创建 |
| 鉴权 | 是 |

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `title` | string | 否 | 默认"新对话" |
| `session_type` | string | 否 | `chat`（默认）/ `diagnosis` |

```json
{ "title": "龟背竹叶子发黄", "session_type": "chat" }
```

**响应（201）**

```json
{
  "code": 0,
  "message": "创建成功",
  "data": {
    "id": "501",
    "session_uuid": "8f14e45fceea167a5a36dedd4bea2543",
    "title": "龟背竹叶子发黄",
    "session_type": "chat",
    "env_profile": null,
    "message_count": 0,
    "last_message_at": null,
    "created_at": "2026-12-03 10:30:00"
  },
  "request_id": "d0e1f2"
}
```

---

### 5.2 会话列表

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/chat/sessions` |
| 鉴权 | 是 |

**Query**：`page`、`page_size`、`keyword`（可选，搜索标题）

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "id": "501",
        "session_uuid": "8f14e45fceea167a5a36dedd4bea2543",
        "title": "龟背竹叶子发黄",
        "session_type": "chat",
        "message_count": 6,
        "last_message_preview": "可能是浇水过多导致烂根……",
        "last_message_at": "2026-12-03 10:35:12",
        "is_pinned": false,
        "created_at": "2026-12-03 10:30:00"
      }
    ],
    "total": 12,
    "page": 1,
    "page_size": 20,
    "has_next": false
  },
  "request_id": "e1f2a3"
}
```

---

### 5.3 获取历史消息

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/chat/sessions/{session_id}/messages` |
| 描述 | 按游标向前翻页加载历史（聊天窗口上滑加载更多） |
| 鉴权 | 是（校验会话归属） |

**路径参数**：`session_id`（int）

**Query**

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `before_id` | int | 否 | - | 游标：只取 id 小于该值的消息；不传取最新 |
| `limit` | int | 否 | 20 | 单页条数，最大 50 |

**响应（按时间正序返回，便于前端直接渲染）**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session": {
      "id": "501",
      "session_uuid": "8f14e45fceea167a5a36dedd4bea2543",
      "title": "龟背竹叶子发黄",
      "env_profile": { "sunlight": "north", "heating": true, "room_temp": 23 }
    },
    "items": [
      {
        "id": "9001",
        "role": "user",
        "content": "我家的龟背竹叶子发黄了怎么办？",
        "content_type": "text",
        "image_urls": [],
        "created_at": "2026-12-03 10:31:00"
      },
      {
        "id": "9002",
        "role": "assistant",
        "content": "龟背竹叶片发黄最常见的原因是**浇水过多**……",
        "content_type": "text",
        "image_urls": [],
        "intent": "care_qa",
        "references": [
          {
            "plant_id": "1024",
            "plant_name": "龟背竹",
            "cover_image": "/static/plants/1024_cover.jpg",
            "chunk_id": "8001",
            "chunk_type": "disease",
            "score": 0.83
          }
        ],
        "followup": {
          "questions": ["你家龟背竹摆放的位置朝向如何？", "最近浇水频率是几天一次？"],
          "options": {
            "sunlight": ["朝南阳台", "朝北窗台", "室内无窗", "其他"]
          }
        },
        "created_at": "2026-12-03 10:31:08"
      }
    ],
    "has_more": true,
    "next_before_id": "9001"
  },
  "request_id": "f2a3b4"
}
```

---

### 5.4 重命名 / 置顶会话

| 项 | 内容 |
| --- | --- |
| 路径 | `PATCH /api/v1/chat/sessions/{session_id}` |
| 鉴权 | 是 |

```json
{ "title": "龟背竹养护咨询", "is_pinned": true }
```

```json
{ "code": 0, "message": "ok", "data": { "id": "501", "title": "龟背竹养护咨询", "is_pinned": true }, "request_id": "a3b4c5" }
```

### 5.5 删除会话

| 项 | 内容 |
| --- | --- |
| 路径 | `DELETE /api/v1/chat/sessions/{session_id}` |
| 描述 | 软删除（`status=0`），消息保留但不可见 |
| 鉴权 | 是 |

```json
{ "code": 0, "message": "已删除", "data": null, "request_id": "b4c5d6" }
```

---

## 6. Agent 核心对话接口（重点）

### 6.1 接口定义

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/agent/chat` |
| 描述 | 统一对话入口，支持文字、图片、图文混合；一次请求完成意图识别→（视觉识别）→RAG→生成→追问 |
| Content-Type | `multipart/form-data`（含图片）或 `application/json`（纯文本） |
| 鉴权 | 是 |
| 限流 | 20 次/分钟/用户，300 次/天/用户 |
| 超时 | 非流式 60s；流式首帧 10s、整体 120s |

**为什么用 multipart 而不是 Base64**

| 方案 | 优点 | 缺点 | 结论 |
| --- | --- | --- | --- |
| Base64 内嵌 JSON | 单请求、结构统一 | 体积膨胀 33%、大图占内存、日志难排查、无法走 CDN | 仅适合小图（头像） |
| **multipart** | 二进制直传、可多文件、Nginx/网关友好、便于流式读取校验 | 无法与 JSON 共用 body | **本项目采用** |
| 先上传再传 URL | 职责最清晰、可复用 | 多一次请求 | **推荐前端主用**（`/upload/image` + JSON 传 `image_urls`） |

> 因此接口**同时支持两种入参**：
> - `multipart/form-data`：字段 `text` + 多个 `images` 文件；
> - `application/json`：字段 `text` + `image_urls`（先调用上传接口得到）。

### 6.2 请求参数

**公共字段（两种 Content-Type 都有）**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `session_id` | int | 否 | 不传则自动创建新会话并在响应中返回 |
| `text` | string | 否* | 用户文本，≤ 2000 字；与 `images` 至少一个非空 |
| `images` | file[] / string[] | 否* | multipart 为文件数组（≤ 2 张，单张 ≤ 5MB）；JSON 为 URL 数组 |
| `intent_hint` | string | 否 | 前端强制意图：`identify` / `care_qa` / `recommend` / `diagnose`，仅在用户点了功能按钮时传 |
| `env_profile` | object | 否 | 本次附带的环境信息，会合并进会话 `env_profile` |
| `stream` | bool | 否 | 默认 `true`；`false` 走一次性返回 |

**`env_profile` 结构**

| key | 类型 | 取值 |
| --- | --- | --- |
| `sunlight` | string | `south` / `north` / `east` / `west` / `shade` |
| `heating` | bool | 是否有地暖/暖气 |
| `room_temp` | number | 室温（℃） |
| `humidity` | string | `dry` / `normal` / `humid` |
| `has_pet` | bool | 是否养宠物 |

**multipart 请求示例**

```
POST /api/v1/agent/chat
Authorization: Bearer eyJ...
Content-Type: multipart/form-data; boundary=----X

------X
Content-Disposition: form-data; name="session_id"

501
------X
Content-Disposition: form-data; name="text"

这盆植物是什么？叶子有点发黄
------X
Content-Disposition: form-data; name="images"; filename="plant.jpg"
Content-Type: image/jpeg

<binary>
------X--
```

**JSON 请求示例**

```json
{
  "session_id": 501,
  "text": "这盆植物是什么？叶子有点发黄",
  "image_urls": ["/static/uploads/2026/12/03/9f1c2a.jpg"],
  "env_profile": { "sunlight": "north", "heating": true, "room_temp": 23 },
  "stream": false
}
```

### 6.3 非流式响应（`stream=false`）

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "501",
    "message_id": "9010",
    "intent": "identify+diagnose",
    "answer": "从图片看，这是一株**龟背竹（Monstera deliciosa）**，天南星科龟背竹属……\n\n### 关于叶片发黄\n结合图片，叶缘发黄、盆土偏湿，优先考虑**浇水过多**……\n\n### 建议\n1. 暂停浇水 7 天，检查盆底是否积水；\n2. 移到通风处，保持散射光；\n3. 若根系发黑需脱盆修根。\n\n---\n想给你更准确的方案，还想确认两点：\n- 你家龟背竹摆放的位置朝向如何？\n- 室内是否有地暖或暖气？",
    "identification": {
      "plant_name": "龟背竹",
      "latin_name": "Monstera deliciosa",
      "category": "观叶植物",
      "confidence": 0.92,
      "matched_plant_id": "1024",
      "effects": ["净化空气", "耐阴观叶"]
    },
    "diagnosis": {
      "record_id": "3001",
      "diagnosis_type": "over_water",
      "severity": 2,
      "confidence": 0.78,
      "symptom_tags": ["叶缘发黄", "盆土偏湿"],
      "suggestions": ["暂停浇水 7 天", "加强通风", "检查排水孔"]
    },
    "references": [
      {
        "plant_id": "1024",
        "plant_name": "龟背竹",
        "cover_image": "/static/plants/1024_cover.jpg",
        "chunk_id": "8001",
        "chunk_type": "disease",
        "score": 0.83
      }
    ],
    "followup": {
      "questions": ["你家龟背竹摆放的位置朝向如何？", "室内是否有地暖或暖气？"],
      "options": {
        "sunlight": ["朝南阳台", "朝北窗台", "室内无窗", "其他"],
        "heating": ["有地暖", "有暖气片", "都没有"]
      }
    },
    "usage": { "prompt_tokens": 1820, "completion_tokens": 386, "latency_ms": 6420 },
    "degraded": false
  },
  "request_id": "c5d6e7"
}
```

### 6.4 流式响应（`stream=true`，默认）

响应头：

```
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache
X-Accel-Buffering: no
Connection: keep-alive
```

**SSE 事件序列**

| 顺序 | event | data 示例 | 说明 |
| --- | --- | --- | --- |
| 1 | `meta` | `{"session_id":"501","message_id":"9010","intent":"identify+diagnose","degraded":false}` | 首帧 |
| 2 | `identification` | `{"plant_name":"龟背竹","confidence":0.92,"matched_plant_id":"1024"}` | 有图片时 |
| 3 | `reference` | `{"plant_id":"1024","plant_name":"龟背竹","cover_image":"...","chunk_id":"8001","score":0.83}` | 可多次 |
| 4 | `token` | `{"t":"从图片看，"}` | 多次，增量文本 |
| 5 | `token` | `{"t":"这是一株龟背竹……"}` | - |
| 6 | `followup` | `{"questions":["你家龟背竹摆放的位置朝向如何？"],"options":{"sunlight":["朝南阳台","朝北窗台"]}}` | 追问项 |
| 7 | `done` | `{"message_id":"9010","usage":{"prompt_tokens":1820,"completion_tokens":386},"latency_ms":6420}` | 结束 |
| - | `error` | `{"code":50201,"message":"模型服务暂时不可用，请稍后重试"}` | 异常时替代 `done` |

**原始报文示例**

```
event: meta
data: {"session_id":"501","message_id":"9010","intent":"identify+diagnose","degraded":false}

event: identification
data: {"plant_name":"龟背竹","latin_name":"Monstera deliciosa","confidence":0.92,"matched_plant_id":"1024"}

event: reference
data: {"plant_id":"1024","plant_name":"龟背竹","cover_image":"/static/plants/1024_cover.jpg","chunk_id":"8001","score":0.83}

event: token
data: {"t":"从图片看，这是一株"}

event: token
data: {"t":"**龟背竹**，天南星科龟背竹属。"}

event: followup
data: {"questions":["你家龟背竹摆放的位置朝向如何？","室内是否有地暖或暖气？"],"options":{"sunlight":["朝南阳台","朝北窗台","室内无窗"]}}

event: done
data: {"message_id":"9010","usage":{"prompt_tokens":1820,"completion_tokens":386},"latency_ms":6420}
```

**后端实现要点**

```python
from fastapi.responses import StreamingResponse

@router.post("/agent/chat")
async def agent_chat(...):
    async def event_stream():
        try:
            async for event in agent_app.astream_events(state, version="v2"):
                yield format_sse(event)     # utils/sse.py 统一封装
        except LLMTimeoutError:
            yield format_sse({"event": "error", "data": {"code": 50401, "message": "模型响应超时"}})
        finally:
            await persist_message(...)      # 流结束后一次性落库
    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )
```

**前端消费要点**：`EventSource` 不支持 POST + 自定义 Header，需用 `fetch` + `ReadableStream` 手动解析 `\n\n` 分隔的事件块，并处理 `token` 的增量拼接。

### 6.5 四类能力的请求示例

| 能力 | 请求 | 预期 `intent` |
| --- | --- | --- |
| 多模态识别 | `text="这是什么植物"` + 1 张图 | `identify` |
| 养护问答 + 追问 | `text="绿萝冬天怎么浇水"` | `care_qa` |
| 智能推荐 | `text="卧室朝北，想要不用经常打理的绿植"` | `recommend` |
| 诊断 | `text="叶子这样是怎么了"` + 1 张病叶图，`intent_hint="diagnose"` | `diagnose` |

---

## 7. 智能诊断模块

### 7.1 发起诊断

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/diagnosis` |
| 描述 | 上传植物图片，返回结构化诊断（可单独使用，也可由 `/agent/chat` 自动触发） |
| Content-Type | `multipart/form-data` |
| 鉴权 | 是 |
| 限流 | 10 次/分钟/用户 |

**Form 字段**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `image` | file | 是 | 病叶/整株照片，≤ 5MB |
| `plant_id` | int | 否 | 已知植物 ID，可提升诊断准确率 |
| `description` | string | 否 | 补充描述，如"最近一周浇水两次" |
| `session_id` | int | 否 | 关联会话 |

**响应示例**

```json
{
  "code": 0,
  "message": "诊断完成",
  "data": {
    "record_id": "3001",
    "plant": {
      "plant_id": "1024",
      "plant_name": "龟背竹",
      "confidence": 0.91
    },
    "diagnosis_type": "over_water",
    "diagnosis_label": "浇水过多 / 疑似烂根",
    "severity": 2,
    "severity_label": "轻度",
    "confidence": 0.78,
    "symptom_tags": ["叶缘发黄", "盆土偏湿", "下部叶片下垂"],
    "conclusion": "结合图片判断，叶片自下而上发黄、叶缘软化，且盆土表面偏湿，符合浇水过多导致的根系缺氧表现。",
    "suggestions": [
      { "priority": 1, "action": "立即停止浇水，移至通风处", "reason": "加速盆土水分蒸发" },
      { "priority": 2, "action": "检查盆底排水孔是否堵塞", "reason": "排除积水隐患" },
      { "priority": 3, "action": "7 天后观察新叶，若持续恶化需脱盆修根", "reason": "判断是否已烂根" }
    ],
    "care_tips": "恢复期保持散射光，室温 18-28℃，暂不施肥。",
    "image_url": "/static/uploads/2026/12/03/9f1c2a.jpg",
    "model_name": "qwen-vl-max",
    "latency_ms": 5120,
    "created_at": "2026-12-03 10:31:06"
  },
  "request_id": "d6e7f8"
}
```

**低置信度响应（仍需 200，前端展示"无法确定"）**

```json
{
  "code": 0,
  "message": "诊断完成",
  "data": {
    "record_id": "3002",
    "diagnosis_type": "unknown",
    "diagnosis_label": "无法确定",
    "confidence": 0.31,
    "conclusion": "图片主体不够清晰或症状不明显，暂时无法给出确定结论。建议在自然光下拍摄叶片正反面，并补充近期浇水与光照情况。",
    "suggestions": [{ "priority": 1, "action": "重新拍摄清晰照片", "reason": "提升识别准确率" }]
  },
  "request_id": "e7f8a9"
}
```

### 7.2 诊断历史列表

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/diagnosis/records` |
| 鉴权 | 是 |

**Query**：`page`、`page_size`、`plant_id`（可选）、`diagnosis_type`（可选）

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "id": "3001",
        "plant_id": "1024",
        "plant_name": "龟背竹",
        "image_url": "/static/uploads/2026/12/03/9f1c2a.jpg",
        "diagnosis_type": "over_water",
        "diagnosis_label": "浇水过多 / 疑似烂根",
        "severity": 2,
        "confidence": 0.78,
        "created_at": "2026-12-03 10:31:06"
      }
    ],
    "total": 5,
    "page": 1,
    "page_size": 20,
    "has_next": false
  },
  "request_id": "f8a9b0"
}
```

### 7.3 诊断详情

| 项 | 内容 |
| --- | --- |
| 路径 | `GET /api/v1/diagnosis/records/{record_id}` |
| 鉴权 | 是（校验 `user_id` 归属） |
| 响应 | 同 7.1 的 `data` 结构 |

### 7.4 诊断反馈

| 项 | 内容 |
| --- | --- |
| 路径 | `POST /api/v1/diagnosis/records/{record_id}/feedback` |
| 鉴权 | 是 |

```json
{ "feedback": 1, "comment": "按建议处理后新叶恢复正常" }
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `feedback` | int | 是 | 1 有帮助 / -1 不准确 |
| `comment` | string | 否 | ≤ 200 字 |

```json
{ "code": 0, "message": "感谢反馈", "data": null, "request_id": "a9b0c1" }
```

---

## 8. 前端对接要点

### 8.1 axios 实例（JWT 注入 + 401 处理）

```typescript
const http = axios.create({ baseURL: import.meta.env.VITE_API_BASE + '/api/v1', timeout: 60000 });

http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('access_token');
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});

http.interceptors.response.use(
  (res) => {
    if (res.data.code !== 0) {
      ElMessage.error(res.data.message);
      return Promise.reject(res.data);
    }
    return res.data.data;
  },
  async (err) => {
    if (err.response?.status === 401) {
      // 尝试刷新一次，失败则跳登录
      const ok = await tryRefreshToken();
      if (ok) return http(err.config);
      router.push('/login');
    }
    return Promise.reject(err);
  }
);
```

### 8.2 SSE 解析（POST + Header）

```typescript
export async function chatStream(payload: FormData, onEvent: (evt: string, data: any) => void) {
  const resp = await fetch(`${base}/api/v1/agent/chat`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${localStorage.getItem('access_token')}` },
    body: payload,
  });
  if (!resp.ok || !resp.body) throw new Error('stream failed');

  const reader = resp.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const blocks = buf.split('\n\n');
    buf = blocks.pop() ?? '';
    for (const block of blocks) {
      const evtLine = block.split('\n').find((l) => l.startsWith('event:'));
      const dataLine = block.split('\n').find((l) => l.startsWith('data:'));
      if (!evtLine || !dataLine) continue;
      onEvent(evtLine.slice(6).trim(), JSON.parse(dataLine.slice(5).trim()));
    }
  }
}
```

### 8.3 页面与接口对应关系

| 页面 | 调用接口 |
| --- | --- |
| 首页 | `GET /categories`、`GET /plants`（分类/搜索/分页）、`GET /auth/me` |
| 植物详情 | `GET /plants/{id}` |
| 搜索框 | `GET /plants/search`（防抖 300ms，唯一命中回车跳详情） |
| 登录/注册 | `POST /auth/login`、`POST /auth/register` |
| 对话页 | `GET /chat/sessions`、`GET /chat/sessions/{id}/messages`、`POST /agent/chat`（SSE） |
| 诊断页 | `POST /upload/image`、`POST /diagnosis`、`GET /diagnosis/records` |

---

## 9. 接口自测清单

| # | 场景 | 期望 |
| --- | --- | --- |
| 1 | 重复用户名注册 | 409 / `40901` |
| 2 | 密码错误 5 次 | 第 6 次返回 `42901` 或锁定提示 |
| 3 | 无 Token 访问 `/auth/me` | 401 / `40100` |
| 4 | 访问他人 `session_id` | 403 / `40300` |
| 5 | 分类过滤 + 关键词组合 | 结果同时满足两个条件 |
| 6 | 植物详情不存在 | 404 / `40401` |
| 7 | 上传 6MB 图片 | 400 / `40000` |
| 8 | 纯文本对话（无 session_id） | 自动创建会话并返回 `session_id` |
| 9 | 图文混合对话 | 返回 `identification` 事件与鉴定结果 |
| 10 | 咨询养护问题 | 回答末尾必带 `followup`（环境追问） |
| 11 | 推荐类问题 | `references` 带 ≥1 个植物卡片 |
| 12 | 上传模糊病叶图 | `diagnosis_type=unknown`，仍返回 200 |
| 13 | 模型超时 | SSE 收到 `error` 事件，消息标记 `is_error=1` |
| 14 | 历史消息翻页 | `has_more` / `next_before_id` 正确 |
