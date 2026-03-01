import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import ExpiredSignatureError, InvalidSignatureError, InvalidTokenError
from jwt.types import Options
from seri_api.models import (
    TokenCreateResponse,
    TokenInfoResponse,
    TokenRevokeResponse,
    TokenType,
    TokenVerifyResponse,
)
from seri_db.sqlite_manager import Token, User, get_db
from seri_utils.config import settings

# database setup
from sqlalchemy.orm import Session

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TokenManager:
    """
    Secure JWT Token Manager for FastAPI
    Handles token verification and revocation with blacklisting
    """

    def __init__(
        self,
        secret_key: str,
        algorithm: str = "HS256",
        access_token_expire_minutes: int = 30,
        refresh_token_expire_days: int = 7
    ):
        """
        Initialize TokenManager

        Args:
            secret_key: Secret key for JWT signing (should be strong and unique)
            algorithm: JWT algorithm (HS256 recommended for symmetric keys)
            access_token_expire_minutes: Access token expiration time in minutes
            refresh_token_expire_days: Refresh token expiration time in days
        """
        if len(secret_key) < 32:
            raise ValueError("Secret key must be at least 32 characters long")
        self.secret_key = secret_key
        self.algorithm = algorithm
        self.access_token_expire_minutes = access_token_expire_minutes
        self.refresh_token_expire_days = refresh_token_expire_days
        # In-memory blacklist (in production, use Redis or database)
        self._blacklisted_tokens: set[str] = set()

        # Security bearer for FastAPI dependency
        self.security = HTTPBearer()

    def _get_token_hash(self, token: str) -> str:
        """Generate a hash of the token for blacklisting (to save memory)"""
        return hashlib.sha256(token.encode()).hexdigest()

    def create_access_token(
        self,
        data: dict[str, Any],
        access_expire_time: timedelta | None = None,
        db: Session | None = None
    ) -> str:
        """
        Create a new access token

        Args:
            data: Payload data to include in the token
            access_expire_time: Custom expiration time (optional)
            db: Database session (optional, will be injected by FastAPI when used as dependency)

        Returns:
            Encoded JWT token string
        """
        to_encode = data.copy()
        jti = secrets.token_urlsafe(16)
        iat = datetime.now(UTC)
        expire = iat + (
            timedelta(minutes=self.access_token_expire_minutes)
            if access_expire_time is None
            else access_expire_time
        )

        to_encode.update({
            "exp": expire,
            "iat": iat,
            "type": "access",
            "jti": jti
        })

        try:
            encoded_jwt = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)

            # Only create database record if db session is provided
            if db is not None:
                try:
                    token_hash = self._get_token_hash(encoded_jwt)
                    username = data.get("sub")
                    user = db.query(User).filter(User.username == username).first()

                    if not user:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="User not found"
                        )
                    token = db.query(Token).filter(Token.user_id == user.id).first()
                    if not token:
                        db_token = Token(
                            token=encoded_jwt,
                            token_hash=token_hash,
                            jti=jti,
                            user_id=user.id,
                            token_type=TokenType.ACCESS.value,
                            issued_at=int(iat.timestamp()),
                            expires_at=int(expire.timestamp()),
                            is_active=True
                        )
                        db.add(db_token)
                        db.commit()
                        db.refresh(db_token)
                    elif token.expires_at < datetime.now(UTC).timestamp(): # type: ignore
                        db_token = Token(
                            token=encoded_jwt,
                            token_hash=token_hash,
                            jti=jti,
                            user_id=user.id,
                            token_type=TokenType.REFRESH.value,
                            issued_at=int(iat.timestamp()),
                            expires_at=int(expire.timestamp()),
                            is_active=True
                        )
                        db.add(db_token)
                        db.commit()
                        db.refresh(db_token)
                    else:
                        encoded_jwt = str(token.token)
                    logger.info(f"Token record created for user {user.id}, JTI: {jti}")
                except Exception as err:
                    db.rollback()
                    logger.error(f"Error creating token record: {str(err)}")
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Could not create token record"
                    ) from err

            logger.info(f"Access token created for user: {data.get('sub', 'unknown')}")
            return encoded_jwt
        except Exception as err:
            logger.error(f"Error creating access token: {str(err)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not create access token"
            ) from err

    def verify_token(self, token: str, db: Session | None = None) -> TokenVerifyResponse:
        """
        Verify JWT token with comprehensive error handling

        Args:
            token: JWT token string to verify
            db: Database session (optional)

        Returns:
            TokenVerifyResponse with verification result and payload data
        """
        try:
            # Check if token is blacklisted
            token_hash = self._get_token_hash(token)
            if token_hash in self._blacklisted_tokens:
                logger.warning("Attempt to use blacklisted token")
                return TokenVerifyResponse(
                    success=False,
                    message="Token has been revoked"
                )

            # Decode and verify token
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                options=Options(
                    require=["exp", "iat"],
                    verify_exp = True,
                    verify_iat = True
                )
            )

            # Verify token record if db is provided
            if db is not None:
                token_verify_record = self._verify_token_record(payload, token_hash, db=db)
                if not token_verify_record.success:
                    return token_verify_record

            # Additional validation
            current_time = datetime.now(UTC).timestamp()

            # Check if token is expired (double-check)
            if payload.get('exp', 0) < current_time:
                logger.warning("Token has expired")
                return TokenVerifyResponse(
                    success=False,
                    message="Token has expired"
                )

            # Check if token was issued in the future (clock skew protection)
            if payload.get('iat', 0) > current_time + 60:  # 60 seconds tolerance
                logger.warning("Token issued in the future")
                return TokenVerifyResponse(
                    success=False,
                    message="Invalid token: future issue time"
                )

            # Check token type if specified
            token_type = payload.get('type')
            if token_type and token_type not in ['access', 'refresh']:
                logger.warning(f"Invalid token type: {token_type}")
                return TokenVerifyResponse(
                    success=False,
                    message="Invalid token type"
                )

            logger.info(f"Token verified successfully for user: {payload.get('sub', 'unknown')}")
            return TokenVerifyResponse(
                success=True,
                message="Token is valid",
                data=payload
            )

        except ExpiredSignatureError:
            logger.warning("Token has expired")
            return TokenVerifyResponse(
                success=False,
                message="Token has expired"
            )
        except InvalidSignatureError:
            logger.error("Invalid token signature")
            return TokenVerifyResponse(
                success=False,
                message="Invalid token signature"
            )
        except InvalidTokenError as err:
            logger.error(f"Invalid token: {str(err)}")
            return TokenVerifyResponse(
                success=False,
                message="Invalid token format"
            )
        except Exception as err:
            logger.error(f"Unexpected error during token verification: {str(err)}")
            return TokenVerifyResponse(
                success=False,
                message="Token verification failed"
            )

    def discard_token(self, token: str, db: Session | None = None) -> TokenRevokeResponse:
        """
        Discard/revoke a JWT token by adding it to blacklist

        Args:
            token: JWT token string to discard
            db: Database session (optional)

        Returns:
            TokenRevokeResponse indicating success or failure
        """
        try:
            # First verify the token structure (don't check expiration for revocation)
            try:
                payload = jwt.decode(
                    token,
                    self.secret_key,
                    algorithms=[self.algorithm],
                    options=Options(
                        verify_exp=False,
                        require=["exp", "iat"]
                    )
                )
            except InvalidTokenError:
                logger.warning("Attempt to revoke invalid token")
                return TokenRevokeResponse(
                    success=False,
                    message="Cannot revoke invalid token"
                )

            # Add token hash to blacklist
            token_hash = self._get_token_hash(token)
            self._blacklisted_tokens.add(token_hash)

            # Revoke token record if db is provided
            if db is not None:
                token_revoke_record = self._revoke_token_record(payload, db=db)
                if not token_revoke_record.success:
                    return token_revoke_record

            logger.info(f"Token revoked for user: {payload.get('sub', 'unknown')}")
            return TokenRevokeResponse(
                success=True,
                message="Token has been successfully revoked",
                revoked_at=datetime.now(UTC)
            )

        except Exception as err:
            logger.error(f"Error revoking token: {str(err)}")
            return TokenRevokeResponse(
                success=False,
                message="Failed to revoke token"
            )


    def get_current_user_token(self, credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer())) -> str:
        """
        Retrieve JWT token of a user

        Args:
            credentials: HTTP Bearer credentials from FastAPI security

        Returns:
            JWT token
        """
        return credentials.credentials

    def get_current_user(
        self,
        credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
        db: Session = Depends(get_db)
    ):
        """
        FastAPI dependency to get current user from JWT token

        Args:
            credentials: HTTP Bearer credentials from FastAPI security
            db: Database session

        Returns:
            User object from database

        Raises:
            HTTPException: If token is invalid or verification fails
        """
        token = credentials.credentials
        result = self.verify_token(token, db)

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=result.message,
                headers={"WWW-Authenticate": "Bearer"}
            )

        username = result.data.get("sub") if result.data else None
        if not username:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"}
            )

        user = db.query(User).filter(User.username == username).first()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "Bearer"}
            )

        if not user.is_active: # type: ignore
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Inactive user"
            )
        return user

    def _create_token_record(
        self,
        data: dict[str, Any],
        token: str,
        db: Session
    ) -> TokenCreateResponse:
        """
        Create a new token record in the database

        Args:
            data: Token data
            token: Generated JWT token
            db: Database session

        Returns:
            TokenCreateResponse with creation result
        """
        try:
            token_hash = self._get_token_hash(token)
            username = data.get("sub")
            user = db.query(User).filter(User.username == username).first()

            if not user:
                return TokenCreateResponse(
                    success=False,
                    message="User not found"
                )

            db_token = Token(
                token_hash=token_hash,
                jti=data.get("jti"),
                user_id=user.id,
                token_type=TokenType.ACCESS.value,
                issued_at=data["iat"],
                expires_at=data["exp"],
                is_active=True
            )

            db.add(db_token)
            db.commit()
            db.refresh(db_token)

            logger.info(f"Token record created for user {user.id}, JTI: {data.get('jti')}")

            expires_in = int(data["exp"].timestamp() - data['iat'].timestamp())
            return TokenCreateResponse(
                success=True,
                message="Token created successfully",
                jti=data["jti"],
                expires_in=expires_in
            )

        except Exception as err:
            db.rollback()
            logger.error(f"Error creating token record: {str(err)}")
            return TokenCreateResponse(
                success=False,
                message="Failed to create token record"
            )

    def _verify_token_record(
        self,
        payload: dict[str, Any],
        token_hash: str,
        db: Session
    ) -> TokenVerifyResponse:
        """
        Verify token record in database

        Args:
            payload: JWT payload
            token_hash: Hash of the token
            db: Database session

        Returns:
            TokenVerifyResponse with verification result
        """
        try:
            jti = payload.get("jti")
            if not jti:
                return TokenVerifyResponse(
                    success=False,
                    message="Token missing JTI claim"
                )

            db_token = db.query(Token).filter(
                Token.jti == jti,
                Token.token_hash == token_hash
            ).first()

            if not db_token:
                logger.warning(f"Token not found in database, JTI: {jti}")
                return TokenVerifyResponse(
                    success=False,
                    message="Token not found"
                )

            if not db_token.is_active: # type: ignore
                logger.warning(f"Inactive token access attempt, JTI: {jti}")
                return TokenVerifyResponse(
                    success=False,
                    message="Token has been deactivated"
                )

            if db_token.expires_at < datetime.now(UTC).timestamp(): # type: ignore
                logger.warning(f"Expired token access attempt, JTI: {jti}")
                db_token.is_active = False # type: ignore
                db.commit()
                return TokenVerifyResponse(
                    success=False,
                    message="Token has expired"
                )

            logger.info(f"Token verified successfully, JTI: {jti}")
            return TokenVerifyResponse(
                success=True,
                message="Token is valid"
            )

        except Exception as err:
            logger.error(f"Error verifying token record: {str(err)}")
            return TokenVerifyResponse(
                success=False,
                message="Token verification failed"
            )

    def _revoke_token_record(
        self,
        payload: dict[str, Any],
        db: Session
    ) -> TokenRevokeResponse:
        """
        Deactivate a token and mark it as revoked

        Args:
            payload: Token payload
            db: Database Session

        Returns:
            TokenRevokeResponse with revocation result
        """
        try:
            jti = payload.get('jti')
            if not jti:
                return TokenRevokeResponse(
                    success=False,
                    message="Token missing JTI claim"
                )

            db_token = db.query(Token).filter(Token.jti == jti).first()

            if db_token:
                db_token.is_active = False # type: ignore
                db_token.revoked_at = int(datetime.now(UTC).timestamp()) # type: ignore
                db_token.is_revoked = True # type: ignore
            else:
                logger.warning(f"Token not found for revocation, JTI: {jti}")

            db.commit()
            logger.info(f"Revoked token for user: {payload.get('sub', 'unknown')}")

            return TokenRevokeResponse(
                success=True,
                message="Successfully revoked token",
                revoked_at=datetime.now(UTC)
            )

        except Exception as err:
            db.rollback()
            logger.error(f"Error revoking token: {str(err)}")
            return TokenRevokeResponse(
                success=False,
                message="Failed to revoke token"
            )

    def get_token_record(
        self,
        token: str,
        db: Session
    ) -> TokenInfoResponse:
        """
        Get token record information

        Args:
            token: JWT token string
            db: Database session

        Returns:
            TokenInfoResponse with token information
        """
        try:
            token_hash = self._get_token_hash(token)
            db_token = db.query(Token).filter(
                Token.token_hash == token_hash
            ).first()

            if not db_token:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Token record not found"
                )

            return TokenInfoResponse(
                id=db_token.id, # type: ignore
                token_hash=token_hash,
                jti=db_token.jti, # type: ignore
                user_id=db_token.user_id, # type: ignore
                token_type=db_token.token_type, # type: ignore
                issued_at=datetime.fromtimestamp(db_token.issued_at), # type: ignore
                expires_at=datetime.fromtimestamp(db_token.expires_at), # type: ignore
                is_active=db_token.is_active, # type: ignore
                is_revoked=db_token.is_revoked, # type: ignore
                revoked_at=datetime.fromtimestamp(db_token.revoked_at) if db_token.revoked_at is not None else None # type: ignore
            )

        except HTTPException:
            raise
        except Exception as err:
            logger.error(f"Error getting token record: {str(err)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error getting token record"
            ) from err

    def cleanup_expired_tokens(
        self,
        db: Session,
        days_old: int = 30
    ) -> dict[str, int]:
        """
        Clean up expired tokens older than specified days

        Args:
            db: Database session
            days_old: Remove tokens expired more than this many days ago

        Returns:
            Dictionary with cleanup statistics
        """
        try:
            cutoff_date = int((datetime.now(UTC) - timedelta(days=days_old)).timestamp())

            # Delete expired tokens from main table
            deleted_count = db.query(Token).filter(
                Token.expires_at < cutoff_date,
                Token.is_active
            ).delete(synchronize_session='fetch')

            db.commit()
            logger.info(f"Cleanup completed: deleted {deleted_count} tokens")

            return {
                "deleted_tokens": deleted_count
            }

        except Exception as err:
            db.rollback()
            logger.error(f"Error during token cleanup: {str(err)}")
            return {
                "deleted_tokens": 0
            }


