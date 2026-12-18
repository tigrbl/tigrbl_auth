from types import SimpleNamespace as Obj
import pytest
import asyncio
from tba_access import AccessAuthority


class Storage:
    platform = "p"

    def __init__(self):
        self.records = {}

    async def require_current(self, actor):
        if actor.revision != 1:
            raise PermissionError

    async def get(self, *key):
        return self.records.get(key)

    async def save(self, actor, area, scope, kind, subject, revision, value):
        key = area, scope, kind, subject
        assert self.records.get(key, {}).get("revision", 0) == revision
        self.records[key] = dict(id=subject, revision=revision + 1, value=value)
        return dict(id=subject)

    async def rows(self, *prefix):
        return [r for k, r in self.records.items() if k[:3] == prefix]


@pytest.mark.parametrize("profile", ["personal", "global", "collaborative", "hybrid"])
@pytest.mark.parametrize(
    "fault", ["owner", "platform", "revision", "permission", "audience"]
)
def test_authority(profile, fault):
    async def run():
        storage = Storage()
        authority = AccessAuthority(storage=storage, profile=profile, platform="p")
        actor = Obj(
            platform_id="p",
            audience="customers",
            principal_id="id",
            account_id="acct",
            permissions={
                "personal.agents." + cmd
                for cmd in ["create", "list", "suspend", "resume", "revoke"]
            },
            workspaces={"ws": ("North", {"workspace.teams.create"})},
            revision=1,
        )
        target = Obj(platform="p", scope="acct", kind="agents", subject="")
        call = authority.execute
        with pytest.raises(ValueError):
            await call(
                actor, target, "create", dict(name="agent", permissions=["admin"])
            )
        target.subject = (await call(actor, target, "create", dict(name="agent")))["id"]
        for cmd in ["suspend", "resume", "revoke"]:
            await call(actor, target, cmd)
        with pytest.raises(PermissionError):
            await call(actor, target, "resume")
        target.subject = ""
        assert (await call(actor, target, "list"))["items"][0]["status"] == "revoked"
        team = Obj(platform="p", scope="ws", kind="teams", subject="")
        if profile in ("hybrid", "collaborative"):
            assert (await call(actor, team, "create", dict(name="team")))["id"]
        else:
            with pytest.raises(PermissionError):
                await call(actor, team, "create", dict(name="team"))
        if fault == "owner":
            target.scope = "foreign"
        if fault == "platform":
            target.platform = "foreign"
        if fault == "revision":
            actor.revision = 0
        if fault == "permission":
            actor.permissions = set()
        if fault == "audience":
            actor.audience = "invalid"
        before = dict(storage.records)
        with pytest.raises(PermissionError):
            await call(actor, target, "create", dict(name="bad"))
        assert before == storage.records

    asyncio.run(run())
