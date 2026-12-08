#!/usr/bin/env bash
# Build the static demo and force-push it to the gh-pages branch (GitHub Pages serves that branch).
# Usage: scripts/deploy_pages.sh   (from the repo root, with push access to origin)
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
"$PY" scripts/build_pages.py --out web
remote=$(git remote get-url origin)
rev=$(git rev-parse --short HEAD)
tmp=$(mktemp -d)
cp -r web/. "$tmp/"
cd "$tmp"
git init -q -b gh-pages
git add -A
git -c user.name="$(git -C "$OLDPWD" config user.name)" -c user.email="$(git -C "$OLDPWD" config user.email)" \
  commit -q -m "Static demo build from master@$rev"
git push -q -f "$remote" gh-pages
echo "pushed gh-pages (build of $rev)"
rm -rf "$tmp"
