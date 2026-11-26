"""Authentication and demo role-switcher endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.app.core.database import get_db
from backend.app.models.domain import DriverProfile, User
from backend.app.schemas.api import (
    DemoLoginRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from backend.app.services.bengaluru_zones import ZONES_BY_CODE
from backend.app.services.matching import compute_grid_cell

router = APIRouter(prefix="/api/auth", tags=["auth"])

DEMO_EMAIL_BY_ROLE = {
    "rider": "rider@uberblr.dev",
    "driver": "driver@uberblr.dev",
    "admin": "ops@uberblr.dev",
}


def _token_payload(user: User) -> TokenResponse:
    token = create_access_token(user_id=user.id, role=user.role, email=user.email)
    return TokenResponse(
        access_token=token,
        user=UserOut(id=user.id, email=user.email, name=user.name, role=user.role),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = User(
        email=payload.email,
        name=payload.name,
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.flush()

    if payload.role == "driver":
        kor = ZONES_BY_CODE["BLR-KOR"]
        db.add(
            DriverProfile(
                user_id=user.id,
                vehicle_type="mini",
                vehicle_number=f"KA-01-NV-{1000 + user.id}",
                rating=4.9,
                is_available=True,
                current_lat=kor.lat,
                current_lng=kor.lng,
                grid_cell=compute_grid_cell(kor.lat, kor.lng),
                zone_code=kor.code,
            )
        )

    db.commit()
    db.refresh(user)
    return _token_payload(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    return _token_payload(user)


@router.post("/demo-login", response_model=TokenResponse)
def demo_login(payload: DemoLoginRequest, db: Session = Depends(get_db)):
    email = DEMO_EMAIL_BY_ROLE[payload.role]
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo account is not seeded",
        )
    return _token_payload(user)


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        role=current_user.role,
    )
