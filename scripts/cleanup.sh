#!/bin/sh
# Stops and removes the manual containers. Add --all to also delete the data (volumes),
# the network and the secrets.
podman rm -f frontend backend db 2>/dev/null || true
if [ "$1" = "--all" ]; then
  podman volume rm swiftship-pgdata swiftship-logs 2>/dev/null || true
  podman network rm swiftship-net 2>/dev/null || true
  podman secret rm db_password jwt_secret 2>/dev/null || true
fi
echo "cleaned"
