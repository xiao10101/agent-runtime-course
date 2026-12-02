import os
from openai import AsyncOpenAI

from dotenv import load_dotenv
load_dotenv()

client = AsyncOpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url="https://api.deepseek.com")

async def chat(messages: list[dict], tools: list[dict] | None = None):
    response = await client.chat.completions.create(
        model="deepseek-flash",
        messages=messages,
        tools=tools,
        tool_choice="auto" if tools else None,
    )
    choice = response.choices[0]

    return choice.message, response.usage, choice.finish_reason
