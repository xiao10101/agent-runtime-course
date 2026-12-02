from typing import Awaitable, Callable
from pydantic import BaseModel

class Tool:
    def __init__(self, name: str, description: str, args_model: type[BaseModel], func: Callable[..., Awaitable[str]]):
        self.name = name
        self.description = description
        self.args_model = args_model
        self.func = func

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.args_model.model_json_schema(),
            },
        }

    async def run(self, raw_args: str) -> str:
        try:
            args = self.args_model.model_validate_json(raw_args)
            return str(await self.func(**args.model_dump()))
        except Exception as e:
            return f"Tool error: {type(e).__name__}: {str(e)}"
        
class SearchNotesArgs(BaseModel):
    query: str

async def search_notes(query: str) -> str:
    fake_db = {
        "部署": "笔记A：生产环境用 Docker Compose 部署，端口 8080。",
        "会议": "笔记B：周四上午 10 点项目周会。",
    }
    for k, v in fake_db.items():
        if k in query:
            return v
    return "未找到相关笔记。"

search_tool = Tool(
    name="search_notes",
    description="在用户知识库中检索与问题最相关的笔记片段。回答事实类问题前应先调用。",
    args_model=SearchNotesArgs,
    func=search_notes,
)