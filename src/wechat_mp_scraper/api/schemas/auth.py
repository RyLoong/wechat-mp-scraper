from pydantic import BaseModel, Field


class AuthSessionResponse(BaseModel):
    enabled: bool
    authenticated: bool
    username: str | None = None


class AuthLoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class AuthLoginResponse(AuthSessionResponse):
    pass
