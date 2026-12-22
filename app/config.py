from pydantic_settings import BaseSettings, SettingsConfigDict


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

    @property
    def local_media_enabled(self) -> bool:
        return (
            self.allow_local_media
            and self.frontend_url in {"http://127.0.0.1:5500", "http://localhost:5500"}
            and self.api_url in {"http://127.0.0.1:8000", "http://localhost:8000"}
            and self.database_hostname in {"127.0.0.1", "localhost", "postgres"}
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()
