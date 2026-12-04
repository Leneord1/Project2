#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
export PATH="$project_root/.n8n/node-runtime/bin:$PATH"
n8n_bin="$project_root/.n8n/node_modules/.bin/n8n"
log_path="$project_root/linkedin_run_log.csv"

if [[ ! -x "$n8n_bin" ]]; then
    printf 'Run bash scripts/setup_ubuntu.sh before starting n8n.\n' >&2
    exit 1
fi

if [[ ! -s "$log_path" ]]; then
    printf '%s\n' 'timestamp,route,status,confidence,min_confidence,dry_run,model,draft' >> "$log_path"
fi

cd -- "$project_root"
export N8N_RESTRICT_FILE_ACCESS_TO="$project_root"
export N8N_LISTEN_ADDRESS=127.0.0.1
exec "$n8n_bin" start
