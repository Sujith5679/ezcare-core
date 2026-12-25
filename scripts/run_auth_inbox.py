"""Read-only Mailpit development inbox on loopback; no external network or mail."""

from contextlib import asynccontextmanager

import httpx2
import uvicorn
from fastapi import FastAPI, Request, Response

from ezcare_core.local_environment import environment
from ezcare_core.local_transport import DockerLocalTransport


@asynccontextmanager
async def lifespan(app):
    if environment().name != "test":
        raise RuntimeError("The test inbox is available only in the isolated test environment.")
    async with httpx2.AsyncClient(transport=DockerLocalTransport(), trust_env=False) as client:
        app.state.client = client
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/{path:path}")
async def inbox(path: str, request: Request):
    if request.url.query:
        path += "?" + request.url.query
    try:
        result = await app.state.client.get("http://127.0.0.1:55324/" + path)
        return Response(
            result.content,
            status_code=result.status_code,
            headers={
                "Content-Type": result.headers.get("content-type", "application/octet-stream"),
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
            },
        )
    except httpx2.HTTPError:
        return Response(
            "Local inbox unavailable", status_code=503, headers={"Cache-Control": "no-store"}
        )


if __name__ == "__main__":
    uvicorn.run(
        app, host="127.0.0.1", port=environment().inbox_port, access_log=False, log_level="warning"
    )
