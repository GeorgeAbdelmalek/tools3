# Phase 2 - containerizing SwiftShip with Podman

Three containers:

```
 browser ──8080──> frontend (nginx) ──/api──> backend (Flask + gunicorn) ──5432──> db (PostgreSQL)
                                                  :5000 (also published for Postman)      volume: pgdata
```

| Folder | Content |
|---|---|
| `backend/`  | Flask source, `Containerfile`, `entrypoint.sh` |
| `frontend/` | React source, `Containerfile` (multi-stage), `nginx.conf` |
| `database/` | `Containerfile` (PostgreSQL), `init.sql` (schema) |
| `compose.yaml` | all three services, network, volumes, secrets |
| `scripts/` | `manual-deploy.sh` (Approach 1), `cleanup.sh` |

The Phase 1 code was copied here; the only code change is the database: SQLite was replaced by
**PostgreSQL** (needed so the database is its own container). `backend/db.py` picks PostgreSQL
when `DB_HOST` is set and falls back to SQLite otherwise, so local development still works.

## 0. Prerequisites

```bash
brew install podman podman-compose        # macOS
podman machine init && podman machine start   # macOS only, once
podman --version && podman-compose --version
```
You also need a Docker Hub account (`podman login docker.io`).

```bash
export DH_USER=your-dockerhub-username     # used in every command below
```

## 1. Build, tag and push the images

```bash
podman login docker.io

podman build -t docker.io/$DH_USER/swiftship-db:1.0       -f database/Containerfile  database
podman build -t docker.io/$DH_USER/swiftship-backend:1.0  -f backend/Containerfile   backend
podman build -t docker.io/$DH_USER/swiftship-frontend:1.0 -f frontend/Containerfile  frontend

# extra tag so the latest version is easy to pull
for i in db backend frontend; do
  podman tag docker.io/$DH_USER/swiftship-$i:1.0 docker.io/$DH_USER/swiftship-$i:latest
done

# push
for i in db backend frontend; do
  podman push docker.io/$DH_USER/swiftship-$i:1.0
  podman push docker.io/$DH_USER/swiftship-$i:latest
done

podman images | grep swiftship          # compare the sizes
```

(With Compose you can do the same: `echo "DOCKERHUB_USER=$DH_USER" > .env`, then
`podman-compose build` and `podman-compose push`.)

**Apple Silicon note:** images built on an M1/M2/M3 Mac are `arm64`. If the TA runs Intel/Windows,
push a multi-architecture image instead (repeat per image):
```bash
podman build --platform linux/amd64,linux/arm64 --manifest docker.io/$DH_USER/swiftship-backend:1.0 -f backend/Containerfile backend
podman manifest push --all docker.io/$DH_USER/swiftship-backend:1.0 docker://docker.io/$DH_USER/swiftship-backend:1.0
```

Make the three repositories **public** on Docker Hub so the TA can pull them.

## 2. Secrets (no password is written in any file)

```bash
printf '%s' 'Use-A-Strong-Password-Here' | podman secret create db_password -
openssl rand -hex 32 | tr -d '\n'        | podman secret create jwt_secret -
podman secret ls
```
* `db_password` - PostgreSQL password. The database container reads it from
  `POSTGRES_PASSWORD_FILE=/run/secrets/db_password`; the backend reads the same file
  (`DB_PASSWORD_FILE`).
* `jwt_secret` - key that signs the login tokens (`SECRET_KEY_FILE=/run/secrets/jwt_secret`).

Podman mounts each secret as a file inside the container at `/run/secrets/<name>`; it is not an
environment variable and does not appear in `podman inspect`.

## 3. Volumes

| Volume | Mounted at | Holds |
|---|---|---|
| `swiftship-pgdata` (`pgdata` in compose) | `/var/lib/postgresql/data` in `db` | the database files |
| `swiftship-logs` (`backend_logs` in compose) | `/app/logs` in `backend` | the API access log |

Prove persistence (after step 4 or 5, with some data in the app):
```bash
podman rm -f db                       # destroy the database container
# start it again with the same command as before (same volume) -> users and orders are still there
```

## 4. Approach 1 - without Compose

Either run `DH_USER=$DH_USER sh scripts/manual-deploy.sh`, or type the commands yourself
(this is what the script does):

