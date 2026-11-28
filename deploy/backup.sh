#!/bin/sh
# Run from the deployment root, which contains compose.yml and .env.
# Keep the whole resulting directory private: deployment.env contains secrets.
set -eu
umask 077
test -f compose.yml
test -f .env
stamp=$(date -u +%Y%m%dT%H%M%SZ)
destination="storage/backups/nexus-$stamp"
mkdir -p "$destination"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$destination/database.dump"
cp .env "$destination/deployment.env"
cp compose.yml "$destination/compose.yml"
docker compose config --images > "$destination/images.txt"
tar -czf "$destination/artwork.tar.gz" -C storage artwork
(cd "$destination" && sha256sum database.dump deployment.env compose.yml images.txt artwork.tar.gz > SHA256SUMS)
printf '%s\n' "$destination"
