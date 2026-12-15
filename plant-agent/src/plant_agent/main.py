from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.plant_agent.core.config import settings
from src.plant_agent.core.logging import configure_logging, get_logger
import uvicorn

# 初始化日志系统
configure_logging(settings.logging.level)
logger = get_logger(__name__)


from contextlib import asynccontextmanager

# 生命周期管理（预留）
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"【{settings.app.name}】应用启动中...")
    from src .plant_agent.infra.database import check_database, close_database
    from src .plant_agent.infra.checkpointer import init_checkpointer , close_checkpointer
    from src.plant_agent.agent.graph import init_plant_graph
    from src.plant_agent.rag import close_rag
    from src.plant_agent.infra.vector_store import get_pdf_vector_store, get_structured_vector_store, VectorStoreManager
    try:
        # 1.导入数据库管理函数，完成初始化
        await check_database()
        # 启动时：初始化milvus
        app.state.pdf_vector_store = get_pdf_vector_store()
        app.state.structured_vector_store = get_structured_vector_store()
        # 2.初始化checkpointer(SQLite)
        checkpointer = await init_checkpointer()
        # 3.初始化植物顾问
        # 初始化Agent，并将其保存到FastAPI的全局state中 ，一切进入FastAPI的请求都共享这个State
        # 将 Agent 存入 app.state，这样路由里可以直接用 request.app.state.agent
        app.state.agent = init_plant_graph(
                checkpointer, 
                app.state.pdf_vector_store, 
                app.state.structured_vector_store
            ) # app.state 是FastAPI的共享状态，用来保存与当前 FastAPI 应用实例共同存在的对象，state是可以向里面随意扩展的

        yield #  yield  之前的代码在程序开始前执行  之后的代码在程序结束后执行
    finally:
        # 2.关闭数据库连接池
        logger.info("应用关闭中... ")
        await close_database()
        VectorStoreManager.close()
        await close_checkpointer()
        close_rag() 
        
# 初始化FastAPI实例
app = FastAPI(
    title=settings.app.name,
    debug=settings.app.debug,
    lifespan=lifespan,
)

# 跨域配置：前端 Vite 开发服务器（5173）需要跨域访问 8000 端口
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 捕获异常板块
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from src.plant_agent.core.exceptions import ApplicationError
from src.plant_agent.common.schemas import ResponseModel
# 1. 捕获自定义的业务异常 ApplicationError
@app.exception_handler(ApplicationError)
async def application_error_handler(request: Request, exc: ApplicationError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "data": None,
            "request_id": getattr(request.state, "request_id", None)
        }
    )

# 2. 捕获 FastAPI 原生的 HTTPException（比如 404, 401 等）
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.status_code * 100, # 比如 401 对应 40100
            "message": exc.detail,
            "data": None,
            "request_id": getattr(request.state, "request_id", None)
        }
    )

# 3. 捕获 Pydantic 参数校验错误（比如前端少传了必填字段）
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "code": 42200,
            "message": "参数校验失败",
            "data": exc.errors(), # 把具体的错误字段返回
            "request_id": getattr(request.state, "request_id", None)
        }
    )

# 4. 捕获所有未知的系统异常（防止代码报错把堆栈暴露给前端）
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"全局异常: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "code": 50000,
            "message": "服务器内部错误，请联系管理员",
            "data": None,
            "request_id": getattr(request.state, "request_id", None)
        }
    )




#测试接口，检查健康
@app.get("/health", summary="健康检测接口")
async def health_check() -> dict[str, str]:
    logger.info("执行健康检查")
    return {"status": "ok"}


# ==================== 静态资源与路由注册 ====================
from fastapi.staticfiles import StaticFiles

from src.plant_agent.modules.upload.service import STATIC_DIR
from src.plant_agent.modules.user.router import router as user_router
from src.plant_agent.modules.plant.router import router as plant_router
from src.plant_agent.modules.upload.router import router as upload_router
from src.plant_agent.modules.diagnosis.router import router as diagnosis_router
from src.plant_agent.modules.chat.router import router as chat_router
from src.plant_agent.modules.agent.router import router as agent_chat_router

# 1. 本地图片通过 /static 访问（生产环境建议交给 Nginx 直接托管）
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# 2. 业务路由：用户鉴权 / 植物百科 / 图片上传 / 智能诊断 / 会话管理 / Agent 对话
app.include_router(user_router)
app.include_router(plant_router)
app.include_router(upload_router)
app.include_router(diagnosis_router)
app.include_router(chat_router)
app.include_router(agent_chat_router)


if __name__ == "__main__":
    uvicorn.run(
        "src.plant_agent.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False
    )

