#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
export PATH="$project_root/.n8n/node-runtime/bin:$PATH"
service_dir="$project_root/microservice"
python_bin="$service_dir/.venv/bin/python"
n8n_bin="$project_root/.n8n/node_modules/.bin/n8n"

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

for command_name in python3 node npm curl; do
    command -v "$command_name" >/dev/null ||
        fail "Missing $command_name. See the Ubuntu prerequisites in README.md."
done

[[ -x "$python_bin" ]] || fail "Python virtual environment is missing. Run bash scripts/setup_ubuntu.sh."
[[ -x "$n8n_bin" ]] || fail "Project-local n8n is missing. Run bash scripts/setup_ubuntu.sh."
[[ -r "$service_dir/.env" ]] || fail "microservice/.env is missing or unreadable. Check the Ubuntu setup."
[[ -w "$project_root" ]] || fail "The project directory must be writable for the workflow CSV log."
log_path="$project_root/linkedin_run_log.csv"
if [[ -e "$log_path" && ! -w "$log_path" ]]; then
    fail "linkedin_run_log.csv must be writable by the n8n user."
fi

"$python_bin" --version
"$python_bin" -m pip check
"$python_bin" -c 'import fastapi, httpx, openai, pytest, uvicorn'
node --version
npm --version
"$n8n_bin" --version
printf 'Ubuntu environment checks passed.\n'
