#!/usr/bin/env bash
# Rule data's single source of truth is the project's rules folder (Rules workstream).
# Copies every *.json from it into app/rules, then runs the tests.
set -euo pipefail
SRC="${1:-/mnt/project-files/rules/}"
cp "$SRC"/*.json "$(dirname "$0")/../app/rules/"
cd "$(dirname "$0")/.." && python -m pytest -q
