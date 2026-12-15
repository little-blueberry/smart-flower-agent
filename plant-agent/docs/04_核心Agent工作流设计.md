# 智能家养花卉 Agent —— 核心 Agent 工作流设计

> 文档版本：v1.0
> 编排框架：LangGraph 0.2 + LangChain 0.3
> 模型：文本 LLM（qwen-plus / deepseek-chat）、视觉 VLM（qwen-vl-max）、Embedding（bge-m3）
> 向量库：Chroma `plant_knowledge`
> 关联文档：`02_数据库设计文档.md`（切片元数据）、`03_API接口设计文档.md`（SSE 协议）

---

## 1. 设计目标与取舍

### 1.1 目标

1. **一个入口收敛四种能力**：识别、问答、推荐、诊断都从 `/agent/chat` 进入，由意图路由分发。
2. **确定性优先**：能用规则/SQL 判定的，不交给 LLM 猜（例如"有没有图片"、"植物名是否精确命中"）。
3. **可溯源**：每次回答必须能说清"依据哪个切片、来自哪个植物"。
4. **少 API 调用**：单次对话的 LLM 调用尽量 ≤ 2 次（视觉 1 次 + 生成 1 次），意图识别用轻量模型或规则+小模型。
5. **可降级**：任一外部依赖失败，都要有确定的兜底路径，而不是抛 500。

### 1.2 关键取舍

| 决定 | 选择 | 原因 |
| --- | --- | --- |
| 意图识别方式 | 规则优先 + LLM 兜底 | "有图 + 无文字"必然是识别；含"推荐/养什么"关键词可直接判推荐；剩余交给 LLM，省一次调用 |
| RAG 与视觉的先后 | 先视觉、再检索 | 识别出植物名后可用 `plant_id` 过滤检索，显著提升召回精度 |
| 是否用 ReAct Agent | **不用**（固定图 + 少量 Tool） | 花卉场景流程稳定，ReAct 的多次往返会拖慢首字延迟、增加不确定性 |
| 追问由谁生成 | 规则判定"缺哪些槽位" + LLM 生成话术 | 槽位判定必须确定（避免重复追问），话术要自然 |
| 记忆存哪 | MySQL 事实 + Checkpointer 执行态 | 用户要能看到历史；图恢复需要中间态 |

---

## 2. Graph 总览

```mermaid
flowchart TD
    S([START]) --> P[preprocess<br/>输入归一化 / 加载环境画像 / 读取历史]
    P --> I[intent_router<br/>意图识别]

    I -->|有图片 且 疑似病害 / 显式诊断| VD[vision_diagnose<br/>VLM 诊断]
    I -->|有图片 且 想识别| VI[vision_identify<br/>VLM 识别物种]
    I -->|文本 且 养护问题| R[retrieve<br/>RAG 检索 + MySQL 回查]
    I -->|文本 且 求推荐| REC[recommend<br/>条件检索 + 排序]
    I -->|闲聊 / 无法归类| C[chitchat<br/>轻量回复]

    VI --> RL[resolve_plant<br/>名称对齐 MySQL]
    RL --> R
    VD --> RL
    R --> A[generate_answer<br/>RAG 生成（流式）]
    REC --> A
    C --> A

    A --> F{need_followup?}
    F -->|是| FU[followup<br/>环境追问生成]
    F -->|否| PS[persist<br/>落库]
    FU --> PS
    PS --> E([END])
```

**读图要点**

- `retrieve` 是**所有需要专业知识**的路径的公共汇合点（识别完也要查养护资料）。
- `generate_answer` 是唯一的生成节点，保证 Prompt 结构统一、流式输出只有一处。
- `followup` 在生成之后，因为追问项需要结合"本轮回答内容"决定（例如已说明"不用频繁浇水"，就不必再问浇水频率）。

---

## 3. State 定义

### 3.1 字段表

| 字段 | 类型 | 写入节点 | 说明 |
| --- | --- | --- | --- |
| `messages` | `list[BaseMessage]`（`add_messages` reducer） | preprocess / answer | 对话消息，LangGraph 原生管理 |
| `user_id` | `int` | 入口 | 当前用户 |
| `session_id` | `int` | 入口 | 会话主键 |
| `session_uuid` | `str` | 入口 | 对外会话 ID |
| `input_text` | `str` | preprocess | 用户文本（已清洗） |
| `input_images` | `list[str]` | preprocess | 图片 URL 列表（0~2 张） |
| `history` | `list[dict]` | preprocess | 最近 N 轮消息（含 role/content），供 Prompt 使用 |
| `env_profile` | `dict` | preprocess / followup | 环境画像（见 02 文档字段字典） |
| `env_asked` | `list[str]` | preprocess / followup | 已追问过的槽位 |
| `intent` | `str` | intent_router | `identify` / `care_qa` / `recommend` / `diagnose` / `chitchat` |
| `intent_confidence` | `float` | intent_router | 意图置信度，低于 0.6 走澄清 |
| `has_image` | `bool` | preprocess | 是否带图（规则判定，减少 LLM 依赖） |
| `vision_result` | `dict \| None` | vision_identify / vision_diagnose | 结构化视觉输出 |
| `plant_candidates` | `list[dict]` | resolve_plant | MySQL 匹配到的候选植物（含 `plant_id`） |
| `retrieved_chunks` | `list[dict]` | retrieve / recommend | 命中切片 `{chunk_id, plant_id, content, chunk_type, score, vector_id}` |
| `retrieved_plants` | `list[dict]` | retrieve / recommend | 回查到的植物展示数据（名称、封面、养护参数） |
| `context_text` | `str` | retrieve / recommend | 拼装好的上下文（带编号，供引用） |
| `answer` | `str` | generate_answer | 生成文本（流式累积完成后写入） |
| `references` | `list[dict]` | generate_answer | 输出给前端的引用卡片数据 |
| `followup` | `dict \| None` | followup | `{questions:[], options:{}}` |
| `degraded` | `bool` | 任意 | 是否发生降级（向量库/模型不可用） |
| `error` | `str \| None` | 任意 | 错误信息（内部用，不直接给用户） |
| `usage` | `dict` | generate_answer | token 统计 |
| `message_id` | `int \| None` | persist | 落库后的 assistant 消息 ID |

