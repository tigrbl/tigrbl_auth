"""Deliver administrator recovery tokens to operator-enrolled mailboxes."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .admin_bootstrap import issue_password_reset_token, user_is_admin

_log = logging.getLogger(__name__)
_DELIVERY_SECONDS = 5
_TOKEN_MINUTES = 15
_Mailbox = Annotated[
    str,
    Field(max_length=254, pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"),
]


class RecoveryMail(BaseModel):
    """Only a trusted deployment secret can bind a user ID to a mailbox."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    host: str = Field(min_length=1)
    port: int = Field(default=465, ge=1, le=65535)
    username: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)
    sender: _Mailbox
    recipients: dict[UUID, _Mailbox] = Field(min_length=1)

    @classmethod
    def load(cls, settings: object) -> RecoveryMail | None:
        path = getattr(settings, "admin_recovery_config_file", None)
        if not path:
            return None
        try:
            return cls.model_validate_json(Path(path).read_bytes())
        except (OSError, ValueError):
            # Validation errors and transport replies can contain sensitive input.
            _log.error("Cannot load administrator recovery mail configuration")
            return None

    def send(self, recipient: str, token: str) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = recipient
        message["Subject"] = "Administrator password reset"
        message.set_content(
            f"Enter this one-time token in the administrator console within {_TOKEN_MINUTES} minutes:\n\n"
            f"{token}\n\nIf you did not request a reset, ignore this email."
        )
        with smtplib.SMTP_SSL(
            self.host,
            self.port,
            timeout=_DELIVERY_SECONDS,
            context=ssl.create_default_context(),
        ) as smtp:
            smtp.login(self.username, self.password.get_secret_value())
            refused = smtp.send_message(
                message, from_addr=self.sender, to_addrs=[recipient]
            )
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)

    async def process_request(self, user: Any, db: Any) -> None:
        # Avoid revealing enrollment through the extra SMTP round trip.
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _DELIVERY_SECONDS
        recipient = self._recipient_for(user)
        if recipient:
            await self._deliver(user, recipient, db)
        else:
            # Release the lookup transaction before waiting out the public response window.
            await db.rollback()
        await asyncio.sleep(max(0, deadline - loop.time()))

    def _recipient_for(self, user: Any) -> str | None:
        if not user_is_admin(user) or not user.is_active:
            return None
        expiry = user.password_reset_expires_at
        if expiry is not None:
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            # Repeated requests within a minute must not replace a just-sent token.
            if expiry > datetime.now(timezone.utc) + timedelta(
                minutes=_TOKEN_MINUTES - 1
            ):
                return None
        return self.recipients.get(UUID(str(user.id)))

    async def _deliver(self, user: Any, recipient: str, db: Any) -> None:
        token = await issue_password_reset_token(
            user=user, minutes_valid=_TOKEN_MINUTES, db=db
        )
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self.send, recipient, token),
                timeout=_DELIVERY_SECONDS,
            )
        except (OSError, ValueError):
            await db.rollback()
            _log.error("Administrator recovery mail delivery failed")
            return
        await db.commit()
