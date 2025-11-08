from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import httpx
import os
import json
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

app = FastAPI(title="AI聊天API")

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 消息模型
class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[Dict[str, str]]] = []

class ChatResponse(BaseModel):
    response: str

class SessionsRequest(BaseModel):
    sessions: List[Dict[str, Any]]

# 存储会话的文件路径
SESSIONS_FILE = "sessions.json"

# 保存会话列表
@app.post("/api/sessions")
async def save_sessions(request: SessionsRequest):
    try:
        with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(request.sessions, f, ensure_ascii=False, indent=2)
        return {"status": "success"}
    except Exception as e:
        print(f"保存会话列表时出错: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# 加载会话列表
@app.get("/api/sessions")
async def load_sessions():
    try:
        if os.path.exists(SESSIONS_FILE):
            with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
                sessions = json.load(f)
            return {"sessions": sessions}
        else:
            return {"sessions": []}
    except Exception as e:
        print(f"加载会话列表时出错: {str(e)}")
        return {"sessions": []}

# 调用通义千问API
async def call_tongyi_api(message, history=None):
    api_key = os.getenv("TONGYI_API_KEY")
    if not api_key:
        raise ValueError("请设置TONGYI_API_KEY环境变量")
    
    url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    # 构建消息历史
    messages = []
    if history:
        try:
            # 打印历史记录以便调试
            print(f"历史记录类型: {type(history)}, 内容: {history}")
            
            # 确保历史记录是列表类型
            if isinstance(history, list):
                for msg in history:
                    # 确保每条消息包含role和content字段
                    if isinstance(msg, dict) and "role" in msg and "content" in msg:
                        messages.append({
                            "role": msg["role"],
                            "content": msg["content"]
                        })
                    else:
                        print(f"跳过无效的消息格式: {msg}")
            else:
                print(f"历史记录不是列表类型: {type(history)}")
        except Exception as e:
            print(f"处理历史记录时出错: {str(e)}")
            # 如果处理历史记录出错，使用空历史记录继续
            messages = []
    
    # 添加当前消息
    messages.append({
        "role": "user",
        "content": message
    })
    
    payload = {
        "model": "qwen-turbo",
        "input": {
            "messages": messages
        },
        "parameters": {
            "temperature": 0.7,
            "top_p": 0.8,
            "result_format": "message"
        }
    }
    
    print(f"请求体: {json.dumps(payload, ensure_ascii=False)}")
    
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
            print(f"API响应: {json.dumps(result, ensure_ascii=False)}")
            
            # 修改这里的解析逻辑以匹配API返回格式
            if "output" in result and "choices" in result["output"] and len(result["output"]["choices"]) > 0:
                choice = result["output"]["choices"][0]
                if "message" in choice and "content" in choice["message"]:
                    return choice["message"]["content"]
            
            # 如果无法解析，抛出异常
            raise ValueError(f"API返回格式错误: {result}")
    except Exception as e:
        print(f"调用API时出错详情: {str(e)}")
        return f"抱歉，发生了错误: {str(e)}"

# 聊天API
@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        # 打印请求信息以便调试
        print(f"收到聊天请求: 消息={request.message}, 历史记录类型={type(request.history)}")
        if request.history:
            print(f"历史记录长度: {len(request.history)}")
            if len(request.history) > 0:
                print(f"第一条历史记录: {request.history[0]}")
        
        response_text = await call_tongyi_api(request.message, request.history)
        return {"response": response_text}
    except Exception as e:
        print(f"调用API时出错: {str(e)}")
        # 返回错误信息而不是抛出异常，确保前端能收到响应
        return {"response": f"抱歉，发生了错误: {str(e)}"}

# 挂载静态文件
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)