#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
base_url=http://127.0.0.1:8000
response_file="$(mktemp)"
trap 'rm -f -- "$response_file"' EXIT

check_response() {
    local expected_status="$1"
    local label="$2"
    local status
    shift 2

    status="$(curl --silent --show-error --noproxy 127.0.0.1 --max-time 30 --output "$response_file" \
        --write-out '%{http_code}' "$@")"
    printf '%s -> HTTP %s\n' "$label" "$status"
    cat -- "$response_file"
    printf '\n\n'
    [[ "$status" == "$expected_status" ]]
}

check_response 200 'GET /health' "$base_url/health"
check_response 200 'POST /linkedin (sample request)' -H 'Content-Type: application/json' \
    --data-binary "@$project_root/microservice/sample_request.json" "$base_url/linkedin"
check_response 400 'POST /linkedin (empty object)' -H 'Content-Type: application/json' \
    --data-binary '{}' "$base_url/linkedin"
