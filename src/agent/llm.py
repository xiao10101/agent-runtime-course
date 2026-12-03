import os

from openai import AsyncOpenAI

from dotenv import load_dotenv
load_dotenv()

client = AsyncOpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url="https://api.deepseek.com")

async def stream_chat(messages: list[dict], tools: list[dict] | None = None):
    stream = await client.chat.completions.create(
        model="deepseek-flash",
        messages=messages,
        tools=tools,
        tool_choice="auto" if tools else None,
        stream=True,
        stream_options={"include_usage": True}, # 让流末多一个带 usage 的 chunk
    )

    async for chunk in stream:
        yield chunk
    # choice = response.choices[0]

    # return choice.message, response.usage, choice.finish_reason


async def stream_step(messages, schemas, emit):
    text_parts: list[str] = []
    tool_calls_acc: dict[int, dict] = {}
    finish_reason = None

    async for chunk in stream_chat(messages, schemas):
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        delta = choice.delta

        if delta.content:
            text_parts.append(delta.content)
            await emit({"type": "token", "text": delta.content})

        if delta.tool_calls:
            for tc in delta.tool_calls:
                idx = tc.index
                acc = tool_calls_acc.setdefault(idx,{"id": None, "name": None, "arguments": ""})
                if tc.id:
                    acc["id"] = tc.id
                    await emit({"type": "tool_call_start", "index": idx, "id": tc.id})
                if tc.function and tc.function.name:
                    acc["name"] = tc.function.name
                if tc.function and tc.function.arguments:
                    acc["arguments"] += tc.function.arguments
                    await emit({"type": "tool_call_args", "index": idx, "delta": tc.function.arguments})
        if choice.finish_reason:
            finish_reason = choice.finish_reason
    content = "".join(text_parts) or None
    tool_calls = None
    if tool_calls_acc:
        tool_calls = [
            {"id": acc["id"], "type": "function", "function": {"name": acc["name"], "arguments": acc["arguments"]}}
            for _, acc in sorted(tool_calls_acc.items())
        ]
    assistant_msg = {"role": "assistant", "content": content}
    if tool_calls:
        assistant_msg["tool_calls"] = tool_calls
    return assistant_msg, finish_reason


