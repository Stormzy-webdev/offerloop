"""Write the analysis reply JSON Schema to the frontend, for type generation.

    backend\\.venv\\Scripts\\python -m offerloop.ai.export_schema

scripts/gen_types.ps1 runs this and then json-schema-to-typescript.
tests/test_schema.py fails if the committed file is out of date.
"""

from __future__ import annotations

import json

from ..paths import PROJECT_ROOT
from .schema import SCHEMA_VERSION, reply_json_schema

SCHEMA_FILE = PROJECT_ROOT / "frontend" / "src" / "api" / "analysis.schema.json"


def schema_file_text() -> str:
    schema = {"title": "AnalysisReply", "x-schema-version": SCHEMA_VERSION, **reply_json_schema()}
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    SCHEMA_FILE.write_text(schema_file_text(), encoding="utf-8")
    print(f"Wrote {SCHEMA_FILE.relative_to(PROJECT_ROOT)}")
