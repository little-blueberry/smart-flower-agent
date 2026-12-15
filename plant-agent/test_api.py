import asyncio
import httpx

async def test_stream_with_image():
    url = "http://127.0.0.1:8000/api/v1/agent/chat" 
    
    headers = {
        "accept": "text/event-stream",
        "x-user-id": "1"
    }
    
    payload = {
        "session_id": 1, 
        "text": "这盆植物是什么？叶子发黄了怎么办？",
        "image_urls": [
            "https://pic.rmb.bdstatic.com/bjh/bb81564a6f9/241116/9617d881d6d3aecfd6eb40a535b4ed42.jpeg" # 填入你真实上传后拿到的相对路径或完整 URL
        ],
        "stream": True
    }

    async with httpx.AsyncClient() as client:
        async with client.stream("POST", url, headers=headers, json=payload, timeout=120.0) as response:
            print(f"HTTP 状态码: {response.status_code}")
            async for chunk in response.aiter_text():
                if chunk:
                    print(chunk, end="", flush=True)

if __name__ == "__main__":
    asyncio.run(test_stream_with_image())