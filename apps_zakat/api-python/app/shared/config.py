from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    # Shared secret antar-service (S7) — header X-Internal-Token dari BFF.
    # Wajib (>= 16 karakter) bila APP_ENV=production; kosong di dev = nonaktif.
    internal_api_token: str = ""
    # Direktori file HR (Job Desk, dst.) — named volume `isf-zakat-hr-files` → /data/hr-files.
    jobdesk_repo_dir: str = "/data/hr-files"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
