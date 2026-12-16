from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://fcip:fcip_dev_password@localhost:5432/fcip"

    jwt_secret_key: str = "change-me-dev-secret-do-not-use-in-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_hours: int = 8
    session_idle_timeout_minutes: int = 30

    login_lockout_max_attempts: int = 5
    login_lockout_minutes: int = 15

    # TRD §12.2 requires the refresh cookie to be Secure. Chrome/Firefox accept
    # Secure cookies on http://localhost; Safari doesn't, so set COOKIE_SECURE=false
    # for local dev in Safari only.
    cookie_secure: bool = True

    # Comma-separated browser origins allowed to call the API (the Vite dev server by default).
    # Must be an explicit list (no "*") because the refresh cookie is sent with credentials.
    cors_origins: str = "http://localhost:5173"

    # Optional narrative provider (FR-906). Leave the endpoint empty to run fully offline: the
    # deterministic template draft is then used and labelled as such. Any OpenAI-compatible
    # chat-completions endpoint works; the key comes from the environment, never from code.
    narrative_llm_endpoint: str = ""
    narrative_llm_api_key: str = ""
    narrative_llm_model: str = ""
    narrative_llm_timeout_seconds: int = 30

    # Optional Model Lab LLM auto-suggest provider (metadata + max 5 sample rows only).
    # When empty, falls back to narrative_llm_* if configured, otherwise deterministic heuristics.
    lab_llm_endpoint: str = ""
    lab_llm_api_key: str = ""
    lab_llm_model: str = ""
    lab_llm_timeout_seconds: int = 20

    # Directory where multi-table raw uploads are persisted for deterministic re-join.
    lab_storage_dir: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
