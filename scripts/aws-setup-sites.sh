#!/bin/bash
# Run on the temporary EC2 instance. This stage needs no Sail key.
set -euo pipefail
PROJECT=/home/ubuntu/final-project-ai-agent
cd "$PROJECT"
test -f .runtime/bootstrap.ok
mkdir -p .runtime/logs
trap 'touch .runtime/site-setup.failed' ERR
tar -xzf .runtime/incoming/project.tgz
chmod +x scripts/repo-run
./scripts/repo-run uv sync --locked --python /usr/bin/python3
./scripts/repo-run uv run --offline pytest -q --basetemp=.runtime/pytest-tmp
SHOP_IMAGE=am1n3e/webarena-verified-shopping@sha256:3e8cb9b945ea9b1c94ab26dba53e8d12dd0406abbf4bf686fd3bb2b6a5908feb
FORUM_IMAGE=am1n3e/webarena-verified-reddit@sha256:0594908059a03e5f610005689440a95c05e776e734006197c7b1eba12734cb46
docker pull "$SHOP_IMAGE" > .runtime/logs/shop-pull.log 2>&1 &
SHOP_PULL=$!
docker pull "$FORUM_IMAGE" > .runtime/logs/forum-pull.log 2>&1 &
FORUM_PULL=$!
FAILED=0
wait "$SHOP_PULL" || FAILED=1
wait "$FORUM_PULL" || FAILED=1
test "$FAILED" = 0
if docker container inspect webarena-verified-shopping >/dev/null 2>&1; then
    docker start webarena-verified-shopping
else
    docker run -d --name webarena-verified-shopping --restart unless-stopped \
        -p 127.0.0.1:7770:80 -p 127.0.0.1:7771:8877 "$SHOP_IMAGE"
fi
if docker container inspect webarena-verified-reddit >/dev/null 2>&1; then
    docker start webarena-verified-reddit
else
    docker run -d --name webarena-verified-reddit --restart unless-stopped \
        -p 127.0.0.1:9999:80 -p 127.0.0.1:9998:8877 "$FORUM_IMAGE"
fi
docker image inspect "$SHOP_IMAGE" "$FORUM_IMAGE" \
    --format '{{json .RepoDigests}}' > .runtime/docker-image-digests.jsonl
touch .runtime/site-setup.ok
echo SITE_CONTAINERS_STARTED
