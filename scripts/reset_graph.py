import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.graph.neo4j_repository import Neo4jGraphRepository


def main() -> None:
    repository = Neo4jGraphRepository.from_settings(get_settings())
    try:
        repository.ping()
        repository.reset()
        print("Graph reset completed")
    finally:
        repository.close()


if __name__ == "__main__":
    main()