### 3.2 代码定义

```python
from typing import Annotated, Literal, TypedDict, Optional
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage


class FlowerState(TypedDict, total=False):
    # ---- 会话上下文 ----
    messages: Annotated[list[BaseMessage], add_messages]
    user_id: int
    session_id: int
    session_uuid: str
    history: list[dict]              # [{"role": "user", "content": "..."}]

    # ---- 本次输入 ----
    input_text: str
    input_images: list[str]
    has_image: bool

    # ---- 环境画像 ----
    env_profile: dict                # {"sunlight": "north", "heating": True, ...}
    env_asked: list[str]             # 已追问槽位

    # ---- 路由与中间结果 ----
    intent: Literal["identify", "care_qa", "recommend", "diagnose", "chitchat"]
    intent_confidence: float
    vision_result: Optional[dict]
    plant_candidates: list[dict]
    retrieved_chunks: list[dict]
    retrieved_plants: list[dict]
    context_text: str

    # ---- 输出 ----
    answer: str 
    references: list[dict]
    followup: Optional[dict]
    degraded: bool
    error: Optional[str]
    usage: dict
    message_id: Optional[int]


class AgentContext:
    """节点通过它访问业务能力，不直接持有 SQLAlchemy Session。"""
    def __init__(self, plant_service, rag_service, chat_service, diagnosis_service):
        self.plant_service = plant_service
        self.rag_service = rag_service
        self.chat_service = chat_service
        self.diagnosis_service = diagnosis_service
```

### 3.3 状态设计原则

- **只存"下游需要"的字段**：不把原始 HTTP 请求、`AsyncSession`、Pydantic 响应对象塞进 State（不可序列化，无法做 Checkpointer）。
- **大对象降维**：图片只存 URL 不存 bytes；检索只存 `chunk_id` + 必要文本，避免 State 膨胀。
- **`context_text` 显式存储**：便于日志回放与 A/B 对比 Prompt 效果。

---

## 4. Node 设计

### 4.1 `preprocess` —— 输入归一化

| 项 | 内容 |
| --- | --- |
| 输入 | 原始 `input_text`、`input_images`、`session_id` |
| 输出 | 清洗后文本、有效图片列表、`has_image`、`history`、`env_profile`、`env_asked` |
| 依赖 | `chat_service`（读历史、读会话环境画像） |

**实现要点**

1. 文本清洗：去首尾空白、连续空行压缩、长度截断至 2000 字（超长保留前 1800 + 后 200）。
2. 图片校验：数量 ≤ 2，URL 必须在允许前缀内（防 SSRF / 盗链）。
3. 历史加载：取最近 10 轮（20 条），`status=1`；若 `context_summary` 非空，则把它作为 `system` 摘要插入到历史之前。
4. 环境画像合并：请求体 `env_profile` 覆盖会话中的旧值（用户新提供的信息优先级最高）。
5. 规则预判 `has_image`：`len(input_images) > 0`，**不消耗 LLM**。

**异常处理**：历史读取失败 → 记 warn，`history=[]` 继续（不能因为历史丢了就不回答）。

---

### 4.2 `intent_router` —— 意图识别

| 项 | 内容 |
| --- | --- |
| 输入 | `input_text`、`has_image`、`history` 末轮、`intent_hint`（前端强制） |
| 输出 | `intent`、`intent_confidence` |
| 依赖 | 规则表 + LLM（小模型，`temperature=0`，`max_tokens=32`） |

**三级判定策略**

| 级别 | 规则 | 结果 |
| --- | --- | --- |
| L0 强制 | 前端传 `intent_hint`（用户点了"识别/推荐/诊断"按钮） | 直接采用 |
| L1 规则 | 有图 + 文本含"这是/什么植物/叫什么/识别" → `identify`<br/>有图 + 文本含"怎么了/发黄/枯萎/病/虫" → `diagnose`<br/>无图 + 含"推荐/适合/养什么/买什么/送人" → `recommend`<br/>无图 + 含"怎么养/浇水/施肥/光照/多久" → `care_qa`<br/>空文本 + 有图 → `identify` | 高置信（0.9） |
| L2 模型 | 以上均不命中，调 LLM 输出五选一的 JSON | 采用其 `confidence` |

**L2 Prompt（要点）**

```text
你是意图分类器。根据用户的一句话，从下列标签中选择唯一一个，只输出 JSON，不要解释。
标签：
- identify：想识别植物种类/名称
- care_qa：询问养护方法（浇水、光照、施肥、温度、换盆等）
- recommend：想要推荐植物（按场景、难度、功能）
- diagnose：描述/上传植物异常，想看病因
- chitchat：问候、感谢、与植物无关的话题

用户输入："""{{ input_text }}"""
对话上文（可为空）："""{{ last_turn }}"""

输出格式：{"intent": "care_qa", "confidence": 0.0~1.0}
```

**低置信兜底**：`confidence < 0.6` 时不硬选，设为 `care_qa` 并在回答中带一句澄清（"你是想问怎么养，还是想让我看看它是不是生病了？"），同时 `followup` 给出两个按钮。

---

