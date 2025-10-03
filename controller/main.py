"""FastAPI Controller for Nord Proxy Platform"""
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.responses import JSONResponse
from typing import Optional
import logging
import sys

from controller.models import (
    ScaleRequest, ScaleResponse,
    RotateRequest, RotateResponse,
    MoveRequest, MoveResponse,
    MapUserRequest, MapUserResponse,
    StatusResponse, HealthResponse,
    BaseResponse, ErrorResponse
)
from controller.config import config
from controller.state import state_manager
from controller.docker_manager import docker_manager
from controller.haproxy_manager import haproxy_manager

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# FastAPI app
app = FastAPI(
    title="Nord Proxy Controller",
    description="Dynamic HTTP Proxy Platform with NordVPN",
    version="1.0.0"
)


# Security: API Key validation
async def verify_api_key(x_api_key: Optional[str] = Header(None)):
    """Verify API key if configured"""
    if config.API_KEY and x_api_key != config.API_KEY:
        raise HTTPException(status_code=403, detail="Invalid API key")


# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    try:
        config.validate()
        logger.info("Controller started successfully")
    except Exception as e:
        logger.error(f"Startup failed: {e}")
        raise


# Health check
@app.get("/healthz", response_model=HealthResponse)
async def healthz():
    """Health check endpoint"""
    return HealthResponse(ok=True)


# Status endpoint
@app.get("/status", response_model=StatusResponse)
async def get_status(api_key: None = Depends(verify_api_key)):
    """Get current status of all workers and mappings"""
    try:
        workers = await state_manager.get_workers()
        user_map = await state_manager.get_user_map()
        summary = await state_manager.get_summary()

        return StatusResponse(
            workers=workers,
            user_map=user_map,
            summary=summary
        )
    except Exception as e:
        logger.error(f"Status error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Scale endpoint
@app.post("/scale", response_model=ScaleResponse)
async def scale_workers(
    request: ScaleRequest,
    api_key: None = Depends(verify_api_key)
):
    """Scale workers for a specific country"""
    try:
        logger.info(f"Scaling {request.cc} to {request.replicas} replicas")

        # Scale workers
        workers = await docker_manager.scale_workers(request.cc, request.replicas)

        # Reload HAProxy
        await haproxy_manager.reload()

        return ScaleResponse(ok=True, workers=workers)

    except Exception as e:
        logger.error(f"Scale error: {e}")
        error_msg = str(e)
        error_code = "DOCKER_ERROR"

        if "BAD_REQUEST" in error_msg:
            error_code = "BAD_REQUEST"
        elif "BAD_CC" in error_msg:
            error_code = "BAD_CC"

        return JSONResponse(
            status_code=400 if error_code != "DOCKER_ERROR" else 500,
            content={
                "ok": False,
                "error": {"code": error_code, "message": error_msg}
            }
        )


# Rotate endpoint
@app.post("/rotate", response_model=RotateResponse)
async def rotate_worker(
    request: RotateRequest,
    api_key: None = Depends(verify_api_key)
):
    """Restart a worker to rotate its IP"""
    try:
        logger.info(f"Rotating worker: {request.name}")

        # Check if worker exists
        worker = await state_manager.get_worker(request.name)
        if not worker:
            return JSONResponse(
                status_code=404,
                content={
                    "ok": False,
                    "error": {
                        "code": "WORKER_NOT_FOUND",
                        "message": f"Worker {request.name} not found"
                    }
                }
            )

        # Restart worker
        updated_worker = await docker_manager.restart_worker(request.name)

        # Reload HAProxy (IP might have changed)
        await haproxy_manager.reload()

        return RotateResponse(ok=True, worker=updated_worker)

    except Exception as e:
        logger.error(f"Rotate error: {e}")
        error_msg = str(e)
        error_code = "DOCKER_ERROR"

        if "WORKER_NOT_FOUND" in error_msg:
            error_code = "WORKER_NOT_FOUND"

        return JSONResponse(
            status_code=404 if error_code == "WORKER_NOT_FOUND" else 500,
            content={
                "ok": False,
                "error": {"code": error_code, "message": error_msg}
            }
        )


# Move endpoint
@app.post("/move", response_model=MoveResponse)
async def move_worker(
    request: MoveRequest,
    api_key: None = Depends(verify_api_key)
):
    """Move a worker to a different country"""
    try:
        logger.info(f"Moving worker {request.name} to {request.cc}")

        # Check if worker exists
        worker = await state_manager.get_worker(request.name)
        if not worker:
            return JSONResponse(
                status_code=404,
                content={
                    "ok": False,
                    "error": {
                        "code": "WORKER_NOT_FOUND",
                        "message": f"Worker {request.name} not found"
                    }
                }
            )

        # Move worker
        new_worker = await docker_manager.move_worker(request.name, request.cc)

        # Reload HAProxy
        await haproxy_manager.reload()

        return MoveResponse(ok=True, worker=new_worker)

    except Exception as e:
        logger.error(f"Move error: {e}")
        error_msg = str(e)
        error_code = "DOCKER_ERROR"

        if "WORKER_NOT_FOUND" in error_msg:
            error_code = "WORKER_NOT_FOUND"

        return JSONResponse(
            status_code=404 if error_code == "WORKER_NOT_FOUND" else 500,
            content={
                "ok": False,
                "error": {"code": error_code, "message": error_msg}
            }
        )


# Map user endpoint
@app.post("/map-user", response_model=MapUserResponse)
async def map_user(
    request: MapUserRequest,
    api_key: None = Depends(verify_api_key)
):
    """Map a username to a country code"""
    try:
        logger.info(f"Mapping user {request.user} to {request.cc}")

        # Set mapping
        await state_manager.set_user_mapping(request.user, request.cc)

        # Get updated map
        user_map = await state_manager.get_user_map()

        # Reload HAProxy
        await haproxy_manager.reload()

        return MapUserResponse(ok=True, map=user_map)

    except Exception as e:
        logger.error(f"Map user error: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": {"code": "INTERNAL_ERROR", "message": str(e)}
            }
        )


