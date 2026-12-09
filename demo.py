"""Run a compact, synthetic notice-preparation matrix."""
from copy import deepcopy
import json
from pathlib import Path

from planner import evaluate, read

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    policy = read(root / "policy.json")
    inventory = read(root / "inventory.json")
    missing = deepcopy(inventory)
    missing["artifacts"][1]["components"][0]["evidence"] = {}
    prohibited = deepcopy(inventory)
    prohibited["artifacts"][0]["components"][1]["terms"] = "DEMO-RESTRICTED"
    outputs = {name: evaluate(policy, dataset) for name, dataset in (
        ("ready", inventory), ("missing-source", missing), ("disallowed-branch", prohibited)
    )}
    print(json.dumps(outputs, indent=2, sort_keys=True))
