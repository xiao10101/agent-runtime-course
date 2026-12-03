import asyncio

from .llm import stream_step
from .tools import Tool


def _assistant_message(msg) -> dict:
    d = {"role": "assistant", "content": msg.content}
    if msg.tool_calls:
        d["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {
                    "name": c.function.name,
                    "arguments": c.function.arguments,
                }
            }
            for c in msg.tool_calls
        ]
    return d

async def _execute_tool_calls(tool_calls, registry: dict[str, Tool]) -> list[dict]:
    async def run_one(call) -> dict:
        tool = registry.get(call.function.name)
        if tool is None:
           content = f"Tool error: unknown tool '{call.function.name}'"
        else:
           content = await tool.run(call.function.arguments)
        return {"role": "tool", "tool_call_id": call.id, "content": content}
    return await asyncio.gather(*(run_one(c) for c in tool_calls))


class MaxStepsExceeded(Exception):
    pass

# async def run(messages: list[dict], tools: list[Tool], max_steps: int = 10) -> str:
#     schemas = [t.schema() for t in tools]
#     registry = {t.name: t for t in tools}
#
#     for _ in range(max_steps):
#         msg, usage, finish_reason = await chat(messages, schemas)
#         messages.append(_assistant_message(msg))
#
#         if finish_reason == 'length':
#             raise RuntimeError("模型输出被(finish_reason=length)，请缩短输入或提高 max_tokens")
#
#         if not msg.tool_calls:
#             return msg.content
#
#         tool_messages = await _execute_tool_calls(msg.tool_calls, registry)
#         messages.extend(tool_messages)
#     raise MaxStepsExceeded(f"超过最大步数 {max_steps}, 可能存在循环调用")


async def run_stream(messages, tools, emit, max_steps: int = 10):
    schemas = [t.schema() for t in tools]
    registry = {t.name: t for t in tools}
    for step in range(max_steps):
        await emit({"type": "step_start", "step": step})

        assistant_msg, finish_reason = await stream_step(messages, schemas, emit)
        messages.append(assistant_msg)

        if finish_reason == 'length':
            raise RuntimeError("模型输出被(finish_reason=length)，请缩短输入或提高 max_tokens")

        if not assistant_msg.get("tool_calls"):
            await emit({"type": "final", "text": assistant_msg["content"]})
            return assistant_msg["content"]

        async def run_one(call):
            tool = registry.get(call["function"]["name"])
            content = (
                f"Tool error: unknown tool '{call["function"]["name"]}'"
                if tool is None
                else
                    await tool.run(call["function"]["arguments"])
            )
            await emit({
                "type": "tool_result",
                "tool_call_id": call["id"],
                "name": call["function"]["name"],
                "content": content
            })
            return {"role": "tool", "tool_call_id": call["id"], "content": content}

        tool_messages = await asyncio.gather(*(run_one(c) for c in assistant_msg.get("tool_calls")))
        messages.extend(tool_messages)
        await emit({"type": "step_end", "step": step, "finish_reason": finish_reason})
    raise MaxStepsExceeded()

async def emit(ev):
    if ev["type"] == "token":
        print(ev["text"], end="", flush=True)      # 模拟逐字打印
    elif ev["type"] in ("tool_call_start", "tool_result", "step_end"):
        print(f"\n[{ev['type']}] {ev}", flush=True)


# async def run_once(messages: list[dict], tools: list[Tool]) -> str:
#     schemas = [t.schema() for t in tools]
#     registry = {t.name: t for t in tools}
#
#     msg, usage1, _ = await chat(messages, schemas)
#     messages.append(msg.model_dump(exclude_none=True))
#
#     if not msg.tool_calls:
#         return msg.content
#
#     for call in msg.tool_calls:
#         tool = registry[call.function.name]
#         result = await tool.run(call.function.arguments)
#         messages.append({
#             "role": "tool",
#             "tool_call_id": call.id,
#             "content": result,
#         })
#
#     final, usage2, _ = await chat(messages, schemas)
#     messages.append(final.model_dump(exclude_none=True))
#
#     return final.content