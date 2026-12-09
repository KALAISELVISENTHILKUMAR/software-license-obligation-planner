"""Synthetic release obligation planning; not an SPDX parser or legal advice."""
import argparse
import json
from pathlib import Path
import re
import sys

TOKEN = re.compile(r"[A-Z][A-Z0-9-]{0,47}|[()]")
SLUG = re.compile(r"[a-z][a-z0-9.-]{0,49}")
RESERVED = {"AND", "OR"}
MAX_OPTIONS = 128


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def obj(value, fields, name):
    need(isinstance(value, dict) and set(value) == set(fields), f"invalid {name} schema")
    return value


def slug(value):
    need(isinstance(value, str) and SLUG.fullmatch(value), "invalid evidence or inventory ID")
    return value


def read(path):
    def pairs(rows):
        d = {}
        for k, v in rows:
            need(k not in d, f"duplicate JSON key {k}")
            d[k] = v
        return d
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs)


def parse(expr, allowed_terms):
    """Convert the small AND/OR grammar into bounded, canonical alternatives."""
    need(isinstance(expr, str) and 1 <= len(expr) <= 2000, "expression missing or too long")
    tokens, pos = [], 0
    while pos < len(expr):
        if expr[pos].isspace():
            pos += 1
            continue
        m = TOKEN.match(expr, pos)
        need(m is not None, f"invalid expression character at index {pos}")
        tokens.append(m.group())
        pos = m.end()
    need(0 < len(tokens) <= 128, "expression empty or too complex")
    pos = 0

    def current():
        return tokens[pos] if pos < len(tokens) else None

    def take():
        nonlocal pos
        t = current()
        need(t is not None, "unexpected end of expression")
        pos += 1
        return t

    def bounded(options):
        need(len(options) <= MAX_OPTIONS, "too many choice branches")
        return options

    def factor(depth):
        need(depth <= 24, "expression nesting limit exceeded")
        t = take()
        if t == "(":
            branches = disjunction(depth+1)
            need(take() == ")", "missing closing parenthesis")
            return branches
        need(t not in RESERVED and t in allowed_terms, f"unknown term or unexpected token {t}")
        return {frozenset({t})}

    def conjunction(depth):
        options = factor(depth)
        while current() == "AND":
            take()
            right = factor(depth)
            combined = set()
            for a in options:
                for b in right:
                    combined.add(a | b)
                    bounded(combined)
            options = combined
        return options

    def disjunction(depth):
        options = conjunction(depth)
        while current() == "OR":
            take()
            options = bounded(options | conjunction(depth))
        return options

    options = disjunction(0)
    need(current() is None, f"unexpected token {current()}")
    return sorted(tuple(sorted(branch)) for branch in options)


def validate_policy(policy):
    terms = obj(policy, ("terms",), "policy")["terms"]
    need(isinstance(terms, dict) and terms, "terms must be an explicit nonempty object")
    for term, rules in terms.items():
        need(TOKEN.fullmatch(term) and term not in RESERVED | {"(", ")"}, "invalid term identifier")
        obj(rules, ("allowed", "obligations"), "term")
        obligations = rules["obligations"]
        need(type(rules["allowed"]) is bool and isinstance(obligations, dict), "invalid term behavior")
        for name, evidence in obligations.items():
            slug(name)
            need(isinstance(evidence, list) and evidence and len({slug(k) for k in evidence}) == len(evidence),
                 "invalid obligation evidence requirements")
    return terms


def recognize_component(terms, spec, location):
    obj(spec, ("id", "terms", "evidence"), "component")
    name, ev = slug(spec["id"]), spec["evidence"]
    need(isinstance(ev, dict), "component evidence must map kinds to IDs")
    for kind, key in ev.items():
        slug(kind)
        slug(key)
    branches = parse(spec["terms"], terms)
    alt = []
    for branch in branches:
        evidence_by_obligation = {}
        for term in branch:
            for action, needed in terms[term]["obligations"].items():
                evidence_by_obligation.setdefault(action, set()).update(needed)
        obligations = {
            name: {"evidence_required": sorted(kinds), "missing": sorted(kinds - ev.keys())}
            for name, kinds in sorted(evidence_by_obligation.items())
        }
        missing = {r for v in obligations.values() for r in v["missing"]}
        alt.append({"terms": list(branch), "disallowed_terms": [x for x in branch if not terms[x]["allowed"]],
                    "missing_evidence": sorted(missing), "obligations": obligations})
    allowed = [b for b in alt if not b["disallowed_terms"]]
    if not allowed:
        return {"id": name, "decision": "blocked-no-allowed-branch", "chosen": None,
                "alternatives": alt}, []
    # Prefer supplied evidence, then fewer obligations, then the lexical tuple of term labels.
    chosen = min(allowed, key=lambda b: (len(b["missing_evidence"]), len(b["obligations"]), b["terms"]))
    checklist = [{
        "artifact": location, "component": name, "action": action,
        "evidence_ids": {k: ev[k] for k in spec["evidence_required"] if k in ev},
        "missing": spec["missing"],
        "status": "missing-evidence" if spec["missing"] else "ready-for-review"
    } for action, spec in chosen["obligations"].items()]
    return {"id": name, "decision": "blocked-missing-evidence" if chosen["missing_evidence"]
            else "ready-for-review", "chosen": chosen, "alternatives": alt}, checklist


def evaluate(policy, inventory):
    terms = validate_policy(policy)
    artifacts = obj(inventory, ("artifacts",), "inventory")["artifacts"]
    need(isinstance(artifacts, list) and artifacts, "artifacts must be nonempty")
    reports, all_ids = [], set()
    for artifact in artifacts:
        obj(artifact, ("id", "components"), "artifact")
        aid, components = slug(artifact["id"]), artifact["components"]
        need(aid not in all_ids, "duplicate artifact")
        all_ids.add(aid)
        need(isinstance(components, list) and components, "components must be nonempty")
        report, checklist, ids = [], [], set()
        for component in components:
            result, tasks = recognize_component(terms, component, aid)
            need(result["id"] not in ids, "duplicate component in artifact")
            ids.add(result["id"])
            report.append(result)
            checklist.extend(tasks)
        reports.append({"id": aid, "components": sorted(report, key=lambda r: r["id"]),
                        "notice_checklist": sorted(checklist, key=lambda r:(r["component"],r["action"]))})
    ready = all(c["decision"] == "ready-for-review" for a in reports for c in a["components"])
    return {"status": "ready-for-review" if ready else "blocked",
            "selection_rule": ["fewest missing evidence kinds", "fewest obligations", "lexical term order"],
            "artifacts": sorted(reports, key=lambda r: r["id"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy")
    parser.add_argument("inventory")
    args = parser.parse_args()
    try:
        report = evaluate(read(args.policy), read(args.inventory))
    except (OSError, TypeError, ValueError, KeyError) as exc:
        print(f"Invalid planning evidence: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report["status"] == "blocked")


if __name__ == "__main__":
    sys.exit(main())
