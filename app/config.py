from functools import lru_cache
from pathlib import Path
import os

from pydantic import BaseModel


class Settings(BaseModel):
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "change-me"
    neo4j_database: str = "neo4j"
    neo4j_max_connection_pool_size: int = 20
    neo4j_connection_timeout_seconds: float = 5.0
    neo4j_connection_acquisition_timeout_seconds: float = 10.0
    neo4j_max_transaction_retry_seconds: float = 15.0
    project_root: Path = Path(__file__).resolve().parents[1]


@lru_cache
def get_settings() -> Settings:
    return Settings(
        neo4j_uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        neo4j_user=os.getenv("NEO4J_USER", "neo4j"),
        neo4j_password=os.getenv("NEO4J_PASSWORD", "change-me"),
        neo4j_database=os.getenv("NEO4J_DATABASE", "neo4j"),
        neo4j_max_connection_pool_size=int(os.getenv("NEO4J_MAX_CONNECTION_POOL_SIZE", "20")),
        neo4j_connection_timeout_seconds=float(os.getenv("NEO4J_CONNECTION_TIMEOUT_SECONDS", "5")),
        neo4j_connection_acquisition_timeout_seconds=float(
            os.getenv("NEO4J_CONNECTION_ACQUISITION_TIMEOUT_SECONDS", "10")
        ),
        neo4j_max_transaction_retry_seconds=float(
            os.getenv("NEO4J_MAX_TRANSACTION_RETRY_SECONDS", "15")
        ),
    )