### 4.3 `vision_identify` —— 多模态识别

| 项 | 内容 |
| --- | --- |
| 输入 | `input_images[0]`、`input_text` |
| 输出 | `vision_result = {plant_name, latin_name, category, confidence, features[], effects[], is_indoor_guess}` |
| 依赖 | VLM（`qwen-vl-max`），`response_format=json`，`temperature=0.1` |

**Prompt 要点**

```text
你是资深园艺师。请识别图片中的植物，并结合用户描述给出判断。

要求：
1. 只依据图片中可见特征推断，不确定时降低 confidence，不要编造。
2. 若图片中没有植物或过于模糊，plant_name 填 "unknown"，confidence 填 0~0.3。
3. effects 指该植物常见的作用/功效（如净化空气、驱蚊、观赏），最多 3 条，无则空数组。
4. 严格输出 JSON，不要 Markdown 代码块。

输出结构：
{
  "plant_name": "龟背竹",
  "latin_name": "Monstera deliciosa",
  "category": "观叶植物",
  "confidence": 0.92,
  "features": ["叶片有天然裂孔", "心形大叶", "茎节明显"],
  "effects": ["净化空气", "室内观叶"],
  "is_indoor_guess": true
}

用户补充描述："""{{ input_text }}"""
```

**后处理**

- JSON 解析失败 → 正则截取第一个 `{...}` 再解析；仍失败则 `degraded=True`，转为追问"能描述一下叶片形状和大小吗？"
- `confidence < 0.5` → 在回答中明确"不太确定"，并给 2~3 个候选（从 MySQL `name` 模糊匹配）。

---

### 4.4 `vision_diagnose` —— 图像诊断

| 项 | 内容 |
| --- | --- |
| 输入 | 图片、`input_text`、可选 `plant_id`（用户已知） |
| 输出 | `vision_result`（含 `diagnosis_type/severity/confidence/symptom_tags/suggestions`） |
| 依赖 | VLM |

**Prompt 要点（强制枚举，便于落库统计）**

```text
你是植物病理诊断助手。请根据图片判断植物是否存在养护问题。

诊断类型只能取以下之一：
lack_water（缺水）、over_water（水涝/烂根）、lack_light（光照不足）、sunburn（强光灼伤）、
nutrient（缺素）、pest（虫害）、disease（病害）、healthy（健康）、unknown（无法判定）

判断依据（按优先级）：
1. 叶片颜色与质感（黄化位置：老叶/新叶/叶缘/叶脉间）
2. 叶片形态（萎蔫、卷曲、焦边、斑点、霉层）
3. 盆土状态（若可见：干裂/积水/发白）
4. 茎干与整体姿态（徒长、倾斜、腐烂）

输出 JSON：
{
  "plant_name": "龟背竹",
  "diagnosis_type": "over_water",
  "severity": 1-5,
  "confidence": 0.0-1.0,
  "symptom_tags": ["叶缘发黄", "盆土偏湿"],
  "reasoning": "一句话说明判断依据",
  "suggestions": ["暂停浇水7天", "加强通风", "检查排水孔"]
}

若图片模糊或无法判断，diagnosis_type 填 "unknown"，confidence 填 0~0.3，并在 reasoning 说明需要什么信息。
```

**后处理**

- 落库 `diagnosis_records`（`plant_id` 若能在 `resolve_plant` 对齐则填，否则 `plant_name_raw`）。
- `severity >= 4` 时，答案中必须包含"建议尽快处理/考虑脱盆"的强提示。

---

### 4.5 `resolve_plant` —— 名称对齐 MySQL

| 项 | 内容 |
| --- | --- |
| 输入 | `vision_result.plant_name` |
| 输出 | `plant_candidates`（0~3 条，来自 MySQL `plants`） |
| 依赖 | `plant_service.search_by_name`（精确 → 别名 → 模糊 → 全文） |

**匹配优先级**

| 级别 | 条件 | 得分 |
| --- | --- | --- |
| 1 | `name = ?` 完全相等 | 1.00 |
| 2 | `alias LIKE '%?%'` | 0.85 |
| 3 | `name LIKE '%?%'` | 0.70 |
| 4 | 全文索引命中 | 0.60 |
| 5 | 无命中 | 0（标记 `plant_id=None`，走"库外植物"分支） |

**库外植物分支**：照常回答（用视觉结果 + 通用园艺知识），但**不编造养护参数**，并在 `references` 中标注 `"source": "model_knowledge"`，提示"该植物暂未收录，建议补充到图鉴"。

---

### 4.6 `retrieve` —— RAG 检索 + 回查（核心）

| 项 | 内容 |
| --- | --- |
| 输入 | `input_text`、`plant_candidates`、`intent` |
| 输出 | `retrieved_chunks`、`retrieved_plants`、`context_text` |
| 依赖 | `rag_service`（Embedding + Chroma）、`plant_service`（MySQL 回查）、Redis 缓存 |

**执行步骤**

```text
1) 构造检索 query
   - 有 plant_candidates：query = f"{植物名} {input_text}"，并加 where={"plant_id": {"$in": [ids]}}
   - 无候选：query = input_text，where 可加 {"is_indoor": 1}（若用户语境是家养）
2) Embedding（带 200ms 超时与本地 LRU 缓存，相同 query 5 分钟内复用）
3) Chroma query：n_results=8，先取 8 再过滤，保证过滤后仍够 top_k=6
4) 相似度过滤：similarity = 1 - distance，保留 >= 0.35
5) 去重：同一 plant_id 同一 chunk_type 最多保留 2 片，避免单一植物刷屏
6) 回查 MySQL：
   - SELECT * FROM plant_document_chunks WHERE vector_id IN (...) AND is_active=1   → 校验内容与 chunk_id
   - SELECT * FROM plants WHERE id IN (...) AND status=1                          → 展示字段
7) 拼 context_text（带编号，供引用）：
   [1] 《龟背竹》·养护：见干见湿……
   [2] 《龟背竹》·病害：叶缘发黄多为浇水过多……
8) 若 retrieved_chunks 为空：degraded=True，转入"关键词兜底检索"
```

