import re

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


LOCAL_ORIGINS = {"http://127.0.0.1:5500", "http://localhost:5500"}
LIVE_ORIGINS = {"https://emberlylife.net", "https://www.emberlylife.net"}
LOCAL_APIS = {"http://127.0.0.1:8000", "http://localhost:8000"}


class Settings(BaseSettings):
    database_hostname: str
    database_port: str
    database_password: str
    database_name: str
    database_username: str

    secret_key: str
    algorithm: str
    access_token_expire_minutes: int

    email_username: str
    email_password: str
    resend_api_key: str

    frontend_url: str = "http://127.0.0.1:5500"
    api_url: str = "http://127.0.0.1:8000"

    allow_local_media: bool = False
    require_live_settings: bool = False

    @model_validator(mode="after")
    def validate_live_settings(self):
        # Live URLs enable outbound mail even without REQUIRE_LIVE_SETTINGS.
        if self.browser_origins == LIVE_ORIGINS and self.resend_api_key not in ("", "disabled"):
            if (not re.fullmatch(r"re_[A-Za-z0-9_.-]{15,}", self.resend_api_key)
                    or self.resend_api_key in (self.database_password, self.secret_key, self.email_password)):
                raise ValueError("Configure a dedicated Resend sending key.")
        if self.require_live_settings and (
            self.browser_origins != LIVE_ORIGINS
            or self.allow_local_media
            or self.resend_api_key.strip() in {"", "disabled"}
            or not self.secret_key.strip()
            or self.access_token_expire_minutes <= 0
        ):
            raise ValueError("Invalid production configuration. Check URLs, media, JWT and mail settings.")
        return self

    @property
    def browser_origins(self) -> set[str]:
        if self.api_url in LOCAL_APIS and self.frontend_url in LOCAL_ORIGINS:
            return LOCAL_ORIGINS
        if self.api_url == "https://api.emberlylife.net" and self.frontend_url in LIVE_ORIGINS:
            return LIVE_ORIGINS
        return set()

    @property
    def local_media_enabled(self) -> bool:
        return (
            self.allow_local_media
            and self.browser_origins == LOCAL_ORIGINS
            and self.database_hostname in {"127.0.0.1", "localhost", "postgres"}
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        hide_input_in_errors=True,
        extra="ignore"
    )


settings = Settings()
