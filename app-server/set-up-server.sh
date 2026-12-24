#!/usr/bin/env bash
# Sets up the app server, or brings it up to date with this folder. It's safe to run again. Run it
# as root, on a machine that has Docker, from a checkout of this repo:
#
#   sudo bash app-server/set-up-server.sh
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
installed=/opt/app-server
# The deploy user's home.
state=/var/lib/app-server

((EUID == 0)) || { echo "Run this as root." >&2; exit 1; }

systemctl enable --now docker

# sshd runs a key's command through the user's shell, so the shell has to be a real one. A password
# of * matches nothing, so only a key gets in.
if ! id deploy >/dev/null 2>&1; then
  useradd --system --home-dir "$state" --no-create-home --shell /bin/bash --password '*' deploy
fi
usermod --append --groups docker deploy

# Root owns everything here but sites/, so the deploy user can't change what its key runs
# (TR-773-3).
install -d -o root -g root -m 755 "$installed" "$state" "$state/.ssh"
install -d -o deploy -g deploy -m 755 "$state/sites"
install -o root -g root -m 755 "$here/deploy.sh" "$installed/deploy.sh"
install -o root -g root -m 644 "$here/Caddyfile" "$installed/Caddyfile"
printf 'restrict,command="%s" %s\n' "$installed/deploy.sh" "$(cat "$here/deploy-key.pub")" |
  install -o root -g root -m 644 /dev/stdin "$state/.ssh/authorized_keys"

docker network inspect apps >/dev/null 2>&1 || docker network create apps >/dev/null

# The volumes keep the certificates when the container is replaced. Let's Encrypt limits how often
# it gives out the same one.
docker pull --quiet caddy:2
docker rm --force caddy >/dev/null 2>&1 || true
docker run --detach --name caddy --network apps --restart unless-stopped \
  --log-opt max-size=10m --log-opt max-file=3 \
  --publish 80:80 --publish 443:443 --publish 443:443/udp \
  --volume "$installed/Caddyfile:/etc/caddy/Caddyfile:ro" \
  --volume "$state/sites:/etc/caddy/sites:ro" \
  --volume caddy-data:/data --volume caddy-config:/config \
  caddy:2 >/dev/null
sleep 3

echo
echo "Caddy: $(docker container inspect --format '{{.State.Status}}, restarted {{.RestartCount}} times' caddy)"
echo "Docker starts with the server: $(systemctl is-enabled docker)"
echo "The deploy user: $(id deploy)"
echo "What sshd allows it:"
sshd -T -C user=deploy,host=localhost,addr=127.0.0.1 |
  grep -E '^(pubkeyauthentication|authorizedkeysfile|allowusers|allowgroups|denyusers|denygroups|forcecommand) '
echo "Done."