# Factory function and dependency helpers
def create_token_manager() -> TokenManager:
    """
    Factory function to create TokenManager instance
    In production, load SECRET_KEY from environment variables
    """
    return TokenManager(
        secret_key=settings.jwt_secret,
        algorithm=settings.algorithm,
        access_token_expire_minutes=settings.access_token_expire_minutes,
        refresh_token_expire_days=7
    )


# Initialize token manager (global instance)
token_manager = create_token_manager()

# FastAPI dependency wrappers
def get_current_user_token(
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer())
) -> str:
    """FastAPI dependency to get current user token"""
    return token_manager.get_current_user_token(credentials)

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
    db: Session = Depends(get_db)
):
    """FastAPI dependency to get current user"""
    return token_manager.get_current_user(credentials, db)

def create_access_token_dep(
    data: dict[str, Any],
    db: Session = Depends(get_db)
) -> str:
    """FastAPI dependency wrapper for creating access tokens"""
    return token_manager.create_access_token(data, db=db)

def verify_token_dep(
    token: str,
    db: Session = Depends(get_db)
) -> TokenVerifyResponse:
    """FastAPI dependency wrapper for verifying tokens"""
    return token_manager.verify_token(token, db)

def discard_token_dep(
    token: str,
    db: Session = Depends(get_db)
) -> TokenRevokeResponse:
    """FastAPI dependency wrapper for discarding tokens"""
    return token_manager.discard_token(token, db)
