#!/usr/bin/env bash
# Run main-project code against a disposable database; leave the main DB untouched.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
umask 077
SOURCE_DB="$(realpath "$ROOT/data/agentchess.sqlite3")"
[[ -f "$SOURCE_DB" ]] || { echo 'Source database missing'; exit 1; }
[[ ! -e "${SOURCE_DB%.sqlite3}.qa.json" ]] || { echo 'Source is already a QA copy; use the main database'; exit 1; }
if [[ -n "${AGENTCHESS_DATA:-}" && "$(realpath "$AGENTCHESS_DATA")" != "$(dirname "$SOURCE_DB")" ]]; then
  echo 'AGENTCHESS_DATA points elsewhere. Use a fresh terminal or unset it; runner uses main data/agentchess.sqlite3.'; exit 1
fi
# run.sh binds 127.0.0.1:8000. Never reuse a running server.
python - <<'PY'
import socket
with socket.socket() as s:
    try: s.bind(('127.0.0.1',8000))
    except OSError as e: raise SystemExit(f'Stop existing local AgentChess first: {e}')
PY
# A fresh target for each invocation. Do not copy a prior isolation marker.
mkdir -p "$ROOT/qa_skill_data"
RUN="$(mktemp -d "$ROOT/qa_skill_data/run_XXXXXXXX")"
REPORT="$ROOT/reports/main_qa/$(basename "$RUN")"
mkdir -p "$REPORT"
export QA_DB="$RUN/agentchess.sqlite3" QA_CONFIRM=isolated-copy QA_URL=http://127.0.0.1:8000
export QA_TEMP_DB="$RUN/untracked.sqlite3" AGENTCHESS_TEMP_DB="$RUN/untracked.sqlite3"
export AGENTCHESS_DATA="$RUN" AGENTCHESS_ADAPTIVE_CONFIG="$ROOT/config/adaptive_learning.json"
export QA_SP_REPORT="$REPORT/skill_profile"
unset QA_SP_DEMO_LOCAL_DB QA_SP_DEMO QA_SP_DEMO_PASSWORD PWDEBUG QA_LONG QA_TIMEOUT AGENTCHESS_SKILL_BENCHMARK AGENTCHESS_SKILL_ENFORCE_P95
# Do not allow synthetic catalogue records already present in the source.
python - "$SOURCE_DB" <<'PY'
import sqlite3,sys
from pathlib import Path
with sqlite3.connect(Path(sys.argv[1]).as_uri()+'?mode=ro',uri=True) as c:
    assert c.execute("SELECT count(*) FROM cdb_sources WHERE origin_path LIKE 'qa_fixture:%'").fetchone()[0]==0, 'Source contains synthetic QA sources'
    assert c.execute("SELECT count(*) FROM task_skills WHERE mapping_source LIKE 'qa_fixture:%'").fetchone()[0]==0, 'Source contains synthetic QA labels'
PY
sha256sum "$SOURCE_DB" > "$REPORT/source_before.sha256"
# Offline source: also record a pre-existing WAL/journal if present.
for f in "$SOURCE_DB-wal" "$SOURCE_DB-journal"; do
  if [[ -f "$f" ]]; then sha256sum "$f" >> "$REPORT/source_before.sha256"; fi
done
pid=''
cleanup(){
  if [[ -n "$pid" ]]; then
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    pid=''
  fi
}
finish(){
  rc=$?
  trap - EXIT
  cleanup
  sha256sum -c "$REPORT/source_before.sha256" | tee "$REPORT/source_after_check.txt" || rc=1
  printf '\nQA database: %s\nReports: %s\nExit status: %s\n' "$QA_DB" "$REPORT" "$rc"
  exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
python scripts/prepare_skill_profile_qa.py --source "$SOURCE_DB" --target "$QA_DB" > "$REPORT/qa_copy.json"
python scripts/audit_learning_data.py --db "$QA_DB" --verify > "$REPORT/audit_before.json"
python -m qa_e2e.skill_profile.prepare_catalogue --db "$QA_DB" --output "$REPORT/catalogue"
status=0
# Existing unit/integration tests access main data only for read/backup; their writes use tmp_path.
python -m pytest tests/ --ignore=tests/e2e -v -rs --html="$REPORT/unit.html" --self-contained-html --junitxml="$REPORT/unit.xml" || status=1
# Run both E2E groups sequentially: original tests before synthetic catalogue creation.
python - <<'PORT'
import socket
with socket.socket() as s:
    try: s.bind(('127.0.0.1',8000))
    except OSError as e: raise SystemExit(f'Port 8000 became occupied: {e}')
PORT
./scripts/run_skill_profile_qa.sh > "$REPORT/server.log" 2>&1 &
pid=$!
python - "$pid" <<'PY'
import urllib.request,json,time,os,sys
for _ in range(120):
    try: os.kill(int(sys.argv[1]),0)
    except OSError: raise SystemExit('QA server exited; see server.log')
    try:
        with urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=2) as r: h=json.load(r)
    except (OSError,ValueError): time.sleep(.5);continue
    if h.get('version')!='0.6.2.1' or not h.get('python_chess') or not h.get('stockfish'):
        raise SystemExit('Unexpected health response: '+str(h))
    print(h);break
else: raise SystemExit('QA server did not become ready; see server.log')
PY
python -m pytest qa_e2e/ --ignore=qa_e2e/skill_profile --browser chromium -v -rs \
  --tracing retain-on-failure --screenshot only-on-failure --output "$REPORT/artifacts_legacy" \
  --html="$REPORT/e2e_legacy.html" --self-contained-html --junitxml="$REPORT/e2e_legacy.xml" || status=1
python -m pytest qa_e2e/skill_profile/ --browser chromium -v -rs \
  --tracing retain-on-failure --screenshot only-on-failure --output "$REPORT/artifacts_profile" \
  --html="$REPORT/e2e_profile.html" --self-contained-html --junitxml="$REPORT/e2e_profile.xml" || status=1
# pytest returns zero on a run with skipped tests. Enforce the acceptance target.
python - "$REPORT/e2e_profile.xml" <<'XML' || status=1
import sys,xml.etree.ElementTree as ET
cases=ET.parse(sys.argv[1]).getroot().findall('.//testcase')
passed=sum(not any(c.find(k) is not None for k in ('failure','error','skipped')) for c in cases)
print(f'Skill profile E2E acceptance: {passed}/{len(cases)} passed; expected 52/52')
if len(cases)!=52 or passed!=52: raise SystemExit(1)
XML
cleanup
python scripts/audit_learning_data.py --db "$QA_DB" --verify > "$REPORT/audit_after.json" || status=1
python scripts/audit_skill_mapping.py --db "$QA_DB" > "$REPORT/mapping_after.json" || status=1
exit "$status"