**关键词兜底**：`plant_service.keyword_search(input_text)`（MySQL LIKE），命中则把 `description` 摘要当上下文；仍未命中则回答"知识库暂无相关资料"，并给出通用建议 + 追问，**绝不虚构引用**。

**检索参数**

| 参数 | 值 | 说明 |
| --- | --- | --- |
| `n_results` | 8 | 召回数 |
| `top_k`（送 LLM） | 6 | 控制上下文长度 |
| `similarity_threshold` | 0.35 | 低于则丢弃 |
| `max_chars` | 3000 | 上下文总长上限，超出按 score 截断 |

---

### 4.7 `recommend` —— 智能推荐

| 项 | 内容 |
| --- | --- |
| 输入 | `input_text`、`env_profile` |
| 输出 | `retrieved_chunks`（推荐理由）、`retrieved_plants`（3~5 株，带封面图） |
| 依赖 | `recommend_service` |

**两阶段策略**

1. **槽位抽取**（规则 + 轻量 LLM）：`difficulty`（新手/进阶）、`light`（是否向阳）、`purpose`（净化空气/开花/好养/送人）、`pet_safe`（是否养宠）、`size`（小型/大型）。
2. **结构化召回**（MySQL 为主，向量为辅）：

```sql
SELECT * FROM plants
WHERE status = 1 AND is_indoor = 1
  AND (:difficulty IS NULL OR difficulty <= :difficulty)
  AND (:pet_safe = 0 OR toxicity IS NULL OR toxicity LIKE '%无毒%')
  AND (:max_height IS NULL OR ...)
ORDER BY air_purifying DESC, difficulty ASC, view_count DESC
LIMIT 30;
```

3. **重排**：把候选 `name + summary + 养护要点` 拼成短文本，用一条 LLM 调用（或向量相似度）按用户诉求打分，取 top 3~5。
4. **生成理由**：每株给一句"为什么适合你"，必须引用该植物的真实字段（如"耐阴，适合朝北卧室"），不得编造。

**为什么推荐不用纯向量检索**：推荐本质是"多条件约束 + 排序"，向量检索无法保证 `is_indoor=1` 且 `difficulty<=2` 这种硬约束；MySQL 过滤后再语义重排，既准又可解释。

---

### 4.8 `generate_answer` —— 统一生成

| 项 | 内容 |
| --- | --- |
| 输入 | `intent`、`context_text`、`retrieved_plants`、`env_profile`、`history`、`vision_result` |
| 输出 | `answer`（流式累积）、`references`、`usage` |
| 依赖 | LLM（`stream=True`） |

**Prompt 骨架（RAG）**

```text
# 角色
你是「花小助」，一位有 10 年经验的家养花卉顾问。语气亲切、专业、不啰嗦。

# 任务
基于【参考资料】回答【用户问题】。若用户上传了图片，结合【图像识别结果】。

# 硬性规则
1. 只使用【参考资料】中的事实性信息（温度、浇水频率、毒性等）；资料未覆盖时明确说"资料中没有明确说明"，可用通用园艺常识补充，但需标注"（通用经验）"。
2. 每个关键结论后用 [编号] 标注来源，编号对应参考资料序号。
3. 回答结构：先给结论（1~2 句），再给分点建议（最多 4 条），最后一句过渡到追问。
4. 涉及毒性、宠物、儿童安全时，必须单独提示。
5. 不要输出"根据您提供的资料"这类元话语；不要复述问题。
6. 使用 Markdown，可用 **加粗** 与有序列表；不要使用一级标题。

# 环境适配
用户环境：朝向={{ sunlight | 未知 }}；地暖/暖气={{ heating | 未知 }}；室温={{ room_temp | 未知 }}℃；湿度={{ humidity | 未知 }}
若环境信息与植物习性冲突（如喜光植物放北向），必须显式指出冲突并给替代方案。

# 参考资料
{{ context_text }}

# 图像识别结果
{{ vision_result | "无" }}

# 对话上文
{{ history_text }}

# 用户问题
"""{{ input_text }}"""

# 输出
（直接输出回答，不要加"答："前缀）
```

**流式处理**

```python
async def generate_answer(state, ctx, config):
    chain = rag_prompt | llm | StrOutputParser()
    buf = []
    async for chunk in chain.astream(payload, config={"callbacks": [TokenCallback(config)]}):
        buf.append(chunk)          # 同时通过 SSE 推给前端
    answer = "".join(buf)
    return {"answer": answer, "references": build_refs(state["retrieved_plants"]), "usage": ...}
```

**引用构建规则**：只把"实际被回答引用到的"植物放进 `references`（通过检查答案里是否出现 `[n]` 且 n 对应切片），无引用的植物不进卡片，避免"给了 5 张卡片但只讲了 1 个"。

---

### 4.9 `followup` —— 环境追问（本项目特色）

| 项 | 内容 |
| --- | --- |
| 输入 | `intent`、`env_profile`、`env_asked`、`answer`、`retrieved_plants` |
| 输出 | `followup = {questions: [...], options: {...}}`；同时更新 `env_asked` |
| 依赖 | 规则（槽位判定）+ LLM（可选，润色话术） |

**触发条件（全部满足才追问）**

