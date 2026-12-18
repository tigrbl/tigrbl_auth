"""Application authorization. Hosts supply authenticated actors and durable storage."""

from uuid import uuid4

KINDS = {
    "platform": frozenset(
        "operators roles workspaces permissions audit tenant-audit workspace-audit impersonation-requests active-impersonations access".split()
    ),
    "workspace": frozenset(
        "members roles grants teams invitations access-policies agents installed-apps capability-grants delegations audit".split()
    ),
    "personal": frozenset("agents apps sessions access-activity".split()),
}
TRANSITIONS = {
    ("personal", "agents", "suspend"): ("active", "suspended"),
    ("personal", "agents", "resume"): ("suspended", "active"),
    ("workspace", "delegations", "accept"): ("pending", "active"),
    ("workspace", "delegations", "decline"): ("pending", "declined"),
    ("workspace", "delegations", "withdraw"): ("pending", "withdrawn"),
    ("workspace", "invitations", "revoke"): ("pending", "revoked"),
}
for area, kinds in (
    ("personal", ("agents", "apps")),
    (
        "workspace",
        ("agents", "installed-apps", "capability-grants", "delegations", "grants"),
    ),
):
    for resource in kinds:
        TRANSITIONS[area, resource, "revoke"] = ("active", "revoked")


