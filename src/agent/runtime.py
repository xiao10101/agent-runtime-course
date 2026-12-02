import asyncio

from .llm import chat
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

async def run(messages: list[dict], tools: list[Tool], max_steps: int = 10) -> str:
    schemas = [t.schema() for t in tools]
    registry = {t.name: t for t in tools}

    for _ in range(max_steps):
        msg, usage, finish_reason = await chat(messages, schemas)
        messages.append(_assistant_message(msg))

        if finish_reason == 'length':
            raise RuntimeError("模型输出被(finish_reason=length)，请缩短输入或提高 max_tokens")

        if not msg.tool_calls:
            return msg.content

        tool_messages = await _execute_tool_calls(msg.tool_calls, registry)
        messages.extend(tool_messages)
    raise MaxStepsExceeded(f"超过最大步数 {max_steps}, 可能存在循环调用")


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