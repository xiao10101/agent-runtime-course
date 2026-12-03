import asyncio
from agent.runtime import run_stream, emit
from agent.tools import search_tool

async def _run() -> None:
    messages = [
        {"role": "system", "content": "你是知识库助手，回答事实类问题前先调用 search_notes 检索笔记。"},
        {"role": "user", "content": "部署和会议分别是什么？"},
    ]

    answer = await run_stream(messages, [search_tool], emit)
    print("\n=== 最终回答 ===")
    print(answer)


def main() -> None:
    asyncio.run(_run())

if __name__ == "__main__":
    main()