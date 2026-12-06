#!/usr/bin/env bash
# Publishes reports/badges/*.json, which bin/write_badges.py writes, as the
# whole of the badges branch, which the README's badges read through
# shields.io. The branch holds one commit, made anew each time, so its
# files are only ever the latest badges.
set -Eeu

if [ "${1:-}" = "-h" ]; then
  cat <<'EOF'
Usage: bin/publish_badges.sh

Commits every reports/badges/*.json, at the top level, as one commit with
no parent, and force-pushes it to origin's badges branch. It builds the
commit in an index of its own, so neither the working tree, the index nor
the current branch changes. CI runs it on each push to main; it needs a
push to origin to be allowed.

Options:
  -h    Show this help

Example:
  bin/write_badges.py && bin/publish_badges.sh
EOF
  exit 0
fi

readonly ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly BADGES="${ROOT}/reports/badges"

cd "${ROOT}"
scratch="$(mktemp -d)"
trap 'rm -rf "${scratch}"' EXIT
export GIT_INDEX_FILE="${scratch}/index"
# An unmatched glob stays literal, so hash-object fails on it loudly.
for badge in "${BADGES}"/*.json; do
  blob="$(git hash-object -w "${badge}")"
  git update-index --add --cacheinfo "100644,${blob},$(basename "${badge}")"
done
tree="$(git write-tree)"
commit="$(GIT_AUTHOR_NAME="github-actions[bot]" \
  GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com" \
  GIT_COMMITTER_NAME="github-actions[bot]" \
  GIT_COMMITTER_EMAIL="41898282+github-actions[bot]@users.noreply.github.com" \
  git commit-tree "${tree}" -m "Badges of $(git rev-parse HEAD)")"
git push --force origin "${commit}:refs/heads/badges"
