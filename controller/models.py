"""API Request/Response models"""
from pydantic import BaseModel
from typing import Optional, Dict, List


class ScaleRequest(BaseModel):
    cc: str
    replicas: int


class RotateRequest(BaseModel):
    name: str


class MoveRequest(BaseModel):
    name: str
    cc: str


class MapUserRequest(BaseModel):
    user: str
    cc: str


class Worker(BaseModel):
    name: str
    cc: str
    ip: str
    port: int = 8888


class ErrorResponse(BaseModel):
    code: str
    message: str


class BaseResponse(BaseModel):
    ok: bool
    error: Optional[ErrorResponse] = None


class ScaleResponse(BaseResponse):
    workers: Optional[List[Worker]] = None


class RotateResponse(BaseResponse):
    worker: Optional[Worker] = None


class MoveResponse(BaseResponse):
    worker: Optional[Worker] = None


class MapUserResponse(BaseResponse):
    map: Optional[Dict[str, str]] = None


class StatusResponse(BaseModel):
    workers: List[Worker]
    user_map: Dict[str, str]
    summary: Dict[str, int]


class HealthResponse(BaseModel):
    ok: bool
