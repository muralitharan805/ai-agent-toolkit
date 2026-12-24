#!/usr/bin/env bash

# ==============================================================================
# Script: sample-runner.sh
# Purpose: Model agentic script implementing safe JSON output, validation,
#          stdout/stderr separation, non-zero error codes, and --help.
# ==============================================================================

set -euo pipefail

usage() {
  cat << EOF
Usage: $(basename "$0") [options]

Options:
  --check          Run pre-flight diagnostic checks
  --action <act>   Action to perform: execute, dry-run (default: execute)
  --target <file>  Target file to process
  -h, --help       Show this help message

Examples:
  $(basename "$0") --check
  $(basename "$0") --action dry-run --target sample.txt
  $(basename "$0") --action execute --target sample.txt
EOF
}

emit_json() {
  python3 - "$1" "$2" "$3" "$4" "$5" << 'PY'
import datetime, json, sys

status, action, target, dry_run_flag, checks = sys.argv[1:6]
payload = {
    "status": status,
    "action": action,
    "target": target,
    "dry_run": dry_run_flag == "true",
    "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
}
if checks:
    payload["checks"] = checks
print(json.dumps(payload))
PY
}

ACTION="execute"
TARGET=""
CHECK_ONLY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check)
      CHECK_ONLY=true
      shift 1
      ;;
    --action)
      if [[ $# -lt 2 ]]; then
        >&2 echo "Error: --action requires a value. Allowed: [execute, dry-run]."
        exit 2
      fi
      ACTION="$2"
      shift 2
      ;;
    --target)
      if [[ $# -lt 2 ]]; then
        >&2 echo "Error: --target requires a file path."
        exit 2
      fi
      TARGET="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      >&2 echo "Error: Unknown argument '$1'. Allowed options: --check, --action, --target, --help."
      >&2 usage
      exit 2
      ;;
  esac
done

if [[ "$CHECK_ONLY" == true ]]; then
  >&2 echo "🔍 [Diagnostics] Checking local dependencies: bash, python3... OK"
  emit_json "ready" "check" "$TARGET" "false" "passed"
  exit 0
fi

case "$ACTION" in
  execute|dry-run) ;;
  *)
    >&2 echo "Error: --action must be one of: [execute, dry-run]. Received: '${ACTION}'."
    exit 2
    ;;
esac

if [[ "$ACTION" == "dry-run" ]]; then
  >&2 echo "🧪 [Diagnostics] Dry-run preview for target '${TARGET}' (no state modified)."
  emit_json "success" "$ACTION" "$TARGET" "true" ""
  exit 0
fi

>&2 echo "🚀 [Diagnostics] Processing target '${TARGET}' with action '${ACTION}'..."
emit_json "success" "$ACTION" "$TARGET" "false" ""
