# 进度交接（Progress）

> 换窗口/换天的交接说明。先读这里就能接上。总蓝图见 `plan.md`，踩坑见 `notes.md`。

## 给"下一个我（或 agent）"的交接

- 我是正在学做 agent 运行时的高级前端工程师，路径 `/Users/xiaogeorge/Documents/development/code/ai/runtime`。
- 学习方式：**以教为主、动手优先**。请"教我怎么写/怎么架构/哪里有坑"，**不要直接改我的业务代码**，让我自己敲。
- 用 Python + uv，全程 async。目标做 **RAG 问答 agent**。
- **当前状态**：
  - Phase 0（单轮工具调用）✅ 跑通
  - Phase 1（多步循环 + `max_steps` 护栏 + 并行工具 + 显式消息构造）✅ 跑通
  - Phase 2（流式 + 事件总线）✅ 跑通（曾有两处 bug：字典 key 漏引号、finish_reason 缩进，均已修复并验证）
  - 下一步：进 **Phase 3（真实 RAG 检索：把 search_notes 换成 embedding + 向量检索）**
- 每完成一阶段，回来更新本文件的"当前状态"和踩坑。

## 技术栈 & 环境

- Python 3.13，包管理用 **uv**（`uv sync` / `uv run ...`）；`src/` 布局。
- 依赖：`openai`、`pydantic`、`python-dotenv`。
- **模型服务商：DeepSeek**（OpenAI 兼容接口）。
  - `base_url = "https://api.deepseek.com"`，写在 **client 构造**处。
  - 密钥环境变量：`DEEPSEEK_API_KEY`（放 `.env`，已加入忽略）。
  - 当前代码 `model="deepseek-flash"`，实测可跑；若某天报"模型不存在"，回退官方通用名 `deepseek-chat`（V3，支持 function calling）。

## 项目结构与职责（src/agent/）

```
src/agent/
├── __init__.py    # 目前为空
├── __main__.py    # 入口：_run() 构造 messages，调用 run_stream(..., emit)；main() 同步包 asyncio.run
├── llm.py         # 第1层：AsyncOpenAI client；chat()（非流式）+ stream_chat()（薄流式）+ stream_step()（流式累积器）
├── tools.py       # 第3层(简版)：Tool 抽象(schema/校验/执行/错误回喂) + search_notes(mock) 工具
└── runtime.py     # 第4层：_assistant_message / _execute_tool_calls / run(非流式) / run_stream(流式) / emit(打印版)
```

> 注意：`stream_step`（"把 chunk 拼回完整消息 + 发事件"）被放进了 `llm.py`，能跑但**分层上更应属于 runtime 层**（它含业务/事件逻辑，不够"笨"）。以后可挪回 `runtime.py`。

## 关键代码状态

- `llm.py`：
  - `client = AsyncOpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url="https://api.deepseek.com")`；`load_dotenv()` 在顶部、client 之前。
  - `chat()` 返回 `choice.message`（完整对象）。
  - `stream_chat()`：`stream=True` + `stream_options={"include_usage": True}`，`async for chunk: yield chunk`。
  - `stream_step()`：逐 chunk 累积 `text_parts`（正文）和 `tool_calls_acc`（按 `index` 分桶、`arguments +=` 拼字符串），返回 `(assistant_msg_dict, finish_reason)`；同时 `emit` 事件。
- `runtime.py`：
  - `run()`：Phase 1 的多步循环（显式构造消息 + `asyncio.gather` 并行工具 + `MaxStepsExceeded`）。
  - `run_stream()`：Phase 2 流式循环，调 `stream_step`，执行工具时逐个 `emit` `tool_result`。
  - `emit()`：当前是**打印版**（token 直接 `print(..., end="", flush=True)`），将来换成 SSE/WebSocket 输出。

## 如何运行

```bash
uv sync
uv run python -m agent     # 走 __main__.py；当前用 run_stream + 打印版 emit
```

预期：正文**逐字**打印；出现 `tool_call_start` / `tool_result` 等事件日志；最后给基于 mock 笔记的答案。

## Phase 2 验收（已达成）

- [x] bug1 修复：`{"type": "token"}`（补上引号，`type` 当字符串 key）。
- [x] bug2 修复：`finish_reason` 捕获已提到 `for chunk` 循环体顶层（在 `if delta.tool_calls:` 之外，第 54 行）。
- [x] 验证：正文逐字输出、能看到多个 `tool_call_start`、工具参数拼完整后才执行。
- [ ] （Phase 1 遗留，未确认）`_execute_tool_calls` 里 `registry[call.function.name]` 建议改成 `registry.get(...)`，否则"未知工具"分支是死代码、会 KeyError。

## Phase 1 验收（已达成）

- `run` 多步循环 + `max_steps=10` 护栏；`asyncio.gather` 并行执行多个 tool_calls；显式构造 assistant/tool 消息字典；`finish_reason=="length"` 抛错。
- 已用"部署和会议分别是什么？"验证：一次回复出现多个 tool_calls 且并发执行。

## Phase 0 验收（已达成）

输入"我笔记里关于部署说了什么？"：① 模型返回 `tool_calls` 调 `search_notes`；② 执行得 mock 片段；③ 片段以 `role="tool"` 带 `tool_call_id` 喂回 → 第二次请求 → 基于片段作答。

## 关键设计决策 & 为什么

- **LLM Client 要"笨"**：只负责 messages+tools → message/usage/chunk，方便换模型/加流式只改这层。
- **schema 由 pydantic 生成**：代码即契约，避免手写 JSON Schema 与函数签名脱节。
- **工具错误回喂模型**：模型传错参数时让它自我修正，而不是让程序崩溃。
- **`tool_call_id` 必须对上**：工具结果靠 id 绑定调用；并行工具时这是唯一凭证。
- **显式构造消息字典**：不再依赖 `model_dump(exclude_none=True)`，字段干净可控。
- **流式 tool_calls 必须累积**：按 `index` 分桶、`arguments` 拼完整后再解析，绝不逐 chunk `json.loads`。
- **事件总线单向只增**：emit 只负责把事件推给 UI，决策权始终在 `run_stream`。

## Pyproject 遗留（未修）

`[project.scripts]` 仍是 `agent = "agent:main"`，而 `main` 在 `__main__.py`、`__init__.py` 为空 → `uv run agent` 会报找不到 `agent.main`。改成 `agent = "agent.__main__:main"` 或 `__init__.py` 暴露 main 即可。用 `python -m agent` 不受影响。
