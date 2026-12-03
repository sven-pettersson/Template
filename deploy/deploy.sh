#!/usr/bin/env bash
# Deploy a given image tag. Runs on the server in the app directory (/opt/app),
# next to docker-compose.prod.yml, Caddyfile and .env.
#
#   REGISTRY=ghcr.io IMAGE_NAME=owner/repo IMAGE_TAG=v1.2.3 ./deploy.sh
#
# Steps: backup the database, pull images, start, wait until the backend is
# healthy. Exits non-zero (and prints logs) if the new version does not come up.
set -euo pipefail

cd "$(dirname "$0")"

COMPOSE_FILE=docker-compose.prod.yml
KEEP_BACKUPS=${KEEP_BACKUPS:-10}
HEALTH_TIMEOUT=${HEALTH_TIMEOUT:-120}

: "${REGISTRY:?REGISTRY is not set}"
: "${IMAGE_NAME:?IMAGE_NAME is not set}"
: "${IMAGE_TAG:?IMAGE_TAG is not set}"

if [[ ! -f .env ]]; then
  echo "ERROR: .env is missing in $(pwd). Copy .env.production.example and fill it in." >&2
  exit 1
fi

# image.env always describes the last successful deploy. The new values go to
# image.env.next and replace image.env only when the new version is healthy.
printf 'REGISTRY=%s\nIMAGE_NAME=%s\nIMAGE_TAG=%s\n' "$REGISTRY" "$IMAGE_NAME" "$IMAGE_TAG" > image.env.next
compose() { docker compose -f "$COMPOSE_FILE" --env-file .env --env-file image.env.next "$@"; }

echo "==> Deploying $IMAGE_NAME:$IMAGE_TAG"
compose config --quiet

mkdir -p backups
if [[ -n "$(compose ps --status running -q db 2>/dev/null)" ]]; then
  backup="backups/$(date -u +%Y%m%d-%H%M%S)-before-${IMAGE_TAG}.sql.gz"
  echo "==> Backing up the database to $backup"
  compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$backup"
  ls -1t backups/*.sql.gz | tail -n +"$((KEEP_BACKUPS + 1))" | xargs -r rm -f
else
  echo "==> No running database yet, skipping backup"
fi

echo "==> Pulling images"
compose pull --quiet

echo "==> Starting"
compose up -d --remove-orphans

echo "==> Waiting for the backend to become healthy (max ${HEALTH_TIMEOUT}s)"
deadline=$((SECONDS + HEALTH_TIMEOUT))
until [[ "$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q backend)" 2>/dev/null)" == "healthy" ]]; do
  if (( SECONDS >= deadline )); then
    echo "ERROR: backend did not become healthy. Recent logs:" >&2
    compose ps >&2
    compose logs --tail 80 backend >&2
    echo "Roll back with: docker compose -f $COMPOSE_FILE --env-file .env --env-file image.env up -d" >&2
    exit 1
  fi
  sleep 3
done

mv image.env.next image.env
echo "$IMAGE_TAG" > .deployed-tag
docker image prune -f > /dev/null
compose ps
echo "==> Done: $IMAGE_TAG is running"
