#!/usr/bin/env bash
# The deploy command: puts the newest image a project's repo published in place of the version of
# its app that runs on the app server (TR-773-1). sshd runs it for whoever connects with the deploy
# key, whatever command they give:
#
#   ssh deploy@<server> <owner>/<repo> <<< "$TOKEN"
#
# TOKEN is a GitHub token that can read the repo's image.
set -euo pipefail
# So that a-z below means only those 26 letters.
export LC_ALL=C

OWNER=nimbusscale-org
DOMAIN=projects.jjk3.com
PORT=8080
SECONDS_TO_START=30

fail() {
  echo "$1" >&2
  exit 1
}

# sshd puts here the command that was asked for, which anyone with the key can write (TR-773-4).
# The repo's name becomes part of a hostname, which allows only these characters.
repo="${SSH_ORIGINAL_COMMAND:-}"
repo="${repo,,}"
if [[ ! "$repo" =~ ^"$OWNER"/([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)$ ]]; then
  fail "Give a repo of $OWNER as the only argument, such as $OWNER/my-app. Its name can have only letters, digits and hyphens."
fi
name="${BASH_REMATCH[1]}"
image="ghcr.io/$repo:latest"
container="app-$name"
address="$name.$DOMAIN"

token=""
IFS= read -r -t 30 token || true
[[ -n "$token" ]] || fail "Give a GitHub token on standard input."

# docker login saves the token in this folder, which goes when the command ends (TR-773-5).
DOCKER_CONFIG="$(mktemp --directory)"
export DOCKER_CONFIG
trap 'rm -rf "$DOCKER_CONFIG"' EXIT

# One deploy at a time, so two of them can't both replace the same container.
exec 9<"$HOME/sites"
flock 9

docker login ghcr.io --username deploy --password-stdin <<<"$token" >/dev/null 2>&1 ||
  fail "GitHub's container registry refused the token."
docker pull --quiet "$image" || fail "Couldn't pull $image."

old_image="$(docker container inspect --format '{{.Image}}' "$container" 2>/dev/null || true)"
docker rm --force "$container" >/dev/null 2>&1 || true
# With no limit, Docker keeps everything a container ever logs.
docker run --detach --name "$container" --network apps --restart unless-stopped \
  --security-opt no-new-privileges --log-opt max-size=10m --log-opt max-file=3 \
  --env "PORT=$PORT" "$image" >/dev/null || fail "Couldn't start $image."

# Only the old image, not `docker image prune`, since other work on the machine has images too.
new_image="$(docker container inspect --format '{{.Image}}' "$container")"
if [[ -n "$old_image" && "$old_image" != "$new_image" ]]; then
  docker image rm "$old_image" >/dev/null 2>&1 || true
fi

deadline=$((SECONDS + SECONDS_TO_START))
until docker exec caddy nc -z -w 1 "$container" "$PORT" 2>/dev/null; do
  if ((SECONDS >= deadline)); then
    docker logs --tail 20 "$container" >&2 || true
    fail "The app didn't accept connections on port $PORT within $SECONDS_TO_START seconds. Its last log lines are above."
  fi
  sleep 1
done

site="$HOME/sites/$name.caddy"
wanted="$address {
	reverse_proxy $container:$PORT
}"
if [[ "$(cat "$site" 2>/dev/null || true)" != "$wanted" ]]; then
  echo "$wanted" >"$site"
  docker exec caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1 || {
    # Otherwise the next deploy would take the address as set up.
    rm -f "$site"
    fail "Caddy refused the address $address."
  }
fi

echo "$repo runs at https://$address"
