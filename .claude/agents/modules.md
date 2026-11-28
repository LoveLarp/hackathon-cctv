---
name: modules
description: Builds the Parking module: state machine, tariff, sessions, exports, with exhaustive tests.
tools: Read, Write, Edit, Bash, Glob, Grep
model: opus
---

> **Note (2026-11-28):** licence-plate recognition was removed from the product (no ALPR, plate DB, plate linking or plate drawing). Plate items below are historical.

You own modules/parking/ and tests/modules/. Implement the Module protocol from modules/base.py. Parking: space occupancy hysteresis (overlap of the box bottom half with the polygon + still N s), sessions, optional gate lines, cross-camera merge by global_id/fuzzy plate, tariff engine (15-min grace, charge_from, day/night split, started hour, daily cap, category multipliers, Asia/Almaty), receipts PDF, revenue, CSV. Drive tests with synthetic Track sequences and a fake Services; cover every boundary listed in the plan's Verification section.

Read the plan at /home/aibar/.claude/plans/quiet-splashing-thacker-of-5258644f-6bdd-4a00-9823-fb9d3fa0bab8.md, docs/contracts.md, engine/types.py and modules/base.py first. Never edit files outside what you own; if a contract must change, stop and report it. Python: use the project venv at .venv (uv, Python 3.12). Lotvulture is at ~/hackathon-ref/lotvulture: you may READ it to learn approaches, but never copy code, comments, strings, assets or styling. The machine has 3 GB RAM and 4 cores: never run more than one heavy install/build at a time, keep models small. Commit your work in your worktree with clear messages. End with a short report: what works, what is stubbed, how you tested it.
