from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"

    # Downstream
    api_python_base_url: str = "http://localhost:8000"
    # Reporting service (dashboard + report read/aggregation) — service terpisah
    report_api_base_url: str = "http://localhost:8011"
    # Shared secret antar-service (S7) — dikirim sebagai header X-Internal-Token ke
    # api-python & report-api. Wajib (>= 16 karakter) bila APP_ENV=production.
    internal_api_token: str = ""

    # Batas ukuran file upload (byte) — env UPLOAD_MAX_BYTES (default 10 MB)
    upload_max_bytes: int = 10 * 1024 * 1024

    # Identity (live lookup ke api-python)
    identity_timeout: float = 3.0

    # Session & CORS
    session_secret: str = "dev-secret-change-me"
    cors_origin: str = "http://localhost:5173"
    # Umur maksimum session sejak login (absolut) — env SESSION_MAX_AGE_SECONDS
    session_max_age_seconds: int = 8 * 3600
    # Idle timeout — env SESSION_IDLE_TIMEOUT_SECONDS
    session_idle_timeout_seconds: int = 30 * 60
    # TTL cache roles/branch per user sebelum dibaca ulang dari identity store
    session_profile_ttl_seconds: int = 60

    # Rate limit login gagal per (username, IP) — env LOGIN_RATE_LIMIT_MAX
    login_rate_limit_max: int = 5
    # Batas kedua per username saja (semua IP) — env LOGIN_RATE_LIMIT_USER_MAX (0 = mati)
    login_rate_limit_user_max: int = 20
    login_rate_limit_window_seconds: int = 15 * 60

    # Auth
    auth_providers: str = "password,google"
    isf_auth_database_url: str = ""

    webauthn_origins: str = ""
    webauthn_rp_name: str = "ISF Wakaf"

    # Google OAuth (empty = provider disabled)
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_url: str = "http://localhost:7000/api/auth/google/callback"
    google_allowed_domains: str = "ihsansolusi.co.id"
    google_allowed_emails: str = ""

    # Seed akun demo (ADMIN/FINANCE.*, password lemah) saat tabel users kosong.
    # Hanya berlaku bila BUKAN production DAN flag ini true — env SEED_DEV_USERS.
    seed_dev_users: bool = False

    # Web Push
    vapid_public_key: str = ""
    vapid_private_key: str = Field(default="", repr=False)
    vapid_subject: str = ""
    push_poll_seconds: int = 60
    # Host layanan push resmi yang boleh dituju (allowlist, koma; `*.` = subdomain). Env PUSH_ALLOWED_HOSTS.
    push_allowed_hosts: str = (
        "fcm.googleapis.com,*.push.apple.com,updates.push.services.mozilla.com,"
        "*.push.services.mozilla.com,*.notify.windows.com"
    )
    # Batas perangkat (subscription) per user — env PUSH_MAX_DEVICES_PER_USER
    push_max_devices_per_user: int = 10

    @property
    def push_enabled(self) -> bool:
        return all(value.strip() for value in (
            self.vapid_public_key, self.vapid_private_key, self.vapid_subject,
        ))

    # Frontend
    frontend_base_url: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def enabled_providers(self) -> set[str]:
        return {p.strip() for p in self.auth_providers.split(",") if p.strip()}

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origin.split(",") if o.strip()]


settings = Settings()
