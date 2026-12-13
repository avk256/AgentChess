#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${QA_DB:?Set QA_DB to the newly prepared SQLite copy}"
: "${QA_CONFIRM:?Set QA_CONFIRM=isolated-copy}"
QA_DB="$(realpath "$QA_DB")"
export QA_DB
python - <<'PY'
from pathlib import Path
import os
from qa_e2e.skill_profile.helpers.isolation import verify_copy
p=Path(os.environ['QA_DB']);verify_copy(p)
assert p.name=='agentchess.sqlite3', 'QA filename must be agentchess.sqlite3'
PY
export AGENTCHESS_DATA="$(dirname "$QA_DB")"
export AGENTCHESS_TEMP_DB="$AGENTCHESS_DATA/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
printf 'QA database: %s\nQA temporary database: %s\n' "$QA_DB" "$AGENTCHESS_TEMP_DB"
exec ./run.sh
