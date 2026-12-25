from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import asyncio
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import library, qa, projects
from .storage import Library


ROOT = Path(__file__).resolve().parents[1]


def create_app(data_dir=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.lib = Library(Path(data_dir or os.getenv("KB_DATA", ROOT / "data")))
        app.state.tasks = {}
        app.state.generate = qa.generate
        with ThreadPoolExecutor(max_workers=2) as pool:
            app.state.pool = pool
            yield
            tasks = list(app.state.tasks.values())
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(title="个人知识库", lifespan=lifespan)
    app.include_router(library.router, prefix="/api/v1")
    app.include_router(qa.router, prefix="/api/v1")
    app.include_router(projects.router, prefix="/api/v1")

    @app.get("/api/v1/health")
    def health(request: Request):
        config = qa.model_config()
        return {"ready": True, "items": len(request.app.state.lib.items), "model": config.model,
                "modelAvailable": config.configured}

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}")
        def frontend(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "接口不存在"}, status_code=404)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
