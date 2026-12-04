#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
node_dir="$project_root/.n8n/node-runtime"

if (( EUID == 0 )); then
    printf 'Run this script as your VM user. It uses sudo for apt.\n' >&2
    exit 1
fi

sudo apt-get update
sudo apt-get install -y ca-certificates curl build-essential python3 python3-venv xz-utils

export PATH="$node_dir/bin:$PATH"
if [[ "$(node --version 2>/dev/null || true)" == v24.* ]] && npm --version >/dev/null 2>&1; then
    printf 'Node.js 24 and npm are available.\n'
    exit 0
fi

case "$(dpkg --print-architecture)" in
    amd64) node_arch=x64 ;;
    arm64) node_arch=arm64 ;;
    *)
        printf 'Install Node.js 24 and npm for this architecture, then rerun setup.\n' >&2
        exit 1
        ;;
esac

node_version=v24.23.0
release_url="https://nodejs.org/dist/$node_version"
archive="node-$node_version-linux-$node_arch.tar.xz"
download_dir="$(mktemp -d)"
trap 'rm -f -- "$download_dir/$archive" "$download_dir/SHASUMS256.txt"; rmdir -- "$download_dir"' EXIT

(
    cd -- "$download_dir"
    curl --fail --silent --show-error --location --retry 3 --remote-name "$release_url/SHASUMS256.txt"
    curl --fail --silent --show-error --location --retry 3 --remote-name "$release_url/$archive"
    awk -v archive="$archive" '$2 == archive' SHASUMS256.txt | sha256sum --check
)

mkdir -p -- "$node_dir"
tar -xJf "$download_dir/$archive" -C "$node_dir" --strip-components=1
node --version
npm --version
