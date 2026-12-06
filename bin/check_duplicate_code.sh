#!/usr/bin/env bash
# Checks src/ and test/ for duplicate code with arid, each tree on its own,
# printing each one's summary and its largest duplicate groups; fails when
# either holds any.
set -Eeu

if [ "${1:-}" = "-h" ]; then
  cat <<'EOF'
Usage: bin/check_duplicate_code.sh [TREE...]

Runs arid, through uvx, on each TREE (default: src test) on its own, so
code and tests are judged apart. For each it prints arid's summary, then
its 10 largest duplicate groups, each with where every copy is, and
writes every group to reports/arid/TREE.txt and reports/arid/TREE.json.
Exits 1 when any TREE holds a duplicate group; exits with arid's own
status, printing its output, when arid fails to scan.

uvx pins only arid itself, so its dependencies resolve as PyPI stood at
ARID_EXCLUDE_NEWER; move it forward together with ARID_VERSION.

A block arid must not compare goes between '# arid: disable' and
'# arid: enable' comment lines.

Options:
  -h    Show this help

Examples:
  bin/check_duplicate_code.sh
  bin/check_duplicate_code.sh test
EOF
  exit 0
fi

readonly ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly ARID_VERSION="2.2.4"
readonly ARID_EXCLUDE_NEWER="2026-11-01T00:00:00Z"
readonly REPORTS="${ROOT}/reports/arid"

check_tree() {
  # Runs arid on the tree $1, printing its summary and largest groups;
  # returns 1 when it has duplicates, 0 when none.
  local tree="$1"
  local status=0
  echo "== ${tree}"
  UV_EXCLUDE_NEWER="${ARID_EXCLUDE_NEWER}" uvx "arid@${ARID_VERSION}" "${tree}" \
    --project-root "${ROOT}" --summary-only \
    --report "text=${REPORTS}/${tree}.txt" \
    --report "json=${REPORTS}/${tree}.json" || status=$?
  # 0 is no duplicates and 1 is some; anything else is arid failing to scan.
  if [ "${status}" -gt 1 ]; then
    echo "arid exited ${status} scanning ${tree}" >&2
    exit "${status}"
  fi
  if [ "${status}" -eq 1 ]; then
    echo "The 10 largest groups in ${tree}; every group is in ${REPORTS}/${tree}.txt"
    jq --raw-output '.findings | sort_by(-.lines) | .[:10][] |
      "\(.lines) lines, \(.occurrences) copies:",
      (.locations[] | "  \(.path):\(.start_line)-\(.end_line)")' \
      "${REPORTS}/${tree}.json"
  fi
  return "${status}"
}

cd "${ROOT}"
mkdir -p "${REPORTS}"
trees=("$@")
if [ "${#trees[@]}" -eq 0 ]; then
  trees=(src test)
fi
failed=0
for tree in "${trees[@]}"; do
  check_tree "${tree}" || failed=1
done
exit "${failed}"
