# KHTN01/config/settings.py
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Retrieval weights
    # ALPHA  = graph_connectivity weight
    # BETA   = entity_coverage weight
    # vector = 1 - ALPHA - BETA
    ALPHA: float = 0.35
    BETA: float = 0.30
    SIM_THRESHOLD: float = 0.65
    COV_THRESHOLD: float = 0.45

    # Knowledge graph relations
    ALLOWED_RELATIONS: List[str] = Field(
        default_factory=lambda: [
            "IS_A",
            "TYPE_OF",
            "PART_OF",
            "COMPOSED_OF",
            "HAS_PROPERTY",
            "HAS_FUNCTION",
            "HAS_STATE",
            "REQUIRES",
            "NEEDS",
            "CAUSES",
            "RESULTS_IN",
            "CHANGES_TO",
            "USES",
            "APPLIES_TO",
            "AFFECTS",
            "INFLUENCES",
            "COMPARES_WITH",
            "CONTRASTS_WITH",
            "OCCURS_IN",
            "LOCATED_IN",
            "EXAMPLE_OF",
            "DEFINED_AS",
            "RELATED_TO",
        ]
    )

    # API Keys
    GEMINI_API_KEY: Optional[str] = None

    # Database
    NEO4J_URI: Optional[str] = "bolt://localhost:7687"
    NEO4J_USER: Optional[str] = "neo4j"
    NEO4J_PASSWORD: Optional[str] = "password"

    MILVUS_HOST: Optional[str] = "localhost"
    MILVUS_PORT: Optional[int] = 19530

    MINIO_ENDPOINT: Optional[str] = None
    MINIO_ACCESS_KEY: Optional[str] = None
    MINIO_SECRET_KEY: Optional[str] = None

    REDIS_HOST: Optional[str] = None
    REDIS_PORT: Optional[int] = None

    # Models
    EMBEDDING_MODEL: Optional[str] = None
    GENERATIVE_MODEL: Optional[str] = "gemini-1.5-flash"
    EMBEDDING_DIM: Optional[int] = None

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
