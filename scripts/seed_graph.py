import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.graph.neo4j_repository import Neo4jGraphRepository
from app.graph.seed import GraphSeeder


def main() -> None:
    settings = get_settings()
    repository = Neo4jGraphRepository.from_settings(settings)
    try:
        repository.ping()
        result = GraphSeeder(repository, Path(settings.project_root) / "data").seed()
        for message in result["messages"]:
            print(message)
    finally:
        repository.close()


if __name__ == "__main__":
    main()
