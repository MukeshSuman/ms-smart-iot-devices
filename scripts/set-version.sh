#!/usr/bin/env sh
# Set one version for the engine and the web app, so the dashboard shows the same number for both.
# Usage: scripts/set-version.sh 0.6.0
set -eu

version="${1:-}"
if ! printf '%s' "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$'; then
  echo "Usage: $0 MAJOR.MINOR.PATCH   (for example 0.6.0)" >&2
  exit 1
fi

root="$(cd "$(dirname "$0")/.." && pwd)"

# Engine: the first version line in pyproject.toml is the project's own.
tmp="$(mktemp)"
awk -v v="$version" '!done && /^version = / { print "version = \"" v "\""; done = 1; next } { print }' \
  "$root/services/engine/pyproject.toml" > "$tmp"
cat "$tmp" > "$root/services/engine/pyproject.toml"
rm -f "$tmp"

# Web: npm updates package.json and package-lock.json together.
(cd "$root/apps/web" && npm version "$version" --no-git-tag-version --allow-same-version > /dev/null)

echo "Version set to $version. Add a line to docs/CHANGELOG.md, then commit, push and redeploy."
