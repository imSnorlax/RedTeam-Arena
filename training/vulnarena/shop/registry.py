import json
from pathlib import Path

VERSION = "1.0.0"
REGISTRY = {row["id"]: row for row in json.loads(Path(__file__).with_name("scenarios.json").read_text())}
