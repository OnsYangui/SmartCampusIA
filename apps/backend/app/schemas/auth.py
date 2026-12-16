"""SA-28 — request and response bodies of the authentication routes."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

# Plain constrained strings rather than EmailStr: the database holds the accounts, and a stricter
# syntax check would only turn a wrong e-mail into a 422 that tells attackers which are well formed.
Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=255)
]
# The upper bound keeps an oversized body from being fed to the (deliberately slow) Argon2 hasher.
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class LoginIn(BaseModel):
    email: Email
    password: Password


class ConsentWithdrawIn(BaseModel):
    """E3-B — password again and the typed word: the withdrawal cannot be undone."""

    model_config = ConfigDict(extra="forbid")

    password: Password
    confirmation: Literal["RETIRER"]


class ConsentWithdrawOut(BaseModel):
    status: str  # anonymised, or already (the withdrawal had been made)


# SA-84 — e-mail shape checked at sign-up only; login stays lenient (see the note above).
SignUpEmail = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=255,
        pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$",
    ),
]
NewPassword = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class RegisterIn(BaseModel):
    """SA-84 — a visitor creates a candidate account."""

    email: SignUpEmail
    password: NewPassword


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    institution_id: uuid.UUID | None
