"""Print the OpenAPI document of the API on stdout (``make openapi`` writes it to openapi.json).

Keys are sorted and the output ends with a newline, so the committed file only changes
when the API changes.
"""

import json
import sys

from autocab.app import create_app


def main() -> None:
    document = create_app().openapi()
    sys.stdout.write(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
