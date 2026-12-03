# 踩坑记录（Notes）

> 记录实际踩过的坑（含症状 + 原因 + 修法），以及后续阶段要提前防的坑。持续追加。

## A. Phase 0 实际踩过并已修复的坑

### A1. `os.environ(...)` 当函数调用
- 症状：`TypeError: 'os._Environ' object is not callable`
- 原因：`os.environ` 是类字典对象，只能 `os.environ["KEY"]` 或 `os.getenv("KEY")`。
- 修法：`os.getenv("DEEPSEEK_API_KEY")`。

### A2. 忘了加载 `.env`（点）
- 症状：`KeyError` / key 为 None，即使 `.env` 里写了值。
- 原因：装了 `python-dotenv` 但从没 `load_dotenv()`；且 `.env` 的值可能还是空。
- 修法：在 `llm.py` **顶部、`client = AsyncOpenAI(...)` 之前** `load_dotenv()`。因为 `client` 是模块级代码，import 那一刻就读 key，晚了来不及。

### A3. `chat()` 返回的是 `content` 字符串，而非消息对象
- 症状：`AttributeError: 'str' object has no attribute 'model_dump'` / `tool_calls`
- 原因：`return choice.message.content` 只给了文本；而 runtime 把它当完整 message 用。
- 修法：`return choice.message`（完整对象），这样 `.content` / `.tool_calls` / `.model_dump()` 都能用。

### A4. 变量名笔误 `message` vs `messages`
- 症状：`NameError: name 'message' is not defined`
- 修法：统一用 `messages`（复数）。

### A5. 类型标注误导：`raw_args: dict`
- 说明：`call.function.arguments` 其实是 **JSON 字符串**，`model_validate_json` 正好吃字符串。
- 修法：标注写 `raw_args: str`（不改也能跑，但会误导判断）。

### A6. `base_url` 传错位置（DeepSeek 报错的核心）
- 症状：`TypeError: create() got an unexpected keyword argument 'base_url'`
- 原因：`base_url` 是 **client 级配置**（连哪个服务商），不是 `create()` 的参数。
- 修法：放到 `AsyncOpenAI(api_key=..., base_url="https://api.deepseek.com")`。
- 类比：`AsyncOpenAI(...)` ≈ `axios.create({ baseURL })`；`create()` ≈ `axios.post()`，不会每次再传 baseURL。

### A7. 模型名不存在 / 不支持工具
- DeepSeek 通用名：`deepseek-chat`（V3，**支持 function calling**）、`deepseek-reasoner`（R1，对工具调用支持不好）。
- 当前代码用 `deepseek-flash` 实测能跑；若报模型不存在，回退 `deepseek-chat`。练工具调用时**别用 reasoner**。
- `base_url` 用 `https://api.deepseek.com`（或 `/v1` 兼容路径都行），别漏协议头。

### A8. `[project.scripts] agent = "agent:main"` 但没有 `agent.main`
- 症状：`uv run agent` 报 `module 'agent' has no attribute 'main'`。
- 原因：`main` 在 `__main__.py`，`__init__.py` 是空的；console script 找的是包顶层 `main`。
- 修法：脚本改 `agent = "agent.__main__:main"`，或在 `__init__.py` 暴露 main。用 `python -m agent` 不受影响。

## B. OpenAI 兼容 SDK / 配置通用坑

- 用 `AsyncOpenAI` 而非 `OpenAI`（async 项目）；忘 `await` 会拿到协程对象。
- `[project.scripts]` 入口必须是**同步**函数；`async def main` 会返回协程不执行 → 用 `def main(): asyncio.run(_run())`。
- 顶层直接 `await` 不行 → 用 `if __name__ == "__main__": asyncio.run(...)`。
- key 按服务商命名（`DEEPSEEK_API_KEY` / `OPENAI_API_KEY`），多服务商并存才不串；`.env` 进 `.gitignore`。

## C. 消息协议坑（function calling）

- 追加 assistant 消息时**必须连同 `tool_calls` 一起**，且顺序在 tool 结果之前；否则"找不到对应调用"。
- 每条 tool 结果的 `tool_call_id` 必须与对应 `call.id` 一致，否则直接 400。
- 一次回复可能有**多个** `tool_calls`：全部执行、按 id 一一回填。
- 非流式下 `arguments` 是**完整 JSON 字符串**，可一次 parse（流式才是分片，别提前踩）。
- 回传用 `model_dump(exclude_none=True)` 有时会把 `refusal/annotations` 等多余字段带回去报错 → Phase 1 改成**显式构造** `{"role","content","tool_calls"}`。

