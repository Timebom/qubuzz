from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

# Enums

class TokenType(StrEnum):
    """Token type enumeration"""
    ACCESS = "access"
    REFRESH = "refresh"


class TokenStatus(StrEnum):
    """Token status enumeration"""
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"
    BLACKLISTED = "blacklisted"

# User Model
class UserCreate(BaseModel):
    username: str
    email: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str
    remember_me: bool | None = None

class UserUpdate(BaseModel):
    username: str | None = None
    email: str | None = None
    current_password: str | None = None
    new_password: str | None = None

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    created_at: datetime
    is_active: bool
    token: str | None = None

class ForgotPasswordRequest(BaseModel):
    email: str
    new_password: str

class ForgotUsernameRequest(BaseModel):
    email: str
    password: str

class ForgotPasswordResponse(BaseModel):
    message: str
    success: bool

class ForgotUsernameResponse(BaseModel):
    message: str
    username: str | None = None   # only returned if found

class RequestHistoryItem(BaseModel):
    id: int
    source: str
    query: str
    data: Any | None = None
    timestamp: int

class RequestHistoryResponse(BaseModel):
    results: list[RequestHistoryItem]
    total: int
    limit: int

# Token Request Schemas
class TokenCreateRequest(BaseModel):
    """Schema for token creation request"""
    user_id: int
    username: str
    token_type: TokenType = TokenType.ACCESS
    expires_in_minutes: int | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    additional_claims: dict[str, Any] | None = None


class TokenRevokeRequest(BaseModel):
    """Schema for token revocation request"""
    token: str
    reason: str | None = "Manual revocation"
    revoke_all_user_tokens: bool | None = False


class TokenVerifyRequest(BaseModel):
    """Schema for token verification request"""
    token: str
    check_blacklist: bool | None = True


# Token Response Schemas
class TokenCreateResponse(BaseModel):
    """Schema for token creation response"""
    success: bool
    message: str
    token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    expires_at: datetime | None = None
    jti: str | None = None
    token_id: int | None = None
    user: UserResponse | None = None

class TokenVerifyResponse(BaseModel):
    """Response model for token operations"""
    success: bool
    message: str
    status: TokenStatus | None = None
    data: dict[str, Any] | None = None
    token_id: int | None = None
    expires_at: datetime | None = None
    issued_at: datetime  | None = None


class TokenRevokeResponse(BaseModel):
    """Schema for token revocation response"""
    success: bool
    message: str
    user_id: int | None = None
    revoked_tokens_count: int | None = None
    revoked_at: datetime | None = None
    jti: str | None = None
    token_id: int | None = None


class TokenInfoResponse(BaseModel):
    """Schema for token information from database"""
    id: int
    token_hash: str
    jti: str
    user_id: int
    token_type: str
    issued_at: datetime
    expires_at: datetime
    is_active: bool
    is_revoked: bool
    revoked_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

class TokenListResponse(BaseModel):
    """Schema for token list response"""
    success: bool
    message: str
    total_count: int
    active_count: int
    revoked_count: int
    tokens: list[TokenInfoResponse]


class TokenStatsResponse(BaseModel):
    """Schema for token statistics response"""
    total_tokens: int
    active_tokens: int
    revoked_tokens: int
    expired_tokens: int
    blacklisted_tokens: int
    tokens_by_type: dict[str, int]
    recent_activity: dict[str, int]

class ExpiredToken(BaseModel):
    """Schema for cleanup expired token"""
    deleted_tokens: int
    deleted_blacklisted: int
    total_cleaned: int
