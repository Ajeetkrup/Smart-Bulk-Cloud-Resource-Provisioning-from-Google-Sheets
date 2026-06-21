from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    groq_api_key: str
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"
    llm_model: str = "qwen/qwen3-32b"
    llm_confidence_threshold: float = 0.75
    session_ttl_seconds: int = 7200
    log_level: str = "INFO"

    model_config = {"env_file": ".env"}


settings = Settings()
