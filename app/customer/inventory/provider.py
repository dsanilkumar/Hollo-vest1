from typing import Literal, Protocol
from uuid import UUID

from app.customer.schemas.matching import (
    InventoryItem
)

class InventoryProvider(Protocol):

    source: Literal["demo", "company"]

    def list_properties(
        self,
        organization_id: UUID
    ) -> list[InventoryItem]:
        ...

class InventoryUnavailableError(Exception):
    pass