# Delete worker endpoint
@app.delete("/worker", response_model=BaseResponse)
async def delete_worker(
    name: str,
    api_key: None = Depends(verify_api_key)
):
    """Delete a specific worker"""
    try:
        logger.info(f"Deleting worker: {name}")

        # Check if worker exists
        worker = await state_manager.get_worker(name)
        if not worker:
            return JSONResponse(
                status_code=404,
                content={
                    "ok": False,
                    "error": {
                        "code": "WORKER_NOT_FOUND",
                        "message": f"Worker {name} not found"
                    }
                }
            )

        # Remove worker
        await docker_manager.remove_worker(name)

        # Reload HAProxy
        await haproxy_manager.reload()

        return BaseResponse(ok=True)

    except Exception as e:
        logger.error(f"Delete worker error: {e}")
        error_msg = str(e)
        error_code = "DOCKER_ERROR"

        if "WORKER_NOT_FOUND" in error_msg:
            error_code = "WORKER_NOT_FOUND"

        return JSONResponse(
            status_code=404 if error_code == "WORKER_NOT_FOUND" else 500,
            content={
                "ok": False,
                "error": {"code": error_code, "message": error_msg}
            }
        )


# Reload HAProxy endpoint
@app.post("/reload", response_model=BaseResponse)
async def reload_haproxy(api_key: None = Depends(verify_api_key)):
    """Force reload HAProxy configuration"""
    try:
        logger.info("Force reloading HAProxy")
        await haproxy_manager.reload()
        return BaseResponse(ok=True)

    except Exception as e:
        logger.error(f"Reload error: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": {"code": "RELOAD_FAIL", "message": str(e)}
            }
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
