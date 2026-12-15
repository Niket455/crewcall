import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints


class RegisterIn(BaseModel):
    email: EmailStr
    # 8 minimum per NIST 800-63B; 128 maximum stops "hash a 10 MB password" denial of service.
    password: str = Field(min_length=8, max_length=128)
    # Trim only the name (never the password); "   " then fails min_length.
    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class DemoIn(BaseModel):
    role: Literal["planner", "helper"]


class RefreshIn(BaseModel):
    refresh_token: str = Field(max_length=200)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    created_at: datetime
    is_demo: bool = Field(description="A shared demo account: most changes are refused")
