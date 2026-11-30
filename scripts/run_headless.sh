#!/usr/bin/env bash
set -eo pipefail
exec bash "$(dirname "$0")/run_simulation.sh" gui:=false "$@"
