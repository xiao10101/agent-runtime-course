# 进度交接（Progress）

> 换窗口/换天的交接说明。先读这里就能接上。总蓝图见 `plan.md`，踩坑见 `notes.md`。

## 给"下一个我（或 agent）"的交接

- 我是正在学做 agent 运行时的高级前端工程师，路径 `/Users/xiaogeorge/Documents/development/code/ai/runtime`。
- 学习方式：**以教为主、动手优先**。请"教我怎么写/怎么架构/哪里有坑"，**不要直接改我的业务代码**，让我自己敲。
- 用 Python + uv，全程 async。目标做 **RAG 问答 agent**。
- 当前状态：**Phase 0 已跑通**，下一步进 **Phase 1（多步循环 + 护栏 + 并行工具）**。
- 每完成一阶段，回来更新本文件的"当前状态"和踩坑。

## 技术栈 & 环境

- Python 3.13，包管理用 **uv**（`uv sync` / `uv run ...`）；`src/` 布局。
- 依赖：`openai`、`pydantic`、`python-dotenv`。
- **模型服务商：DeepSeek**（OpenAI 兼容接口）。
  - `base_url = "https://api.deepseek.com"`，写在 **client 构造**处。
  - 密钥环境变量：`DEEPSEEK_API_KEY`（放 `.env`，已加入忽略）。
  - 当前代码 `model="deepseek-flash"`，实测可跑；若某天报"模型不存在"，回退到官方通用名 `deepseek-chat`（V3，支持 function calling）。

## 项目结构与职责（src/agent/）

```
src/agent/
├── __init__.py    # 目前为空
├── __main__.py    # 入口：_run() 构造 messages，调用 run_once，打印答案；main() 同步包 asyncio.run
├── llm.py         # 第1层：AsyncOpenAI client + chat()，返回 (message, usage, finish_reason)
├── tools.py       # 第3层(简版)：Tool 抽象(schema/校验/执行/错误回喂) + search_notes(mock) 工具
└── runtime.py     # 第4层(简版)：run_once() 单圈循环
```

关键代码状态（均已修正，能跑）：

- `llm.py`：`client = AsyncOpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url="https://api.deepseek.com")`；`load_dotenv()` 在模块顶部、client 之前；`chat()` 返回 `choice.message`（**完整消息对象**）。
- `runtime.py`：追加 assistant 消息带 `tool_calls`；tool 结果带正确 `tool_call_id`；再请求一次拿最终答案。
- `tools.py`：`schema()` 用 pydantic 的 `model_json_schema()` 生成；`run()` 用 `model_validate_json` 校验；出错 `return "Tool error: ..."` 回喂模型而不是崩溃；`search_notes` 现为 mock（`部署`/`会议` 两条假数据）。

## 如何运行

```bash
uv sync                 # 首次或改依赖后
uv run python -m agent  # 走 __main__.py（当前验证可用的方式）
```

预期：先把 `search_notes` 检索片段喂回模型，最后打印 `=== 最终回答 ===` 及基于 mock 笔记的答案。

> 小问题（未修）：`pyproject.toml` 的 `[project.scripts]` 还写着 `agent = "agent:main"`，而 `__init__.py` 为空、`main` 在 `__main__.py`。所以 `uv run agent` 这个命令目前会报找不到 `agent.main`。要么把脚本改成 `agent = "agent.__main__:main"`，要么 `__init__.py` 里暴露 main。用 `python -m agent` 不受影响。

## Phase 0 验收（已达成）

输入"我笔记里关于部署说了什么？"，观察到：
1. 第一次请求模型 → 返回 `tool_calls`（调 `search_notes(query="部署")`）；
2. 执行工具 → 得到 mock 片段；
3. 片段以 `role="tool"`、带 `tool_call_id` 喂回 → 第二次请求 → 基于片段给最终答案。

## 关键设计决策 & 为什么

- **LLM Client 要"笨"**：只负责 messages+tools → message+usage+finish_reason，方便日后换模型/加流式只改这一层。
- **schema 由 pydantic 生成**：代码即契约，避免手写 JSON Schema 与函数签名脱节。
- **工具错误回喂模型**：模型传错参数时让它自我修正，而不是让程序崩溃（agent 健壮性第一条命）。
- **`tool_call_id` 必须对上**：工具结果靠 id 绑定调用，对不上直接 400；并行工具时这是唯一凭证。
- **mock 检索**：先验证"会不会决定用工具 + 结果怎么回喂"的控制流，与向量库无关；Phase 3 让 `search_notes` 内部真实化、调用方一行不改。

## 下一步（Phase 1）待办

- [ ] `run_once` → `while` 循环 + `max_steps` 护栏（防失控、防烧钱）。
- [ ] Tool 注册表（集中管理，便于扩展）。
- [ ] 并行执行多个 tool_calls（`asyncio.gather(..., return_exceptions=True)`），全部执行、按 `tool_call_id` 一一回填。
- [ ] 显式构造 assistant/tool 消息字典（不再依赖 `model_dump(exclude_none=True)` 回传）。
- [ ] 终止逻辑：用 `tool_calls` 判结束；处理 `finish_reason == "length"`（输出被截断）。
- [ ] （可选）修 `pyproject.toml` 的 `[project.scripts]` 入口。
