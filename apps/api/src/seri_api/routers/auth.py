import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status

# Database imports
from seri_db.sqlite_manager import User, get_db, manager

# Configuration
from seri_utils.config import settings
from sqlalchemy.orm import Session

# Model imports
from seri_api.models import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ForgotUsernameRequest,
    ForgotUsernameResponse,
    RequestHistoryItem,
    RequestHistoryResponse,
    TokenRevokeResponse,
    TokenVerifyResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)

# Services
from seri_api.services.encryption_services import get_encryption_service
from seri_api.utils.token import create_token_manager
from seri_api.utils.validators import UserValidators

token_manager = create_token_manager()

logger = logging.getLogger(__name__)
encryption_service = get_encryption_service()

router = APIRouter(prefix="/auth", tags=["Authentication"])

# JWT settings
ACCESS_TOKEN_EXPIRE_MINUTES = settings.access_token_expire_minutes

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserCreate,
    db: Session = Depends(get_db)
):
    """Register a new user"""
    try:
        # Validate input data
        email = UserValidators.validate_email(user_data.email)
        username = UserValidators.validate_username(user_data.username)
        password = UserValidators.validate_password(user_data.password)

        # Check if user already exists
        existing_user = db.query(User).filter(
            (User.username == username) | (User.email == email)
        ).first()

        if existing_user:
            if existing_user.username == username: # type: ignore
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Username already registered"
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email already registered"
                )

        # Hash password
        hashed_password, salt64 = encryption_service.hash_password(password)

        # Create user
        new_user = User(
            username=username,
            email=email,
            hashed_password=hashed_password,
            salt_b64=salt64,
            is_active=True,
            timestamp=int(datetime.now(UTC).timestamp()),
        )

        db.add(new_user)
        db.commit()
        db.refresh(new_user)

        logger.info(f"New user registered: {username}")

        return UserResponse(
            id=new_user.id, # type: ignore
            username=new_user.username, # type: ignore
            email=new_user.email, # type: ignore
            created_at=datetime.fromtimestamp(new_user.timestamp), # type: ignore
            is_active=new_user.is_active, # type: ignore
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error registering user: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Registration failed") from e

@router.post("/login")
async def login_user(
    user_credentials: UserLogin,
    db: Session = Depends(get_db)
) -> UserResponse:
    """Login user and return access token"""
    try:
        # Find user
        user = db.query(User).filter(User.username == user_credentials.username).first()

        if not user or not encryption_service.verify_password(user_credentials.password, str(user.hashed_password), str(user.salt_b64)):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not user.is_active: # type: ignore
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Inactive user account"
            )

        access_token = token_manager.create_access_token(
            data={"sub": user.username},
            db=db
        )

        logger.info(f"User logged in: {user.username}")
        return UserResponse(
            id=user.id, # type: ignore
            username=user.username, # type: ignore
            email=user.email, # type: ignore
            created_at=datetime.fromtimestamp(user.timestamp), # type: ignore
            is_active=user.is_active, # type: ignore
            token=access_token
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during login: {str(e)}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Login failed") from e

@router.get("/current-user-info", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(token_manager.get_current_user)
) -> UserResponse:
    """Get current user information"""
    return UserResponse(
        id=current_user.id, # type: ignore
        username=current_user.username, # type: ignore
        email=current_user.email, # type: ignore
        created_at=datetime.fromtimestamp(current_user.timestamp), # type: ignore
        is_active=current_user.is_active, # type: ignore
    )

@router.put("/update-current-user", response_model=UserResponse)
async def update_current_user(
    email: str | None = None,
    current_password: str | None = None,
    new_password: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(token_manager.get_current_user)
) -> UserResponse:
    """Update current user information"""
    try:
        updated = False

        # Update email if provided
        if email and email != current_user.email is not None: # type: ignore
            # Check if email is already taken
            existing_user = db.query(User).filter(
                User.email == email,
                User.id != current_user.id # type: ignore
            ).first()

            if existing_user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email already registered"
                )

            current_user.email = email # type: ignore
            updated = True

        # Update password if provided
        if current_password and new_password:
            if not encryption_service.verify_password(current_password, str(current_user.hashed_password), str(current_user.salt_b64)):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Incorrect current password"
                )

            validated_password = UserValidators.validate_password(new_password)
            current_user.hashed_password, current_user.salt_b64 = encryption_service.hash_password(validated_password) # type: ignore
            updated = True

        if updated:
            db.commit()
            db.refresh(current_user)
            logger.info(f"User updated profile: {current_user.username}")

        return UserResponse(
            id=current_user.id, # type: ignore
            username=current_user.username, # type: ignore
            email=current_user.email, # type: ignore
            created_at=datetime.fromtimestamp(current_user.timestamp), # type: ignore
            is_active=current_user.is_active, # type: ignore
            timezone=current_user.timezone #type: ignore
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error updating user profile: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to update profile") from e

@router.post("/logout", response_model=TokenVerifyResponse)
async def logout_user(current_user: User = Depends(token_manager.get_current_user), token: str = Depends(token_manager.get_current_user_token)) -> TokenRevokeResponse:
    """Logout user (client should discard the token)"""
    result = token_manager.discard_token(token)
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=result.message,
        headers={"WWW-Authenticate": "Bearer"}
    )
    if not result.success:
        raise credentials_exception
    else:
        result = token_manager.discard_token(token)

    return result