```bash
# network + volumes
podman network create swiftship-net
podman volume create swiftship-pgdata
podman volume create swiftship-logs

# 1) database (no published port: only containers on the network can reach it)
podman run -d --name db --network swiftship-net \
  -e POSTGRES_DB=swiftship -e POSTGRES_USER=swiftship \
  -e POSTGRES_PASSWORD_FILE=/run/secrets/db_password \
  --secret db_password \
  -v swiftship-pgdata:/var/lib/postgresql/data \
  docker.io/$DH_USER/swiftship-db:1.0

# 2) backend (waits for the database by itself, then creates the tables)
podman run -d --name backend --network swiftship-net -p 5000:5000 \
  -e DB_HOST=db -e DB_PORT=5432 -e DB_NAME=swiftship -e DB_USER=swiftship \
  -e DB_PASSWORD_FILE=/run/secrets/db_password \
  -e SECRET_KEY_FILE=/run/secrets/jwt_secret \
  --secret db_password --secret jwt_secret \
  -v swiftship-logs:/app/logs \
  --cap-drop=ALL --security-opt no-new-privileges \
  docker.io/$DH_USER/swiftship-backend:1.0

# 3) frontend (nginx forwards /api to the container named "backend")
podman run -d --name frontend --network swiftship-net -p 8080:8080 \
  --cap-drop=ALL --security-opt no-new-privileges \
  docker.io/$DH_USER/swiftship-frontend:1.0

podman ps
podman exec backend python seed_demo.py       # demo courier / customer / admin
```
Open **http://localhost:8080**.

Stop it with `sh scripts/cleanup.sh` (add `--all` to delete volumes, network and secrets).

## 5. Approach 2 - with Compose

```bash
echo "DOCKERHUB_USER=$DH_USER" > .env        # image names
podman secret ls                              # db_password and jwt_secret must exist (step 2)
podman-compose up -d --build
podman-compose ps
podman-compose exec backend python seed_demo.py       # demo courier / customer / admin
```
Open **http://localhost:8080**. Stop: `podman-compose down` (volumes are kept;
`podman-compose down -v` deletes them).

`compose.yaml` defines the 3 services, the `swiftship-net` network, the two volumes, the two
external secrets, ports, environment variables, health checks and start order
(`db` healthy -> `backend` -> `frontend`).

## 6. Verify that the containers talk to each other

(With Compose use the container names shown by `podman ps` instead of `db` / `backend`,
or `podman-compose exec <service> ...`.)

```bash
# frontend container -> backend container (through nginx)
curl http://localhost:8080/api/health            # {"status":"ok"}

# backend container -> database container
podman exec db psql -U swiftship -d swiftship -c '\dt'               # tables exist
podman exec backend python -c "import db; c=db.connect(); print(c.execute('SELECT count(*) AS n FROM users').fetchone())"

# end to end: create something in the browser, then read it from the database
podman exec db psql -U swiftship -d swiftship -c 'SELECT id, email, role FROM users;'
podman exec db psql -U swiftship -d swiftship -c 'SELECT id, status, courier_id FROM orders;'

# the database is NOT reachable from the host (no published port)
nc -zv localhost 5432                             # connection refused - good

# secrets are files, not environment variables
podman exec backend ls /run/secrets
podman exec backend env | grep -i -E "password|secret"      # only the *_FILE paths
podman logs backend | tail                                  # gunicorn running
```
Then use the app: log in as the demo customer, create an order, log in as admin, assign it to the
courier, log in as the courier, accept it and mark it delivered.

## 7. Best practices used (talking points)

* **Small images** - `python:3.12-slim`, `node:22-alpine`, `postgres:16-alpine`, `nginx-unprivileged:alpine`.
* **Multi-stage frontend build** - Node is only used to build; the final image is nginx + static files.
* **Only what is needed** - `pip install --no-cache-dir`, `npm ci`, `.dockerignore` (no `venv`, `node_modules`, tests, local DB).
* **Layer caching** - dependency files are copied and installed before the source code.
* **Non-root** - backend runs as user `app`; nginx image is the *unprivileged* one (port 8080).
* **Least privilege** - `--cap-drop=ALL` and `no-new-privileges` on backend and frontend.
* **Database not exposed** - no published port; reachable only on the Podman network.
* **Secrets** - passwords and the JWT key come from Podman secrets, never from the image or git.
* **Production server** - gunicorn instead of the Flask development server.
* **Health checks** and start order in Compose.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `secret db_password: no such secret` | create the secrets (step 2) before running |
| Backend keeps restarting, "password authentication failed" | the volume was created with an old password: `podman rm -f db && podman volume rm swiftship-pgdata`, then start again |
| Port 5000 already in use on macOS | System Settings -> General -> AirDrop & Handoff -> turn off *AirPlay Receiver* |
| nginx: `host not found in upstream "backend"` | start the backend container first and give it exactly the name `backend` |
| `short-name resolution` prompt | the image names already start with `docker.io/`; use full names |
| Login works but you are logged out on refresh | open the app through http://localhost:8080 (same origin), not through another host name |
