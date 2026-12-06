#!/bin/sh
# Approach 1 - run the three containers by hand (no Compose file).
# Usage:  DH_USER=your-dockerhub-username sh scripts/manual-deploy.sh
# Every command below is the same one you would type yourself; they are in a
# script only so you can repeat the demo quickly.
set -e
: "${DH_USER:?Set DH_USER to your Docker Hub username}"
TAG="${IMAGE_TAG:-1.0}"

echo "== 1. network, volumes, secrets"
podman network exists swiftship-net  || podman network create swiftship-net
podman volume  exists swiftship-pgdata || podman volume create swiftship-pgdata
podman volume  exists swiftship-logs   || podman volume create swiftship-logs
if ! podman secret exists db_password; then
  printf '%s' "${DB_PASSWORD:-ChangeMe-Str0ng-DbPass}" | podman secret create db_password -
fi
if ! podman secret exists jwt_secret; then
  openssl rand -hex 32 | tr -d '\n' | podman secret create jwt_secret -
fi

echo "== 2. database"
podman run -d --name db --network swiftship-net \
  -e POSTGRES_DB=swiftship \
  -e POSTGRES_USER=swiftship \
  -e POSTGRES_PASSWORD_FILE=/run/secrets/db_password \
  --secret db_password \
  -v swiftship-pgdata:/var/lib/postgresql/data \
  --health-cmd "pg_isready -U swiftship -d swiftship" --health-interval 5s --health-retries 10 \
  "docker.io/$DH_USER/swiftship-db:$TAG"

echo "== 3. wait until the database is healthy"
until [ "$(podman healthcheck run db >/dev/null 2>&1 && echo ok)" = "ok" ]; do sleep 2; done

echo "== 4. backend"
podman run -d --name backend --network swiftship-net -p 5000:5000 \
  -e DB_HOST=db -e DB_PORT=5432 -e DB_NAME=swiftship -e DB_USER=swiftship \
  -e DB_PASSWORD_FILE=/run/secrets/db_password \
  -e SECRET_KEY_FILE=/run/secrets/jwt_secret \
  -e COOKIE_SECURE=false \
  --secret db_password --secret jwt_secret \
  -v swiftship-logs:/app/logs \
  --cap-drop=ALL --security-opt no-new-privileges \
  "docker.io/$DH_USER/swiftship-backend:$TAG"

echo "== 5. frontend"
podman run -d --name frontend --network swiftship-net -p 8080:8080 \
  --cap-drop=ALL --security-opt no-new-privileges \
  "docker.io/$DH_USER/swiftship-frontend:$TAG"

echo
echo "Done.  App: http://localhost:8080   API: http://localhost:5000/api/health"
echo "Demo users:  podman exec backend python seed_demo.py"