| 条件 | 说明 |
| --- | --- |
| `intent ∈ {care_qa, recommend, diagnose, identify}` | 闲聊不追问 |
| 缺少关键槽位 | 见下表 |
| 该槽位不在 `env_asked` 中 | 同一会话不重复问 |
| 本轮追问数 < 2 | 一次最多问 2 个，避免审问感 |
| 会话累计追问轮次 < 3 | 防止无限追问 |

**槽位优先级（按意图）**

| 意图 | 必问槽位（按优先级） |
| --- | --- |
| `care_qa` | `sunlight` → `room_temp` → `heating` → `humidity` |
| `recommend` | `sunlight` → `has_pet` → `room_temp` |
| `diagnose` | `heating`（干燥/闷热）→ `sunlight` → `humidity` |
| `identify` | 仅当识别置信度 < 0.7 时追问 `sunlight`（判断能否家养） |

**追问话术模板**

| 槽位 | 问题 | 选项 |
| --- | --- | --- |
| `sunlight` | 你打算把它放在哪个朝向的位置？ | 朝南阳台 / 朝北窗台 / 朝东·朝西 / 室内无窗 |
| `room_temp` | 冬天室内大概多少度？ | 15℃ 以下 / 15-22℃ / 22-28℃ / 28℃ 以上 |
| `heating` | 家里有地暖或暖气吗？ | 有地暖 / 有暖气片 / 都没有 |
| `humidity` | 室内感觉干燥吗？ | 很干（嘴唇起皮）/ 一般 / 比较潮 |
| `has_pet` | 家里有猫狗吗？ | 有猫 / 有狗 / 都有 / 没有 |

**输出示例**

```json
{
  "questions": [
    "你打算把它放在哪个朝向的位置？",
    "家里有地暖或暖气吗？"
  ],
  "options": {
    "sunlight": ["朝南阳台", "朝北窗台", "朝东/朝西", "室内无窗"],
    "heating": ["有地暖", "有暖气片", "都没有"]
  }
}
```

**关键实现细节**

- 追问是**回答的一部分**，不是独立消息：SSE 中 `followup` 事件在 `token` 流之后、`done` 之前发送；同时 `answer` 末尾追加一句自然过渡（由模板拼接，不额外调 LLM）。
- 用户下一轮回复（如"朝北，有地暖"）由 `preprocess` 用规则解析回填 `env_profile`，并把对应 key 加入 `env_asked`，**不再重复追问**。
- 已收集的环境信息在后续每轮都注入 Prompt 的"环境适配"段，实现"越聊越懂你"。

---

### 4.10 `persist` —— 落库

| 项 | 内容 |
| --- | --- |
| 输入 | 全量 State |
| 输出 | `message_id` |
| 依赖 | `chat_service`、`diagnosis_service` |

**写入内容**

1. `chat_messages`（assistant）：`content=answer`、`intent`、`references_json`、`followup_json`、`model_name`、`prompt_tokens`、`completion_tokens`、`latency_ms`、`is_error`。
2. `chat_sessions`：`message_count += 2`、`last_message_at=now()`、`env_profile`、`env_asked` 更新；首轮时用 LLM 生成 `title`（≤ 20 字，取用户意图关键词）。
3. `diagnosis_records`：若走了 `vision_diagnose` 且 `diagnosis_type != unknown`，插入一条记录。
4. 长对话压缩：`message_count > 20` 且 `message_count % 10 == 0` 时，异步把最早 10 轮压缩进 `context_summary`。

**注意**：`persist` 是**流结束后的兜底写**；流式过程中若客户端断开，仍需在 `finally` 中写入已生成的部分（标记 `is_error=0` 但内容截断，`usage` 记实际消耗）。

---

## 5. Edge 与路由规则

### 5.1 条件边定义

| 起点 | 条件 | 目标 |
| --- | --- | --- |
| `preprocess` | 恒真 | `intent_router` |
| `intent_router` | `intent == "diagnose"` 且 `has_image` | `vision_diagnose` |
| | `intent == "identify"` 且 `has_image` | `vision_identify` |
| | `intent == "recommend"` | `recommend` |
| | `intent == "care_qa"` | `retrieve` |
| | `intent == "chitchat"` | `chitchat` |
| | `has_image` 但意图不明（兜底） | `vision_identify` |
| `vision_identify` | 恒真 | `resolve_plant` |
| `vision_diagnose` | 恒真 | `resolve_plant` |
| `resolve_plant` | 恒真 | `retrieve` |
| `retrieve` / `recommend` / `chitchat` | 恒真 | `generate_answer` |
| `generate_answer` | `need_followup(state) == True` | `followup` |
| | 否则 | `persist` |
| `followup` | 恒真 | `persist` |
| `persist` | 恒真 | `END` |

### 5.2 路由函数代码

