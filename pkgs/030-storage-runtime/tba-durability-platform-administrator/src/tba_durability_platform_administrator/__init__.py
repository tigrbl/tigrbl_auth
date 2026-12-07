"""Persistence for platform administrator enrollments."""

from uuid import UUID

from tba_concrete_administrator_identity.platform import PlatformAdministratorIdentity
from tba_contracts_identity.scoped_identities import IdentityConflict
from tba_durability_identity.scoped_records import ScopedRecords
from tba_storage_platform_administrator import PlatformAdministratorEnrollment
from tba_storage_principals.tables import Principal


TABLE = PlatformAdministratorEnrollment.__table__


def _identity(row):
    if row is None:
        return None
    return PlatformAdministratorIdentity(
        str(row["id"]), row["platform_instance_id"], str(row["principal_id"]), row["status"]
    )


class PlatformAdministratorRepository(ScopedRecords):
    async def enroll(self, platform_instance_id: str, principal_id: UUID):
        async def validate(session, values):
            principal = await self.lock_record(session, Principal.__table__, id=principal_id)
            if principal is None or principal["principal_kind"] != "user" or principal["status"] != "active":
                raise IdentityConflict("an active human principal is required")

        return _identity(await self.create(
            TABLE, validate, platform_instance_id=platform_instance_id,
            principal_id=principal_id, status="active",
        ))

    async def list_administrators(self, platform_instance_id: str):
        return [_identity(row) for row in await self.list(TABLE, platform_instance_id=platform_instance_id)]

    async def read_administrator(self, platform_instance_id: str, administrator_id: UUID):
        return _identity(await self.get(TABLE, platform_instance_id=platform_instance_id, id=administrator_id))

    async def set_status(self, platform_instance_id: str, administrator_id: UUID, status: str):
        return _identity(await self.transition(TABLE, {"platform_instance_id": platform_instance_id}, administrator_id, status))
