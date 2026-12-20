"""Internal Tigrbl operations and bindings to a caller-owned transaction."""

from inspect import signature
from types import SimpleNamespace

from sqlalchemy.ext.asyncio import async_sessionmaker
from tigrbl import database_from_context, makeOp, payload_from_context


def durable_op(operation, *, read=False):
    async def handler(ctx):
        payload = payload_from_context(ctx)
        for field in ("tenant_id", "principal_id", "platform_instance_id", "owner"):
            if field in payload and (
                payload[field] is None or not str(payload[field]).strip()
            ):
                raise ValueError(f"{field} required")
        return await operation(database_from_context(ctx), **payload)

    handler.__name__ = operation.__name__
    return makeOp(
        alias=operation.__name__,
        handler=handler,
        extra={"owner_layer": "030-storage-runtime"},
        expose_routes=False,
        expose_rpc=False,
        expose_method=True,
        tx_scope="read_only" if read else "read_write",
        **({"persist": "skip"} if read else {}),
    )


def bind_operations(db, specs, functions, **scope):
    """Bind only explicitly registered operations. Fixed scope cannot be overridden."""
    handlers = {op.alias: op.handler for spec in specs for op in spec.ops}

    def bind(function):
        handler = handlers[function.__name__]
        params = signature(function)
        public = params.replace(
            parameters=[
                p
                for name, p in params.parameters.items()
                if name != "session" and name not in scope
            ]
        )

        async def invoke(*args, **kwargs):
            payload = public.bind(*args, **kwargs).arguments
            if isinstance(db, async_sessionmaker):
                async with db.begin() as session:
                    return await handler(
                        {"db": session, "payload": {**payload, **scope}}
                    )
            return await handler({"db": db, "payload": {**payload, **scope}})

        return invoke

    return SimpleNamespace(**{f.__name__: bind(f) for f in functions})
