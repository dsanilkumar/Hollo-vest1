from uuid import UUID

from fastapi import Depends
from fastapi import HTTPException
from fastapi import status

from fastapi.security import HTTPAuthorizationCredentials
from fastapi.security import HTTPBearer

from sqlalchemy.orm import Session

from operations_app.core.database import get_db

from operations_app.auth.models import User
from operations_app.auth.roles import UserRole

from operations_app.auth.services import AuthenticationError
from operations_app.auth.services import get_authenticated_user


bearer_scheme = HTTPBearer(
    auto_error=False
)


def unauthorized():

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required or session invalid",
        headers={
            "WWW-Authenticate": "Bearer"
        }
    )


def get_access_token(
    credentials: HTTPAuthorizationCredentials | None
    = Depends(bearer_scheme)
) -> str:

    if credentials is None:

        raise unauthorized()

    if credentials.scheme.lower() != "bearer":

        raise unauthorized()

    return credentials.credentials


def get_current_user(
    token: str = Depends(get_access_token),
    db: Session = Depends(get_db)
) -> User:

    try:

        return get_authenticated_user(
            db,
            token
        )

    except AuthenticationError:

        raise unauthorized()


def require_roles(
    *allowed_roles: UserRole
):

    def dependency(
        current_user: User
        = Depends(get_current_user)
    ) -> User:

        if UserRole(
            current_user.role
        ) not in allowed_roles:

            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions"
            )

        return current_user

    return dependency


def require_organization_access(
    user: User,
    organization_id: UUID
) -> None:

    if user.role == UserRole.SUPER_ADMIN.value:

        return

    if user.organization_id != organization_id:

        raise HTTPException(
            status_code=403,
            detail="Organization access denied"
        )


def require_branch_access(
    user: User,
    organization_id: UUID,
    branch_id: UUID
) -> None:

    require_organization_access(
        user,
        organization_id
    )

    if user.role in {
        UserRole.SUPER_ADMIN.value,
        UserRole.COMPANY_ADMIN.value
    }:

        return

    if user.branch_id != branch_id:

        raise HTTPException(
            status_code=403,
            detail="Branch access denied"
        )