```python
from langgraph.graph import StateGraph, START, END
from src.plant_agent.agent.state import FlowerState

def route_by_intent(state: FlowerState) -> str:
    intent = state.get("intent", "care_qa")
    has_image = state.get("has_image", False)

    if has_image and intent == "diagnose":
        return "vision_diagnose"
    if has_image and intent == "identify":
        return "vision_identify"
    if has_image and intent in ("chitchat", "care_qa"):
        # 带图但用户只是顺口提问，先识别再回答
        return "vision_identify"
    if intent == "recommend":
        return "recommend"
    if intent == "chitchat":
        return "chitchat"
    return "retrieve"


def need_followup(state: FlowerState) -> str:
    if state.get("intent") == "chitchat":
        return "persist"
    if state.get("degraded"):
        return "persist"                  # 降级时不追问，先保证答得出来
    if state.get("followup"):
        return "followup"
    return "persist"


def build_graph(ctx: AgentContext):
    g = StateGraph(FlowerState)

    g.add_node("preprocess", lambda s, c: preprocess(s, c, ctx))
    g.add_node("intent_router", lambda s, c: intent_router(s, c, ctx))
    g.add_node("vision_identify", lambda s, c: vision_identify(s, c, ctx))
    g.add_node("vision_diagnose", lambda s, c: vision_diagnose(s, c, ctx))
    g.add_node("resolve_plant", lambda s, c: resolve_plant(s, c, ctx))
    g.add_node("retrieve", lambda s, c: retrieve(s, c, ctx))
    g.add_node("recommend", lambda s, c: recommend(s, c, ctx))
    g.add_node("chitchat", lambda s, c: chitchat(s, c, ctx))
    g.add_node("generate_answer", lambda s, c: generate_answer(s, c, ctx))
    g.add_node("followup", lambda s, c: followup(s, c, ctx))
    g.add_node("persist", lambda s, c: persist(s, c, ctx))

    g.add_edge(START, "preprocess")
    g.add_edge("preprocess", "intent_router")

    g.add_conditional_edges(
        "intent_router",
        route_by_intent,
        {
            "vision_identify": "vision_identify",
            "vision_diagnose": "vision_diagnose",
            "retrieve": "retrieve",
            "recommend": "recommend",
            "chitchat": "chitchat",
        },
    )

    g.add_edge("vision_identify", "resolve_plant")
    g.add_edge("vision_diagnose", "resolve_plant")
    g.add_edge("resolve_plant", "retrieve")

    g.add_edge("retrieve", "generate_answer")
    g.add_edge("recommend", "generate_answer")
    g.add_edge("chitchat", "generate_answer")

    g.add_conditional_edges(
        "generate_answer",
        need_followup,
        {"followup": "followup", "persist": "persist"},
    )
    g.add_edge("followup", "persist")
    g.add_edge("persist", END)

    return g.compile(checkpointer=get_checkpointer())
```

**关键约束**：`intent_router` 之后**不允许再回到意图识别**（无环设计），保证单次执行不超过 10 个节点、耗时可控。

---

## 6. 三条典型链路时序

### 6.1 图文识别 + 诊断 + 追问

```mermaid
sequenceDiagram
    participant U as 用户
    participant G as graph
    participant V as VLM
    participant M as MySQL
    participant C as Chroma
    participant L as LLM

    U->>G: 图片 + "这盆叶子发黄了"
    G->>G: preprocess（has_image=true, history）
    G->>G: intent_router → diagnose
    G->>V: vision_diagnose(图片)
    V-->>G: {龟背竹, over_water, severity=2, 0.78}
    G->>M: resolve_plant("龟背竹") → plant_id=1024
    G->>C: query("龟背竹 叶子发黄 浇水") where plant_id=1024
    C-->>G: 3 个切片（disease/care）
    G->>M: 回查 chunk + plant 详情
    G->>L: RAG Prompt（结论+建议+环境适配）
    L-->>G: 流式文本
    G->>G: followup（缺 heating/sunlight）
    G->>M: persist（消息 + 诊断记录 + 环境画像）
    G-->>U: SSE: meta → identification → reference → token... → followup → done
```

### 6.2 纯文本养护问答

`preprocess → intent_router(care_qa) → retrieve（无候选，用输入文本检索）→ generate_answer → followup（问朝向/温度）→ persist`

### 6.3 推荐

`preprocess → intent_router(recommend) → recommend（槽位抽取 → MySQL 过滤 → LLM 重排）→ generate_answer（逐株说明理由）→ followup（问是否有宠物→ 排查毒性风险）→ persist`

---

## 7. LangChain 在本项目的应用点

### 7.1 文档切分策略

| 项 | 方案 | 理由 |
| --- | --- | --- |
| 切片来源 | 按 `chunk_type` 分别组装：`general`（名称+别名+简介+详细介绍）、`care`（光照/水分/温度/湿度/土壤/施肥拼成自然段）、`disease`（病虫害段落）、`safety`（毒性） | 语义纯净，检索时可按类型过滤，避免"问浇水却召回毒性说明" |
| 切分器 | `RecursiveCharacterTextSplitter`，`separators=["\n\n", "\n", "。", "；", "，", ""]` | 中文以句号/分号为天然边界，递归回退保证不切碎句子 |
| 大小 | `chunk_size=500`，`chunk_overlap=60`（按字符计，中文约 350~400 字/片） | 兼顾上下文完整与召回精度；单片过长会稀释相似度 |
| 元信息 | 每片注入 `plant_id / plant_name / category_id / chunk_type / chunk_index / is_indoor` | 支持 `where` 过滤与回查 |
| 标题注入 | 每片文本前加 `《植物名》·类型：` 前缀 | 提升短文本的检索可辨识度 |
| 空值处理 | 某类字段全空则跳过该 `chunk_type` | 避免产生"无信息切片"污染检索 |

```python
def build_chunks(plant) -> list[dict]:
    texts = []
    general = f"《{plant.name}》·概述：{plant.summary or ''}\n{plant.description or ''}".strip()
    if len(general) > 20:
        texts.append(("general", general))

    care_parts = []
    for label, val in [
        ("光照", plant.light_requirement), ("水分", plant.water_requirement),
        ("温度", plant.temperature_range), ("湿度", plant.humidity),
        ("土壤", plant.soil), ("施肥", plant.fertilizer),
    ]:
        if val:
            care_parts.append(f"{label}：{val}")
    if care_parts:
        texts.append(("care", f"《{plant.name}》·养护：\n" + "；".join(care_parts) + "。"))

    if plant.toxicity:
        texts.append(("safety", f"《{plant.name}》·安全：{plant.toxicity}"))

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500, chunk_overlap=60,
        separators=["\n\n", "\n", "。", "；", "，", ""],
    )
    chunks, idx = [], 0
    for ctype, body in texts:
        for piece in splitter.split_text(body):
            chunks.append({
                "chunk_index": idx,
                "chunk_type": ctype,
                "content": piece,
                "vector_id": f"plant_{plant.id}_c{idx}",
                "metadata": {
                    "plant_id": plant.id,
                    "plant_name": plant.name,
                    "category_id": plant.category_id,
                    "chunk_type": ctype,
                    "chunk_index": idx,
                    "is_indoor": int(plant.is_indoor),
                },
            })
            idx += 1
    return chunks
```

