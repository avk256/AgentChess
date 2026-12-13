#!/usr/bin/env bash
# Intentionally populate one persistent local student account using real UI actions.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${QA_DB:?Set QA_DB to the exact local database used by the running server}"
export QA_DB="$(realpath "$QA_DB")"
export QA_URL="${QA_URL:-http://127.0.0.1:8000}"
export AGENTCHESS_DATA="${AGENTCHESS_DATA:-$(dirname "$QA_DB")}"
export QA_SP_DEMO=1
if [[ -z "${QA_SP_DEMO_PASSWORD:-}" ]]; then
  read -rsp 'Password for test_profile: ' QA_SP_DEMO_PASSWORD
  printf '\n'
  export QA_SP_DEMO_PASSWORD
fi
: "${QA_SP_DEMO_PASSWORD:?Password must not be empty}"
mkdir -p reports
# No --headed, tracing, video or --showlocals: credentials must not enter test artifacts.
python -m pytest qa_e2e/skill_profile/demo_profile.py --browser chromium -v -s -rs \
  --html=reports/skill_profile_demo.html --self-contained-html
