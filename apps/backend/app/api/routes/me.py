"""E3-B — The candidate's own account: withdraw the consent (RM-13, SA-13).

POST /me/consent/withdraw anonymises the account and deletes the conversations, for good. It
answers 404 while `consent_withdrawal_enabled` is off (the default): the operation is only turned
on once the whole workflow is validated and approved. Reserved to candidate accounts, with the
password asked again and the word RETIRER typed; 409 when an admitted, refused or enrolled
application depends on a rule not decided yet.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.cookies import clear_session_cookies
from app.api.rate_limit import limit_consent_withdrawal
from app.api.security import SettingsDep, require_roles
from app.core.db import SessionDep
from app.core.security import Principal
from app.schemas.auth import ConsentWithdrawIn, ConsentWithdrawOut
from app.services import consent_withdrawal

CandidateDep = Annotated[Principal, Depends(require_roles("candidate"))]


def _enabled(settings: SettingsDep) -> None:
    if not settings.consent_withdrawal_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")


router = APIRouter(prefix="/me", tags=["account"], dependencies=[Depends(_enabled)])


@router.post("/consent/withdraw", dependencies=[Depends(limit_consent_withdrawal)])
def withdraw_consent(
    body: ConsentWithdrawIn,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    principal: CandidateDep,
) -> ConsentWithdrawOut:
    try:
        result = consent_withdrawal.withdraw(session, principal, body.password, body.confirmation)
    except consent_withdrawal.AuthenticationFailed:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Mot de passe incorrect") from None
    clear_session_cookies(response, settings)
    return ConsentWithdrawOut(status=result)
