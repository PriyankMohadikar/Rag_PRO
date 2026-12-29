from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = ""
    supabase_url: str = ""
    supabase_secret_key: str = ""
    storage_bucket: str = "folio-documents"
    # Used only when Supabase Storage isn't configured, for local work.
    local_storage_dir: Path = BACKEND_DIR / ".storage"

    groq_api_key: str = ""
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    jina_api_key: str = ""

    # Groq counts its daily free limit per model, so rewriting uses a different one from answering.
    groq_answer_model: str = "openai/gpt-oss-120b"
    groq_rewrite_model: str = "openai/gpt-oss-20b"
    openrouter_model: str = "openrouter/free"
    gemini_model: str = "gemini-3.8-flash"
    llm_timeout_s: float = 25.0

    # Set to an Ollama model, such as qwen3:4b-instruct-2507-q4_K_M, to write every answer on this computer.
    # The services above are then not used for answers at all. Search still uses Gemini's embeddings.
    local_llm_model: str = ""
    local_llm_url: str = "http://localhost:11434/v1"
    # Loading the model and reading the passages can take a while without a graphics card.
    local_llm_timeout_s: float = 180.0

    embedding_model: str = "gemini-embedding-2"
    # Must match vector(768) in the database schema.
    embedding_dimensions: int = 768

    rerank_provider: str = "flashrank"
    # On 32 passages this used about 0.16 s of CPU against 3.8 s for MiniLM-L-12, with the same top results.
    # Render's free server has a tenth of a CPU, so that is the difference between two seconds and forty.
    rerank_model: str = "ms-marco-TinyBERT-L-2-v2"
    model_cache_dir: Path = BACKEND_DIR / ".models"
    # Uploads wait here while they are read, so a 100 MB file never has to fit in memory.
    temp_dir: Path = BACKEND_DIR / ".uploads"

    # Supabase's free plan takes 50 MB per file, so larger ones are stored in parts (see providers/storage.py).
    max_upload_mb: int = Field(default=100, le=180)
    max_pages: int = 500
    # All visitors' uploads together. Supabase's free plan stores 1 GB, and other apps may share the project.
    max_stored_mb: int = 700
    upload_ttl_hours: int = 24
    max_uploads_per_session: int = 5

    # Passages taken from each search, sent to the reranker, and shown to the language model.
    lane_size: int = 20
    rerank_size: int = 20
    context_size: int = 5
    # How many of the best passages bring along the ones before and after them in the same section.
    neighbour_size: int = 2
    history_turns: int = 1
    cache_threshold: float = 0.95

    # Per network address. Groq allows about 100 free requests a day in total.
    questions_per_minute: int = 8
    questions_per_day: int = 40
    uploads_per_day: int = 20
    # How many proxies in front of the API add to X-Forwarded-For. The visitor's address is read that many
    # places from the end, because everything before it can be made up. 0 ignores the header.
    trusted_proxies: int = 0

    cors_origins: str = "http://localhost:5173"

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
