from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
import smtplib

from fastapi import status

from app.core.exceptions import AppException
from app.modules.admin.configs.secure_schemas import SmtpInternalConfig

SMTP_NOT_CONFIGURED = "SMTP_NOT_CONFIGURED"
SMTP_SEND_FAILED = "SMTP_SEND_FAILED"


def build_verification_code_email(
    *,
    from_email: str,
    from_name: str,
    to_email: str,
    subject: str,
    template: str,
    code: str,
    minutes: int,
) -> EmailMessage:
    message = EmailMessage()
    message["From"] = f"{from_name} <{from_email}>" if from_name else from_email
    message["To"] = to_email
    message["Subject"] = subject
    body = (
        template
        .replace("{{code}}", code)
        .replace("{{minutes}}", str(minutes))
        .replace("{code}", code)
        .replace("{minutes}", str(minutes))
    )
    message.set_content(body)
    return message


@dataclass(frozen=True)
class SmtpRuntimeConfig:
    enabled: bool
    host: str
    port: int
    username: str
    password: str
    from_email: str
    from_name: str
    use_tls: bool
    use_ssl: bool
    timeout_seconds: int
    code_subject: str
    code_template: str

    @classmethod
    def from_internal(cls, config: SmtpInternalConfig) -> "SmtpRuntimeConfig":
        return cls(
            enabled=config.enabled,
            host=config.host,
            port=config.port,
            username=config.username,
            password=config.password,
            from_email=config.from_email,
            from_name=config.from_name,
            use_tls=config.use_tls,
            use_ssl=config.use_ssl,
            timeout_seconds=config.timeout_seconds,
            code_subject=config.code_subject,
            code_template=config.code_template,
        )


class SmtpMailer:
    def __init__(self, config: SmtpRuntimeConfig) -> None:
        self.config = config

    def assert_configured(self) -> None:
        missing = [
            name
            for name, value in {
                "host": self.config.host,
                "username": self.config.username,
                "password": self.config.password,
                "from_email": self.config.from_email,
            }.items()
            if not value
        ]
        if not self.config.enabled or missing:
            raise AppException(
                SMTP_NOT_CONFIGURED,
                "SMTP config is not fully configured",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def send_verification_code(
        self,
        *,
        to_email: str,
        code: str,
        minutes: int,
    ) -> None:
        self.assert_configured()
        message = build_verification_code_email(
            from_email=self.config.from_email,
            from_name=self.config.from_name,
            to_email=to_email,
            subject=self.config.code_subject,
            template=self.config.code_template,
            code=code,
            minutes=minutes,
        )
        smtp_cls = smtplib.SMTP_SSL if self.config.use_ssl else smtplib.SMTP
        try:
            with smtp_cls(
                self.config.host,
                self.config.port,
                timeout=self.config.timeout_seconds,
            ) as client:
                if self.config.use_tls and not self.config.use_ssl:
                    client.starttls()
                if self.config.username or self.config.password:
                    client.login(self.config.username, self.config.password)
                client.send_message(message)
        except AppException:
            raise
        except Exception as exc:
            raise AppException(
                SMTP_SEND_FAILED,
                "Failed to send SMTP verification email",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc
