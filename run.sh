#!/usr/bin/env bash
# Start the service. Reads every setting from the environment; see .env.example.
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -m app.server