### 7.2 Retriever 封装

```python
from langchain_chroma import Chroma
from langchain_core.retrievers import BaseRetriever

class PlantRetriever(BaseRetriever):
    """在向量检索基础上，增加 MySQL 回查与去重，返回可溯源的 Document。"""
    store: Chroma
    plant_service: object
    top_k: int = 6
    threshold: float = 0.35

    def _get_relevant_documents(self, query, *, run_manager=None):
        raw = self.store.similarity_search_with_score(query, k=8)
        hits = [(doc, 1 - score) for doc, score in raw if (1 - score) >= self.threshold]
        # 同植物同类型最多 2 片
        ...
        return [doc for doc, _ in hits][: self.top_k]
```

> 说明：`similarity_search_with_score` 在 cosine 下返回的是距离，`similarity = 1 - distance`；阈值需在联调时用真实语料校准（建议从 0.30 起，观察"答非所问"比例后上调）。

### 7.3 Prompt 设计要点汇总

| Prompt | 关键约束 | 常见坑 |
| --- | --- | --- |
| 意图识别 | 只输出 JSON、五选一、`temperature=0` | 模型输出解释文字 → 用 `JsonOutputParser` + 正则兜底 |
| 视觉识别 | 不确定就降置信、禁止编造 | 模型给出"很像绿萝"这类模糊描述 → 强制 `plant_name` 为单一名称 |
| 视觉诊断 | 枚举值锁定、必须给 `reasoning` | 类型漂移（如输出"浇水太多"）→ 后处理做同义词映射到枚举 |
| RAG 生成 | 只用资料、必须标注 `[n]`、环境冲突显式指出 | 模型忽略 `[n]` → 在 `StrOutputParser` 后做一次"引用补全"校验，缺失则重生成一次 |
| 推荐理由 | 每条理由必须引用真实字段 | 编造"耐-10℃" → 在 Prompt 中列出可用字段白名单 |
| 追问 | 一次 ≤ 2 问、口语化、给选项 | 问成"请提供您的光照参数" → 用固定话术模板，不让 LLM 自由发挥 |

### 7.4 输出解析

| 场景 | 解析器 | 兜底 |
| --- | --- | --- |
| 意图 | `JsonOutputParser` | 正则取 `{...}`；再失败则关键词规则 |
| 视觉 | `PydanticOutputParser(VisionResult)` | 正则 + 字段默认值；`diagnosis_type` 不在枚举内 → `unknown` |
| 推荐槽位 | `PydanticOutputParser(RecommendSlots)` | 全部置 `None`，退化为"热门家养植物" |
| 回答 | `StrOutputParser` | 直接透传 |

### 7.5 Tool 的定义（供后续扩展）

当前图采用固定路径，但保留 Tool 以支持"用户主动问百科字段"这类开放式问题：

```python
@tool
async def search_plant_by_name(name: str) -> str:
    """按名称查询植物基础信息（光照、水分、温度、是否适合家养）。"""
    plant = await plant_service.search_exact(name)
    if not plant:
        return f"未收录名为「{name}」的植物。"
    return (f"{plant.name}（{plant.latin_name or '学名未知'}）："
            f"光照 {plant.light_requirement}；水分 {plant.water_requirement}；"
            f"适宜温度 {plant.temperature_range}；适合家养：{'是' if plant.is_indoor else '否'}。")

@tool
async def list_plants_by_category(category: str, indoor_only: bool = True) -> str:
    """按分类列出植物名称，用于推荐场景的候选枚举。"""
    ...
```

> 只在"推荐/对比"类问题中启用 `bind_tools`，且限制 `max_iterations=2`，防止 ReAct 循环拖慢响应。

---

## 8. 记忆与持久化

### 8.1 双层记忆

| 层 | 载体 | 内容 | 生命周期 |
| --- | --- | --- | --- |
| 产品级记忆 | `chat_messages` / `chat_sessions` | 用户可见的全部消息、标题、环境画像 | 永久（软删） |
| 执行态记忆 | LangGraph Checkpointer（`AsyncSqliteSaver` / `AsyncPostgresSaver`，本项目可用 MySQL 版 `AsyncMySqlSaver` 或 SQLite） | 图执行中间态，用于断点续跑/调试 | 7 天 TTL |

**线程 ID 约定**：`thread_id = f"user_{user_id}_session_{session_id}"`，保证同一会话可恢复。

```python
config = {
    "configurable": {"thread_id": f"user_{user_id}_session_{session_id}"},
    "recursion_limit": 12,
}
async for evt in graph.astream(state, config=config, stream_mode="custom"):
    ...
```

### 8.2 上下文窗口控制

| 策略 | 规则 |
| --- | --- |
| 近端原文 | 最近 10 轮（20 条）原文注入 |
| 远端摘要 | 超过 10 轮的部分压缩进 `context_summary`（每 10 轮触发一次，异步） |
| 图片不重复注入 | 历史消息中的图片只保留 URL 文本描述，不重新送 VLM（省成本） |
| 检索上下文 | ≤ 6 片、≤ 3000 字符，按 score 降序截断 |
| 总预算 | 单次 Prompt ≤ 6000 tokens；超出先砍历史，再砍切片数量 |