class AccessAuthority:
    """Never infer a principal from an email address or a client-supplied actor."""

    def __init__(self, *, storage, profile, platform):
        if (
            profile not in ("global", "personal", "hybrid", "collaborative")
            or not platform
            or storage.platform != platform
        ):
            raise ValueError("Invalid access binding")
        self.storage, self.profile, self.platform = storage, profile, platform

    async def execute(self, actor, target, operation, payload=None):
        kind, owner, subject = target.kind, target.scope, target.subject
        if (
            actor.platform_id != self.platform
            or target.platform != self.platform
            or not owner
            or actor.audience not in ("platform", "customers")
            or not actor.principal_id
            or not actor.account_id
        ):
            raise PermissionError
        candidates = []
        if actor.audience == "platform" and owner == "platform":
            candidates.append(("platform", actor.permissions))
        if owner == actor.account_id:
            candidates.append(("personal", actor.permissions))
        if (
            actor.audience == "customers"
            and self.profile in ("hybrid", "collaborative")
            and owner in actor.workspaces
        ):
            candidates.append(("workspace", actor.workspaces[owner][1]))
        areas = [
            area
            for area, grants in candidates
            if kind in KINDS[area] and f"{area}.{kind}.{operation}" in grants
        ]
        if len(areas) != 1:
            raise PermissionError
        area = areas[0]
        db = self.storage
        await db.require_current(actor)
        if kind in ("operators", "members") and operation in (
            "suspend",
            "restore",
            "remove",
        ):
            if (
                not subject
                or (kind == "operators" and operation == "remove")
                or subject == actor.principal_id
            ):
                raise PermissionError
            return await self.change_membership(actor, area, owner, subject, operation)
        if kind == "workspaces" and operation == "create" and not subject:
            if (
                not isinstance(payload, dict)
                or set(payload) != {"name", "account"}
                or not payload["account"]
            ):
                raise ValueError
            name = self.name({"name": payload["name"]})
            member = await db.membership("customers", "account", payload["account"])
            if not member["value"]["active"]:
                raise PermissionError
            workspace = uuid4().hex
            value = dict(member["value"])
            value["workspaces"] = {
                **value["workspaces"],
                workspace: [name, ["workspace.overview.read"]],
            }
            await db.update_member(actor, "customers", member, value)
            return {"id": workspace, "revision": 1}
        if kind == "sessions":
            if operation not in (
                "list",
                "read",
                "logout",
                "logout-all",
                "forget",
                "forget-all",
            ):
                raise PermissionError
            return await db.sessions(actor, subject, operation)
        if kind == "access-policies" and not subject:
            record = await db.get(area, owner, kind, "enrollment")
            if operation == "read":
                required = record is None or record["value"]["approvalRequired"]
                return {
                    "fields": {"Approval required": "Yes" if required else "No"},
                    "approvalRequired": required,
                }
            if (
                operation == "save"
                and isinstance(payload, dict)
                and set(payload) == {"approvalRequired"}
                and type(payload["approvalRequired"]) is bool
            ):
                return await db.save(
                    actor,
                    area,
                    owner,
                    kind,
                    "enrollment",
                    record["revision"] if record else 0,
                    dict(payload),
                )
            raise PermissionError
        if operation == "list" and not subject:
            rows = await db.rows(area, owner, kind)
            return {
                "items": [
                    {
                        "id": r["id"],
                        "name": r["value"]["name"],
                        "description": r["value"].get("description", ""),
                        "status": r["value"]["status"],
                    }
                    for r in rows
                ]
            }
        if (
            operation == "create"
            and not subject
            and (area, kind)
            in {("workspace", "teams"), ("personal", "agents"), ("platform", "roles")}
        ):
            name = self.name(payload)
            return await db.save(
                actor,
                area,
                owner,
                kind,
                uuid4().hex,
                0,
                dict(name=name, status="active", members=[]),
            )
        if not subject:
            raise PermissionError
        row = await db.get(area, owner, kind, subject)
        if not row:
            raise PermissionError
        value = dict(row["value"])
        if operation == "read":
            fields = {"Name": value["name"], "Status": value["status"]}
            for key in ("members", "permissions", "capabilities"):
                if key in value:
                    fields[key.title()] = ", ".join(value[key])
            return {"fields": fields, "revision": row["revision"]}
        transition = TRANSITIONS.get((area, kind, operation))
        if transition:
            if value["status"] != transition[0]:
                raise PermissionError
            if kind == "delegations":
                party = "sender" if operation == "withdraw" else "recipient"
                if value.get(party) != actor.principal_id:
                    raise PermissionError
            value["status"] = transition[1]
        elif (area, kind, operation) in {
            ("workspace", "teams", "rename"),
            ("platform", "roles", "update"),
        }:
            value["name"] = self.name(payload)
        elif kind == "teams" and operation in ("add-member", "remove-member"):
            if not isinstance(payload, dict) or set(payload) != {"member"}:
                raise ValueError
            member = payload["member"]
            people = set(value["members"])
            if operation == "add-member":
                entry = await db.get(area, owner, "members", member)
                if (
                    not entry
                    or entry["value"]["status"] != "active"
                    or member in people
                ):
                    raise PermissionError
                people.add(member)
            elif member in people:
                people.remove(member)
            else:
                raise PermissionError
            value["members"] = sorted(people)
        else:
            raise PermissionError
        return await db.save(actor, area, owner, kind, subject, row["revision"], value)

    @staticmethod
    def name(payload):
        if (
            not isinstance(payload, dict)
            or set(payload) != {"name"}
            or not isinstance(payload["name"], str)
            or not 0 < len(payload["name"].strip()) <= 512
        ):
            raise ValueError
        return payload["name"].strip()

    async def change_membership(self, actor, area, owner, subject, operation):
        audience = "platform" if area == "platform" else "customers"
        row = await self.storage.membership(audience, "actor", subject)
        data = dict(row["value"])
        if area == "platform":
            if data["active"] != (operation == "suspend"):
                raise PermissionError
            data["active"] = operation == "restore"
        else:
            active = dict(data["workspaces"])
            suspended = dict(data.get("suspended", {}))
            if operation == "restore" and owner in suspended and owner not in active:
                active[owner] = suspended.pop(owner)
            elif operation == "suspend" and owner in active and owner not in suspended:
                suspended[owner] = active.pop(owner)
            elif operation == "remove" and (owner in active or owner in suspended):
                active.pop(owner, None)
                suspended.pop(owner, None)
            else:
                raise PermissionError
            data.update(workspaces=active, suspended=suspended)
        revision = await self.storage.update_member(actor, audience, row, data)
        return {"id": subject, "revision": revision}
