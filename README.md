# Software License Obligation Planner

The job of this synthetic lab is preparing evidence for a human release review. Given a component inventory, alternative terms, and evidence references, it explains which allowed alternative was selected and creates an artifact-specific checklist for notices and source-index records.

## Run offline

Python 3.10+, standard library only. From this repository root:

```sh
python3 planner.py policy.json inventory.json
python3 demo.py
python3 -m unittest discover -v
```

The CLI exits **0** for ready-for-review, **1** for blocked on missing evidence or no permitted alternative, and **2** for unsupported or invalid input. The demo prints one ready report and two intentional blockers.

## Rules and evidence

The only grammar is `TERM`, `A AND B`, `A OR B`, and parentheses, with `AND` binding more tightly. Terms are exact uppercase identifiers declared in the synthetic policy. `AND` unions the obligations and required evidence kinds; `OR` lets the planner choose one fully policy-allowed branch. Unknown terms and overly complex expressions are rejected across all branches. The planner caps alternatives and nesting.

Available evidence maps a kind such as `attribution` to a supplied record ID. When multiple allowed branches exist, the planner chooses the one with fewest missing evidence kinds, then fewest obligations, then lexical term order. Every branch's disallowed terms and missing evidence are retained in the explanation. A checklist record groups by artifact, component and action and shows what evidence exists or is still needed. Shared action IDs within a conjunction union the evidence requirements so one notice does not discard a prerequisite.

## Interview demo

Point to the OR branch on `example-view`: the attribution alternative already has its evidence. Then inspect `example-theme`: via AND, both the attribution and change-summary record must be present for its single notice. Remove the queue source-index entry and the worker artifact now has a specific evidence blocker. Compare that report with the case where no branch is permitted and no actionable checklist is generated.

## Scope

All terms, artifacts, inventories and evidence IDs are fictional. This is **not** an SPDX expression parser, actual license interpretation, compliance certification, or legal advice. It cannot verify the referenced evidence contents, substitute for human review, compare versions, fetch source or approve a release. AI-assisted portfolio code, tested against synthetic fixtures only.

### Streaming CI mode (Linux/macOS or WSL)

`python3 ci_gate.py policy.json --max-seconds 60` reads stdin as JSON Lines.
Each complete line has exactly `request_id` (unique 1–64 character identifier) and
`inventory`; the gate flushes a JSON decision while stdin is still open.
Input limit: 128 requests, 64 KiB per line, up to 300 seconds. Close stdin to finish.
Use the individual `passed` field as the per-request gate. Exit 0 means every
decision passed, 1 means at least one block, and 2 means invalid input/configuration
or an incomplete stream. Good decisions do not erase earlier blocks.

The runner's trusted policy is loaded once; CI may stream a fresh component inventory after every build. A result describes completeness under the abstract rules, not legal approval: the producer still has to verify evidence IDs and the organization still reviews notices.

Run `python3 -m unittest -v test_ci_gate` to exercise the CLI with a real producer
that writes and flushes each request before EOF. Baseline one-shot commands are unchanged.

### Hosted verification

[GitHub Actions run 50228557524](https://github.com/KALAISELVISENTHILKUMAR/software-license-obligation-planner/actions/runs/50228557524) ran the planner and JSON Lines gate on a GitHub-hosted Linux runner. It checks ready and missing-evidence decisions before EOF, and rejects malformed evidence requests. This is event-driven repository CI, not an always-on service or an assessment of legal compliance. Only fictional repository inputs are included in this workflow.
