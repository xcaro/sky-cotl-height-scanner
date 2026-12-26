#!/bin/sh
set -eu

root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
if [ -x "$root/.venv/bin/sky-height" ]; then
    exec "$root/.venv/bin/python" -m sky_height "$@"
fi
exec uv run --locked --project "$root" python -m sky_height "$@"
