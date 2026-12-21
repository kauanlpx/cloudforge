from datetime import datetime
from typing import Any, List

from pydantic import BaseModel, EmailStr, Field


class BootstrapAdminRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    roles: List[str]
    permissions: List[str]


class EnvironmentOut(BaseModel):
    id: str
    name: str
    slug: str
    requires_approval: bool
    cpu_quota: str
    memory_quota: str


class ApplicationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    git_repo: str = Field(min_length=8, max_length=255, pattern=r"^https?://[^\s]+$")
    branch: str = Field(default="main", min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9._/-]+$")
    language: str = Field(min_length=1, max_length=60)
    dockerfile_path: str = Field(default="Dockerfile", min_length=1, max_length=200)
    environment_id: str


class ApplicationOut(BaseModel):
    id: str
    name: str
    description: str
    git_repo: str
    branch: str
    language: str
    dockerfile_path: str
    environment_id: str
    status: str
    current_version: str
    container_name: str = ""
    runtime_url: str = ""
    created_at: datetime


class AuditLogOut(BaseModel):
    id: str
    actor_email: str
    action: str
    resource_type: str
    resource_id: str
    status: str
    created_at: datetime
    details: dict[str, Any]
