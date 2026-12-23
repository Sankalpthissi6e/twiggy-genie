"""Signup, login, profile and the test token. No rules here: they live in services/."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator

from backend.rest.limits import per_minute
from backend.services import auth, profiles
from backend.services.errors import AppError

router = APIRouter(prefix="/api")

Email = Annotated[str, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Budget = Annotated[int, Field(gt=0, le=100_000)]
Allergens = Annotated[list[Annotated[str, Field(max_length=40)]], Field(max_length=20)]
Address = Annotated[str, Field(min_length=3, max_length=200)]


class EvalProfile(BaseModel):
    diet: str
    allergens: Allergens = []
    city: str
    budget: Budget | None = None


class Signup(EvalProfile):
    email: Email
    password: str = Field(min_length=8, max_length=128)
    address: Address | None = None


class Login(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class ProfileChanges(BaseModel):
    diet: str | None = None
    allergens: Allergens | None = None
    city: str | None = None
    address: Address | None = None
    budget: Budget | None = None  # null is allowed: it means "no budget"

    @field_validator("diet", "allergens", "city", "address")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("cannot be null")
        return value


class Profile(BaseModel):
    id: UUID
    email: str | None
    diet: str
    allergens: list[str]
    budget: int | None
    city: str
    address: str


class TokenAndProfile(BaseModel):
    token: str
    user: Profile


class TokenOnly(BaseModel):
    token: str


Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def current_user(bearer: Bearer) -> dict:
    user = auth.user_from_token(bearer.credentials) if bearer else None
    if user is None:
        raise AppError("NOT_LOGGED_IN", "Missing or invalid token.", "Log in again.", 401)
    return user


User = Annotated[dict, Depends(current_user)]


@router.post("/auth/signup", status_code=201,
             dependencies=[Depends(per_minute("signup", 10))])
def signup(body: Signup) -> TokenAndProfile:
    token, user = auth.signup(**body.model_dump())
    return TokenAndProfile(token=token, user=profiles.public_profile(user))


@router.post("/auth/login", dependencies=[Depends(per_minute("login", 10))])
def login(body: Login) -> TokenAndProfile:
    token, user = auth.login(body.email, body.password)
    return TokenAndProfile(token=token, user=profiles.public_profile(user))


@router.post("/auth/logout", status_code=204)
def logout(user: User, bearer: Bearer) -> None:
    auth.logout(bearer.credentials)


@router.get("/me")
def read_profile(user: User) -> Profile:
    return Profile(**profiles.public_profile(user))


@router.patch("/me")
def change_profile(body: ProfileChanges, user: User) -> Profile:
    updated = profiles.update_profile(user, body.model_dump(exclude_unset=True))
    return Profile(**profiles.public_profile(updated))


@router.post("/eval/token", dependencies=[Depends(per_minute("eval", 120))])
def eval_token(body: EvalProfile) -> TokenOnly:
    return TokenOnly(token=auth.eval_token(**body.model_dump()))
