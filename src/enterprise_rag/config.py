from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ENTERPRISE_RAG_", env_file=".env", extra="ignore")

    project_root: Path = Path(__file__).resolve().parents[2]
    data_dir: Path | None = None
    config_dir: Path | None = None
    chroma_dir: Path | None = None

    embedding_model: str = "all-MiniLM-L6-v2"
    collection_name: str = "enterprise_chunks"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout: float = 120.0

    top_k: int = 8
    hybrid_alpha: float = 0.65  # weight on semantic vs BM25
    min_confidence: float = 0.35

    @property
    def resolved_data_dir(self) -> Path:
        return self.data_dir or (self.project_root / "data")

    @property
    def resolved_config_dir(self) -> Path:
        return self.config_dir or (self.project_root / "config")

    @property
    def resolved_chroma_dir(self) -> Path:
        return self.chroma_dir or (self.project_root / "storage" / "chroma")

    @property
    def resolved_models_dir(self) -> Path:
        return self.project_root / "models"


settings = Settings()
