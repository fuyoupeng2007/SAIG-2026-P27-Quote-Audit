from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .apps.order27 import router

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
origins = ["http://127.0.0.1:18727", "http://localhost:18727"]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET","POST"], allow_headers=["Content-Type"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.headers.get("origin") not in [None,*origins]:
        return JSONResponse({"detail":"仅允许本机工作台"},403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail":str(exc)},422)


app.include_router(router)
