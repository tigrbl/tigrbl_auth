import asyncio
from types import SimpleNamespace
from tba_access import AccessAuthority

async def main():
    storage = SimpleNamespace(platform="example")
    port = AccessAuthority(storage=storage, profile="global", platform="example")
    actor = SimpleNamespace(platform_id="example", principal_id="person", account_id="acct",
                            audience="customers", permissions=frozenset())
    resource = SimpleNamespace(platform="example", kind="agents", scope="other", subject="")
    try:
        await port.execute(actor, resource, "list")
    except PermissionError:
        print("Cross-account access denied")
    else:
        raise AssertionError("Expected denial before storage access")

asyncio.run(main())
