#!/usr/bin/env bash
set -euo pipefail
stage="$(cd -- "$(dirname -- "$0")" && pwd)"
bash "$stage/launch107.sh"
bash "$stage/score107.sh"
install -m 600 "$stage/posttrain-decisions.json" "$HOME/shopfaq107/v169-targeted-assessment.json"
