# Agent Runtime 学习计划（Plan）

> 这是"我们要去哪"的总蓝图。记录进度看 `progress.md`，踩过的坑看 `notes.md`。

## 学习者 & 目标

- 背景：高级前端工程师，做过基础 LLM 对接（能写简单聊天），**从 0 手写一个 agent 运行时**。
- 语言：Python（3.13，用 uv 管理）。
- 最终场景：**RAG 问答 agent**（知识库检索问答）。
- 教学约定（重要）：
  - **不要直接帮我改业务代码**，而是教"怎么写、怎么架构、哪里有坑"，我自己敲。
  - 动手优先：先跑通最小可运行版本，再逐层加健壮性。
  - 全程 async，从第一天就用。
  - Python 底子：能看懂 async，不用从语法教起。

## 一句话本质（贯穿始终）

> Agent 不是新模型，而是 **包在 LLM 外面的一层控制循环**：LLM 决定下一步（含调用工具）→ 你执行 → 结果喂回 → 循环直到完成。这个"循环 + 周围所有工程管道"就是 runtime。

"检索"只是众多工具之一。所以 RAG agent 的起点 = 先把 function calling 那一圈跑通，再让 `search_notes` 内部真正接入向量库。

## 分层架构（9 层，自下而上）

```
9. Guardrails / 安全     注入防御、工具沙箱、预算上限
8. Observability          trace、replay、token/成本核算
7. Persistence            checkpoint、暂停/恢复
6. Event & Streaming      给 UI 的细粒度事件流
5. Memory / 上下文管理     窗口截断、摘要、长期记忆(RAG)
4. Runtime / Loop        核心循环 + 终止/护栏   ← 心脏
3. Tool Layer            schema、注册、参数校验、执行、并发
2. Message & State       消息类型、会话状态
1. LLM Client            provider 适配、流式、重试、token 计量
```

原则：第 1 层要"笨"（只做 messages+tools → message+usage）；第 4 层是心脏，所有分层都是为了把它做得"打不坏"。

## 分阶段路线图

- **Phase 0 · 地基** ✅ 已完成
  - Message 模型 + async OpenAI 兼容客户端 + 单轮工具调用。
  - 产出：能查 mock 笔记的 `search_notes` agent（`run_once` 一圈：请求→tool_calls→执行→再请求→答案）。

- **Phase 1 · 循环** ✅ 已完成
  - 把 `run_once` 升级成真正的 `while` 循环 + `max_steps` 护栏。
  - Tool 注册表；并行执行多个 tool_calls（`asyncio.gather`）；显式构造消息字典（消灭 `model_dump` 回传隐患）。
  - 终止条件用 `tool_calls` 判断；区分 `finish_reason`（stop/length）。

- **Phase 2 · 流式与事件** ✅ 已完成
  - token 流式；**累积拼装流式 tool_call 分片**（`delta.tool_calls[].function.arguments`）；事件总线（为前端 UI）。

- **Phase 3 · 上下文与记忆**
  - token 预算、历史截断/摘要；把 `search_notes` 换成**真实检索**（embedding + 向量库 + 切块 + 引用）。

- **Phase 4 · 健壮性**
  - 重试、超时、幂等、并行工具、结构化错误自恢复、预算上限。

- **Phase 5 · 可观测与评测**
  - trace、replay、测试集 / golden dataset。

- **Phase 6 · 进阶**
  - planning / 多 agent、human-in-the-loop、持久化恢复、工具沙箱。

## 学习纪律

- 先别上 LangGraph / CrewAI 等框架；手写一遍循环，之后再看框架能一眼看穿。
- 不过早过度设计：核心循环没跑通前，不碰多 agent / RAG / 框架。
