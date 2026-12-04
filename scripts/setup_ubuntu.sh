#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
export PATH="$project_root/.n8n/node-runtime/bin:$PATH"
service_dir="$project_root/microservice"

for command_name in python3 node npm; do
    if ! command -v "$command_name" >/dev/null; then
        printf 'Missing %s. See the Ubuntu prerequisites in README.md.\n' "$command_name" >&2
        exit 1
    fi
done

python3 -m venv "$service_dir/.venv"
"$service_dir/.venv/bin/python" -m pip install \
    -r "$service_dir/requirements.txt" -r "$project_root/requirements-dev.txt"

if [[ ! -e "$service_dir/.env" ]]; then
    (umask 077; cp -- "$service_dir/.env.example" "$service_dir/.env")
fi

npm install --prefix "$project_root/.n8n" --no-save --no-package-lock n8n@2.48.7
