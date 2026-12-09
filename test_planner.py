import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class CliTests(unittest.TestCase):
    def fixtures(self):
        return [json.loads((ROOT / item).read_text(encoding="utf-8"))
                for item in ("policy.json", "inventory.json")]

    def run_cli(self, expected, policy=None, inventory=None):
        p, i = self.fixtures()
        with tempfile.TemporaryDirectory() as temp:
            files = [Path(temp) / "policy.json", Path(temp) / "inventory.json"]
            for path, data in zip(files, (policy if policy is not None else p,
                                         inventory if inventory is not None else i)):
                path.write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.run([sys.executable, "planner.py", *map(str, files)], cwd=ROOT,
                                    capture_output=True, text=True, timeout=10)
        self.assertEqual(expected, result.returncode, result.stderr)
        return result.stderr if expected == 2 else json.loads(result.stdout)

    def find(self, result, component_id):
        return next(c for artifact in result["artifacts"] for c in artifact["components"]
                    if c["id"] == component_id)

    def test_selects_with_evidence_and_merges_and_requirements(self):
        report = self.run_cli(0)
        view = self.find(report, "example-view")
        theme = self.find(report, "example-theme")
        self.assertEqual(view["chosen"]["terms"], ["DEMO-ATTRIBUTION"])
        self.assertEqual(theme["chosen"]["obligations"]["include-notice"]["evidence_required"],
                         ["attribution", "change-summary"])
        self.assertEqual(theme["alternatives"][1]["disallowed_terms"], ["DEMO-RESTRICTED"])

    def test_missing_source_evidence_blocks_and_reports_artifact(self):
        _, i = self.fixtures()
        i["artifacts"][1]["components"][0]["evidence"] = {}
        report = self.run_cli(1, inventory=i)
        action = report["artifacts"][1]["notice_checklist"][0]
        self.assertEqual((action["artifact"], action["missing"]), ("demo-worker", ["source-location"]))

    def test_precedence_and_parenthesized_choice(self):
        _, i = self.fixtures()
        component = i["artifacts"][0]["components"][0]
        component["terms"] = "DEMO-ATTRIBUTION OR DEMO-SOURCE AND DEMO-CHANGES"
        report = self.run_cli(0, inventory=i)
        self.assertEqual(self.find(report, "example-view")["chosen"]["terms"], ["DEMO-ATTRIBUTION"])
        component["terms"] = "(DEMO-ATTRIBUTION OR DEMO-SOURCE) AND DEMO-CHANGES"
        report = self.run_cli(1, inventory=i)
        self.assertEqual(self.find(report, "example-view")["chosen"]["missing_evidence"], ["change-summary"])

    def test_disallowed_only_does_not_create_an_actionable_checklist(self):
        _, i = self.fixtures()
        i["artifacts"][0]["components"][0]["terms"] = "DEMO-RESTRICTED AND DEMO-ATTRIBUTION"
        report = self.run_cli(1, inventory=i)
        self.assertIsNone(self.find(report, "example-view")["chosen"])
        self.assertNotIn("example-view", [x["component"] for x in report["artifacts"][0]["notice_checklist"]])

    def test_deterministic_lexical_tie_break(self):
        _, i = self.fixtures()
        component = i["artifacts"][0]["components"][0]
        component["terms"] = "DEMO-SOURCE OR DEMO-ATTRIBUTION"
        component["evidence"]["source-location"] = "proof-v1"
        first = self.run_cli(0, inventory=i)
        component["terms"] = "DEMO-ATTRIBUTION OR DEMO-SOURCE"
        i["artifacts"].reverse()
        self.assertEqual(first, self.run_cli(0, inventory=i))
        self.assertEqual(self.find(first, "example-view")["chosen"]["terms"], ["DEMO-ATTRIBUTION"])

    def test_invalid_or_unknown_term_rejects_even_with_valid_alternative(self):
        _, i = self.fixtures()
        for expression in ("DEMO-ATTRIBUTION OR UNRECOGNIZED", "DEMO-ATTRIBUTION OR )",
                           "DEMO-ATTRIBUTION + DEMO-SOURCE"):
            with self.subTest(expression=expression):
                i["artifacts"][0]["components"][0]["terms"] = expression
                self.assertTrue(self.run_cli(2, inventory=i))

    def test_branch_limit_fails_closed(self):
        p, i = self.fixtures()
        pairs = []
        for n in range(8):
            left, right = f"A{n}", f"B{n}"
            for term in (left, right):
                p["terms"][term] = {"allowed": True, "obligations": {}}
            pairs.append(f"({left} OR {right})")
        i["artifacts"][0]["components"][0]["terms"] = " AND ".join(pairs)
        self.assertIn("too many choice branches", self.run_cli(2, p, i))

    def test_demo(self):
        out = subprocess.check_output([sys.executable, "demo.py"], cwd=ROOT, text=True, timeout=10)
        self.assertEqual({k: v["status"] for k, v in json.loads(out).items()},
                         {"ready": "ready-for-review", "missing-source": "blocked",
                          "disallowed-branch": "blocked"})


if __name__ == "__main__":
    unittest.main()
