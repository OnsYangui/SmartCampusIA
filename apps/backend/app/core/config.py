import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    """FastAPI runtime settings."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SmartCampus AI API"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"
    database_url: str
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:4b"
    ollama_timeout_seconds: float = Field(default=90, gt=0)
    ollama_temperature: float = Field(default=0.0, ge=0, le=2)  # factual, repeatable
    ollama_num_ctx: int = Field(default=4096, ge=1024)  # prompt + answer window, in tokens
    # T14 : une génération à la fois sur une carte de 6 Go, file courte au-delà.
    llm_max_concurrent: int = Field(default=1, ge=1)
    llm_max_queue: int = Field(default=8, ge=0)
    llm_queue_timeout_seconds: float = Field(default=45, gt=0)
    claim_verification: bool = True  # each sentence of an answer is checked against its source
    ollama_keep_alive: str = "30m"  # how long Ollama keeps the model loaded after a question

    # SA-25 / SA-26 : sessions visiteurs et mémoire temporaire de la conversation
    # Requêtes par minute (T07). Le plafond global tient même si l'adresse est falsifiée.
    rate_limit_sessions_per_ip: int = 10
    rate_limit_sessions_global: int = 60
    rate_limit_chat_per_session: int = 10
    rate_limit_chat_per_ip: int = 30
    rate_limit_chat_global: int = 60
    rate_limit_login_per_ip: int = 10
    rate_limit_login_per_account: int = 5
    session_cookie_name: str = "sc_session"
    session_idle_ttl_minutes: int = 60 * 24  # expire après 24 h d'inactivité
    session_max_lifetime_days: int = 7  # durée de vie maximale, même si le visiteur reste actif
    # E2 : durée de conservation des conversations des visiteurs anonymes, après leur dernière
    # activité (proposition initiale, pas une politique approuvée) ; commande app.retention.
    visitor_retention_days: int = Field(default=30, ge=1)
    # E3-B : le retrait du consentement (anonymisation irréversible) reste éteint tant qu'il n'est
    # pas validé de bout en bout et approuvé.
    consent_withdrawal_enabled: bool = False
    session_max_messages: int = 30  # nombre maximal de messages d'un visiteur par session
    message_max_chars: int = 2000  # taille maximale d'un message
    memory_window_messages: int = 12  # nombre de messages récents donnés à l'agent

    # SA-41 / SA-42 : documents officiels du corpus RAG (fichiers conservés sur disque)
    documents_dir: Path = BACKEND_DIR / "storage" / "documents"
    document_max_bytes: int = Field(default=20 * 1024 * 1024, gt=0)  # 20 Mo par fichier
    embedding_model: str = "bge-m3"  # modèle noté dans la synchronisation (SA-14)

    # SA-43 à SA-46 : indexation (extraction, découpage, embeddings via Ollama, pgvector)
    document_max_pages: int = Field(default=500, gt=0)
    chunk_max_chars: int = Field(default=1200, ge=200)
    chunk_overlap_chars: int = Field(default=150, ge=0)
    embedding_batch_size: int = Field(default=16, ge=1, le=128)
    embedding_timeout_seconds: float = Field(default=120, gt=0)
    indexing_interval_seconds: int = Field(default=60, ge=0)  # 0 : pas d'indexation dans l'API
    indexing_stale_minutes: int = Field(default=30, gt=0)  # « running » abandonnée → relancée

    # SA-70 : dossier d'équivalence (relevés et descriptifs déposés par le candidat, privés)
    equivalences_dir: Path = BACKEND_DIR / "storage" / "equivalences"
    equivalence_max_bytes: int = Field(default=10 * 1024 * 1024, gt=0)  # 10 Mo par fichier
    equivalence_max_pages: int = Field(default=20, gt=0)
    equivalence_max_files: int = Field(default=10, gt=0)  # fichiers par dossier
    equivalence_chunk_chars: int = Field(default=1500, ge=500)  # texte lu par appel au modèle
    equivalence_chunk_lines: int = Field(default=15, ge=1)  # lignes (≈ matières) par appel
    # Lecture d'un relevé : plus longue qu'une réponse du chat (JSON de toutes les matières)
    equivalence_timeout_seconds: float = Field(default=600, gt=0)
    # SA-71 : similarité des contenus (cosinus bge-m3) pour qu'une matière du candidat couvre
    # une matière officielle : entièrement au-dessus du seuil fort, à moitié entre les deux.
    equivalence_strong_similarity: float = Field(default=0.80, gt=0, le=1)
    equivalence_partial_similarity: float = Field(default=0.65, gt=0, le=1)
    # SA-62 : le chat passe par le Router (outils du catalogue + documents) ; false = RAG seul.
    agent_enabled: bool = True
    # SA-63 : garde-fous de l'agent du chat (vérifiés par le Backend avant chaque outil).
    agent_max_tools_per_question: int = Field(default=2, ge=1)  # outils par question
    agent_max_tool_calls_per_minute: int = Field(default=8, ge=1)  # par conversation
    agent_max_identical_calls: int = Field(default=3, ge=1)  # même outil, mêmes arguments
    agent_identical_window_minutes: int = Field(default=10, ge=1)
    agent_confirmation_minutes: int = Field(default=5, ge=1)  # validité d'une confirmation

    # Authentication (SA-28, SA-5): short-lived JWT in an HttpOnly cookie plus a refresh token.
    # Mandatory outside development; in development a random per-process secret is used when
    # the variable is missing (sessions then end whenever the API restarts).
    jwt_secret_key: SecretStr | None = None
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    # None = automatic: Secure cookies everywhere except development (plain http://localhost).
    cookie_secure: bool | None = None
    # Development only: password given to the demonstration accounts by `python -m app.seed`.
    demo_password: SecretStr | None = None

    @model_validator(mode="after")
    def _check_chunking(self) -> Self:
        if self.chunk_overlap_chars * 2 > self.chunk_max_chars:
            raise ValueError("CHUNK_OVERLAP_CHARS must not exceed half of CHUNK_MAX_CHARS")
        return self

    @model_validator(mode="after")
    def _check_authentication(self) -> Self:
        secret = self.jwt_secret_key.get_secret_value() if self.jwt_secret_key else ""
        if secret.startswith("change_me"):
            raise ValueError("JWT_SECRET_KEY still holds the .env.example placeholder")
        if not secret:
            if self.environment != "development":
                raise ValueError("JWT_SECRET_KEY is required outside development")
            self.jwt_secret_key = SecretStr(secrets.token_urlsafe(48))
        elif len(secret) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET_KEY must hold at least {MIN_JWT_SECRET_LENGTH} characters"
            )
        return self

    @property
    def jwt_secret(self) -> str:
        assert self.jwt_secret_key is not None  # guaranteed by the validator
        return self.jwt_secret_key.get_secret_value()

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment != "development"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


class MigrationSettings(BaseSettings):
    """Alembic-only settings, never loaded by the running API."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / "migrations" / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    migration_database_url: str


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_migration_settings() -> MigrationSettings:
    return MigrationSettings()