## D. 后续阶段要提前防的大坑（前瞻）

- **失控循环**：没有 `max_steps` + token/时间预算 → 疯狂调工具烧钱。第一版就要护栏。
- **上下文爆窗**：messages + 工具结果无限增长 → 成本飙升、质量下降、最后 400。要预算/摘要/截断工具输出。
- **流式 tool_calls 拼装**：分片 `delta.tool_calls[].function.arguments` 不能逐段 parse，要累积拼装（Phase 2）。
- **重试 + 非幂等工具**：重试"发邮件/扣款"会重复副作用；把"重试 LLM 调用"与"重试工具"分开，工具尽量幂等或记录已执行 id。
- **工具输出引发提示注入**：模型把工具/检索内容当可信文本，恶意内容可劫持 → 把工具输出当不可信、最小权限、危险动作加人工确认闸门。
- **状态历史写错**：角色顺序/`tool_call_id` 错 → API 报错；state 当"不可变、只追加"来管。
- **成本/延迟失明**：从第一天打点 token 与耗时（`usage` 已经拿到了，先记下来）。
- **过早过度设计**：核心循环没跑通就上多 agent / RAG / 框架。

## E. Phase 1 踩坑

### E1. `registry[...]` 当"未知工具"判断（死代码 + KeyError）
- 症状：`tool = registry[call.function.name]` 后 `if tool is None:` —— 工具名不存在时，方括号取值会**先抛 `KeyError`**，`if tool is None` 永远走不到。
- 修法：用 `registry.get(call.function.name)`，再判 `is None`，才能真正兜住"模型幻觉出不存在的工具名"。
- 经验：`dict[...]` 在 key 缺失时抛异常，`dict.get(...)` 才返回 None ——"用 None 判空"就必须配 `.get()`。

## F. Phase 2 踩坑（流式 / 事件总线）

### F1. 字典 key 漏引号：`{type: "token"}`（今天崩的就是这个）
- 症状：`KeyError: 'type'`，发生在 `ev["type"]`。
- 原因：`type` 不加引号不是字符串 `"type"`，而是内置类 `<class 'type'>` 对象被当成 dict 的 key。于是事件变成 `{<class 'type'>: "token", ...}`，用字符串 `"type"` 去取就 KeyError。
- 修法：`{"type": "token", "text": ...}`（key 必须是字符串字面量）。
- 调试习惯：在 `emit` 里 `print(repr(ev))`，一眼能看到 key 是 `<class 'type'>` 而不是 `'type'`。

### F2. `finish_reason` 捕获缩进错位
- 症状：不崩，但纯文本回答时 `finish_reason` 一直是 None，`length`（截断）检测失效。
- 原因：`if choice.finish_reason:` 被写进了 `if delta.tool_calls:` 块内部；而 `finish_reason` 通常出现在**最后一个 chunk**，那个 chunk 的 `delta` 往往是空（没有 tool_calls），于是永远进不去。
- 修法：把 `if choice.finish_reason: finish_reason = choice.finish_reason` 提到 `for chunk` 循环体**顶层**，每个 chunk 都检查。

### F3. 分层被打破：`stream_step` 放进了 `llm.py`
- 说明：`stream_step` 既做"chunk 累积"又发业务事件，本质是 runtime 逻辑，却写进了"要笨"的 `llm.py`。能跑，但破坏分层。
- 建议：以后挪回 `runtime.py`；`llm.py` 只保留 `stream_chat`（纯产 chunk）。

### F4. 流式通用坑（回顾）
- 逐 chunk `json.loads(arguments)` 必崩 → 必须累积到结束再解析。
- 多工具调用要按 `index` 分桶，别串成一坨。
- `id`/`function.name` 只在首个 chunk 出现一次，用 `if tc.id:` / `if tc.function and tc.function.name:` 守卫，别覆盖成 None。
- `stream_options={"include_usage": True}` 后的收尾 chunk `choices` 为空 → `if not chunk.choices: continue`。
- 流式组装出的 `tool_calls` 是 **dict**（`call["function"]["name"]`），不是 SDK 对象（`.function.name`），执行工具时别混用。
