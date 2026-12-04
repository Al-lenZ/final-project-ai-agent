#!/bin/bash
# EC2-only bootstrap. No API keys or AWS credentials belong in cloud-init.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
PROJECT=/home/ubuntu/final-project-ai-agent
mkdir -p "$PROJECT/.runtime/downloads" "$PROJECT/.runtime/bin" "$PROJECT/.runtime/tmp"
trap 'touch "$PROJECT/.runtime/bootstrap.failed"' ERR
apt-get update -qq
apt-get install -y -qq docker.io python3 python3-venv git curl rsync zstd
systemctl enable --now docker
usermod -aG docker ubuntu
curl --fail --location --retry 3 https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb \
    -o "$PROJECT/.runtime/downloads/google-chrome.deb"
apt-get install -y -qq "$PROJECT/.runtime/downloads/google-chrome.deb"
python3 -m venv "$PROJECT/.runtime/bootstrap"
PIP_CACHE_DIR="$PROJECT/.runtime/pip-cache" TMPDIR="$PROJECT/.runtime/tmp" \
    "$PROJECT/.runtime/bootstrap/bin/pip" install --disable-pip-version-check uv==0.12.8
ln -s ../bootstrap/bin/uv "$PROJECT/.runtime/bin/uv"
chown -R ubuntu:ubuntu "$PROJECT"
touch "$PROJECT/.runtime/bootstrap.ok"
