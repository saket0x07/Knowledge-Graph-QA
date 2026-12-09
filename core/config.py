from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "KnowledgeGraph-RAG"
    
    # Neo4j Settings (defaults for Neo4j Desktop)
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "password"

    # OpenRouter Settings
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "openai/gpt-4o-mini"

    # Quota & Rate-Limit Settings
    RPM_LIMIT: int = 30
    TPM_LIMIT: int = 40000
    RPD_LIMIT: int = 1000

    # Cache Settings
    CACHE_TTL_SECONDS: int = 3600
    CACHE_MAX_SIZE: int = 512

    # Hybrid Retrieval Settings
    ENABLE_BM25_RRF: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
