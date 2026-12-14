
from uuid import UUID

from fastapi import APIRouter, HTTPException
from app.auth import supabase
from app.schemas import RegisterRequest, LoginRequest
from app.database import SessionLocal
from app.models import User

router = APIRouter(prefix="/auth", tags=["Authentication"])


def ensure_profile(auth_user, name=None):
    db = SessionLocal()
    try:
        auth_uid = UUID(str(auth_user.id))

        profile = db.query(User).filter(
            User.auth_uid == auth_uid
        ).first()

        if not profile:
            profile = User(
                auth_uid=auth_uid,
                name=name or auth_user.email.split("@")[0],
                email=auth_user.email,
                role="REPORTER"
            )
            db.add(profile)
            db.commit()

        return profile
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@router.post("/register")
def register(data: RegisterRequest):
    try:
        response = supabase.auth.sign_up({
            "email": data.email,
            "password": data.password,
            "options": {
                "data": {"name": data.name}
            }
        })

        if not response.user:
            raise HTTPException(400, "Registration failed")

        ensure_profile(response.user, data.name)

        return {
            "message": "Registration successful",
            "user_id": str(response.user.id)
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Registration or profile creation failed")


@router.post("/login")
def login(data: LoginRequest):
    try:
        response = supabase.auth.sign_in_with_password({
            "email": data.email,
            "password": data.password
        })

        ensure_profile(response.user)

        return {
            "access_token": response.session.access_token,
            "refresh_token": response.session.refresh_token,
            "token_type": "bearer"
        }

    except Exception:
        raise HTTPException(401, "Login failed")