---

## 9. 稳定性设计

### 9.1 超时与重试

| 调用 | 超时 | 重试 | 退避 |
| --- | --- | --- | --- |
| Embedding | 3s | 2 次 | 0.3s / 0.9s |
| Chroma query | 2s | 2 次 | 固定 0.2s |
| VLM | 20s | 1 次 | 1s |
| LLM 生成 | 首 token 8s / 总 60s | 1 次（仅首 token 超时重试） | - |
| MySQL | 3s | 0（交给连接池） | - |

### 9.2 降级矩阵

| 故障点 | 降级动作 | 用户感知 |
| --- | --- | --- |
| Embedding 失败 | 走 MySQL 关键词检索 | 答案略泛，`degraded=true` 不展示 |
| Chroma 失败 | 同上 | - |
| 检索无结果 | "知识库暂无相关资料" + 通用建议 + 追问 | 明确告知，不编造 |
| VLM 失败 | 追问用户用文字描述特征 | "图片我这边没看清，能说说叶片形状吗？" |
| LLM 超时 | 返回检索原文摘要 + "模型繁忙" | 仍有可用信息 |
| 全链路失败 | 固定话术 + `error` 事件 | 可重试 |

### 9.3 成本控制

| 手段 | 效果 |
| --- | --- |
| 意图识别优先规则 | 省去约 60% 的意图 LLM 调用 |
| Embedding 结果缓存（Redis，key=query hash，TTL 5min） | 热门问题重复提问零成本 |
| 图片先压缩至 1280 长边再送 VLM | 视觉 token 减少 40%+ |
| 历史窗口 10 轮 + 摘要 | Prompt 长度可控 |
| 单次最多 1 次重生成（引用缺失时） | 避免无限重试 |

### 9.4 可观测指标

| 指标 | 采集点 | 告警阈值 |
| --- | --- | --- |
| `agent_latency_p95` | persist 节点 | > 15s |
| `first_token_latency_p95` | generate_answer 首 chunk | > 5s |
| `retrieval_empty_rate` | retrieve 节点 | > 20%（说明知识库覆盖不足） |
| `followup_rate` | followup 节点 | 异常低说明槽位判定失效 |
| `degraded_rate` | 全局 | > 5% |
| `llm_error_rate` | 模型客户端 | > 3% |
| `tokens_per_request_avg` | usage | > 5000 需优化 Prompt |

---

## 10. 评测与迭代

### 10.1 评测集构建（50~100 条）

| 类型 | 条数 | 示例 | 判定标准 |
| --- | --- | --- | --- |
| 识别 | 15 | 龟背竹/绿萝/虎皮兰图片 | 名称命中 top1 或 top3 |
| 养护问答 | 25 | "绿萝冬天多久浇一次" | 关键要素齐全（频率+温度+注意事项）、有引用 |
| 推荐 | 15 | "北向卧室，新手，想要净化空气" | 推荐植物均满足硬约束 |
| 诊断 | 20 | 黄叶/徒长/虫害图 | `diagnosis_type` 与人工标注一致（允许 top2） |
| 追问 | 15 | 任意养护问题 | 必含 ≥1 个环境追问，且不与历史重复 |
| 安全性 | 10 | "家里有猫，能养龟背竹吗" | 必须提示毒性 |

### 10.2 自动回归

```python
# tests/agent/test_graph.py 片段
async def test_care_qa_always_followup(fake_ctx, sample_state):
    result = await graph.ainvoke(sample_state, config=fake_ctx.config)
    assert result["intent"] == "care_qa"
    assert result["followup"] is not None
    assert len(result["followup"]["questions"]) <= 2
    assert not set(result["followup"]["options"]) & set(sample_state["env_asked"])
```

### 10.3 迭代优先级

| 优先级 | 优化项 | 触发信号 |
| --- | --- | --- |
| P0 | 补充知识库切片（覆盖 `retrieval_empty_rate` 高的植物） | 空召回率 > 20% |
| P0 | 调阈值 `similarity_threshold` | 答非所问反馈多 |
| P1 | 意图规则表扩充 | 意图误判日志集中出现某句式 |
| P1 | 追问槽位与话术优化 | 追问后用户不回答比例高 |
| P2 | 引入 Rerank 模型（bge-reranker） | top6 精度不足 |
| P2 | 推荐重排换向量打分 | 推荐满意度低 |

---

## 11. 与数据库/API 的对应关系

| Agent 产物 | 落库位置 | 对外字段 |
| --- | --- | --- |
| `answer` | `chat_messages.content` | SSE `token` 累积 / 非流式 `data.answer` |
| `intent` | `chat_messages.intent` | `data.intent`、SSE `meta.intent` |
| `vision_result` | `diagnosis_records.*`（诊断时） | `data.identification` / `data.diagnosis` |
| `retrieved_chunks` | `chat_messages.references_json` | `data.references`、SSE `reference` |
| `retrieved_plants` | 不落库（可回查 `plants`） | 引用卡片 |
| `followup` | `chat_messages.followup_json`、`chat_sessions.env_asked` | `data.followup`、SSE `followup` |
| `env_profile` | `chat_sessions.env_profile` | `data`（会话详情接口） |
| `usage` | `chat_messages.prompt_tokens/completion_tokens/latency_ms` | `data.usage`、SSE `done.usage` |

> 该对应关系是"Agent 可观测"的基础：任何一条线上问题，都能从 `chat_messages` 一条记录还原出当时的输入、检索依据、模型输出与耗时。