@router.delete("/delete-current-user", status_code=status.HTTP_204_NO_CONTENT)
async def delete_current_user(
    password: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(token_manager.get_current_user)
) -> None:
    """Delete current user account"""
    try:
        # Verify password
        if not encryption_service.verify_password(password, str(current_user.hashed_password), str(current_user.salt_b64)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Incorrect password"
            )

        # Soft delete - mark as inactive
        current_user.is_active = False # type: ignore
        db.commit()

        logger.info(f"User account deactivated: {current_user.username}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user account: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete account") from e


@router.get("/get-user-token")
def get_user_token(
    token: str = Depends(token_manager.get_current_user_token)
):
    return {"token":token}

@router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forget_password(
    forgot_credentials: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    """
    VERY BASIC password reset:
    - If email exists → immediately change password
    - No token, no email — for internal/testing use only!
    """
    try:
        user = db.query(User).filter(User.email == forgot_credentials.email).first()

        if not user:
            # Same message for security (don't leak existence)
            return ForgotPasswordResponse(
                message="If an account with this email exists, the password has been updated.",
                success=False
            )

        if not user.is_active: # type: ignore
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Account is inactive."
            )

        # Validate new password
        validated_password = UserValidators.validate_password(forgot_credentials.new_password)

        # Hash & update
        hashed_password, salt64 = encryption_service.hash_password(validated_password)
        user.hashed_password = hashed_password # type: ignore
        user.salt_b64 = salt64 # type: ignore

        db.commit()
        db.refresh(user)

        logger.info(f"Password reset (basic) for user: {user.username}")

        return ForgotPasswordResponse(
            message="If an account with this email exists, the password has been updated.",
            success=True
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error in basic forgot-password: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Operation failed"
        ) from e

@router.post("/forgot-username", response_model=ForgotUsernameResponse)
async def forget_username(
    forgot_credentials: ForgotUsernameRequest,
    db: Session = Depends(get_db),
):
    """
    VERY BASIC username reminder:
    - If email exists → return the username in response
    - Verify password → for returning the username of valid user
    - No email sending
    """
    try:
        user = db.query(User).filter(User.email == forgot_credentials.email).first()

        if not user:
            return ForgotUsernameResponse(
                message="No account found with this email.",
                username=None
            )

        if not encryption_service.verify_password(forgot_credentials.password, str(user.hashed_password), str(user.salt_b64)):
            return ForgotUsernameResponse(
                message="Unable to verify your identity. Username cannot be provided.",
                username=None
            )

        if not user.is_active: # type: ignore
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Account is inactive."
            )


        logger.info(f"Username revealed (basic) for email: {forgot_credentials.email}")

        return ForgotUsernameResponse(
            message="Username found.",
            username=user.username # type: ignore
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in forgot-username: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Operation failed"
        ) from e

@router.get("/history", response_model=RequestHistoryResponse)
async def get_search_history(
    limit: int = 50,
    current_user: User = Depends(token_manager.get_current_user),
):
    try:
        # Call the existing method from SQLiteManager
        history_list = manager.get_user_request_history(user_id=current_user.id, limit=limit)

        items = [
            RequestHistoryItem(
                id=item['id'],
                source=item['source'],
                query=item["query"],
                data=item['data'],
                timestamp=item['timestamp']
            ) for item in history_list
        ]

        return RequestHistoryResponse(
            results=items,
            total=len(items),
            limit=limit
        )

    except Exception as e:
        logger.error(f"Error fetching user history for {current_user.username}: {str(e)}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve search history") from e
