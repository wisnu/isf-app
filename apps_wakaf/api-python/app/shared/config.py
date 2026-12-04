from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    # Shared secret antar-service (S7) — header X-Internal-Token dari BFF.
    # Wajib (>= 16 karakter) bila APP_ENV=production; kosong di dev = nonaktif.
    internal_api_token: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
