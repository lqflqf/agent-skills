#!/bin/sh
# Create the start files of an eval in the current directory.
# Usage: fixture.sh empty|legacy|monorepo|poetry|project|website SETUP_SCRIPT
set -eu

case "${1:-}" in
empty) exit 0 ;;
legacy)
    git init -q .
    printf 'idna>=3\n' >requirements.txt
    printf 'import idna\n\n\ndef encode(name):\n    return idna.encode(name)\n' >app.py
    ;;
monorepo)
    git init -q .
    printf '{"name": "shop", "private": true}\n' >package.json
    mkdir -p web
    printf 'console.log("shop");\n' >web/index.js
    printf '#!/bin/sh\nexit 0\n' >.git/hooks/commit-msg
    chmod +x .git/hooks/commit-msg
    ;;
poetry)
    git init -q .
    cp -R /evals/fixtures/poetry/. .
    ;;
project) uv run --quiet --script "$2" new . --name demo >/dev/null ;;
website)
    git init -q .
    printf '<!doctype html>\n<title>Home</title>\n' >index.html
    ;;
*)
    echo "Usage: fixture.sh empty|legacy|monorepo|poetry|project|website SETUP_SCRIPT" >&2
    exit 2
    ;;
esac
git add -A
output=$(git commit -m "start" 2>&1) || {
    echo "$output" >&2
    exit 1
}
