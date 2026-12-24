# Setting up the app server

A how-to doc: how to set up the server that runs the projects' apps, change its setup, and take an
app off it. The files it installs are in this folder.

The server needs Docker, and ports 22, 80 and 443 open to the internet. Port 80 has to be open too,
since Let's Encrypt can check an address there before it gives a certificate.

## Set the server up

1. Add a DNS record for `*.projects.jjk3.com` that points at the server. The deploy command's
   `DOMAIN` setting, in `deploy.sh`, holds the same domain.
2. On the server, run the setup script as root, from a checkout of this repo:

   ```bash
   sudo bash app-server/set-up-server.sh
   ```

3. In GitHub's settings for the organization nimbusscale-org, under Secrets and variables, then
   Actions, add these three. Open each one to every repo, so a new project needs no setup of its
   own.

   | Name | Kind | Value |
   |---|---|---|
   | `SFE_DEPLOY_KEY` | Secret | The deploy key's private half. |
   | `SFE_DEPLOY_HOST` | Variable | `projects.jjk3.com` |
   | `SFE_DEPLOY_KNOWN_HOSTS` | Variable | `projects.jjk3.com`, a space, and the first two words of `/etc/ssh/ssh_host_ed25519_key.pub` on the server. |

On a new server, the third value changes, since each server has a host key of its own. The apps come
back once each project's deploy workflow runs again.

## Change the setup

After a change to a file in this folder, run the setup script again. It replaces the Caddy
container, so the apps can't be reached for a few seconds.

## Replace the deploy key

The private half is only in GitHub, which never shows it again. So if it's lost, or someone else may
have it, make a new key:

1. Run `ssh-keygen -t ed25519 -N '' -C deploy -f deploy-key`.
2. Put `deploy-key.pub` in this folder, in place of the one here, and run the setup script. The old
   key stops working then.
3. Save the contents of `deploy-key` as the secret `SFE_DEPLOY_KEY`, and delete the file.

## Take an app off the server

Turn the project's deploys off first, or the next one brings the app back. Then run this as root,
with the repo's name in lowercase and without its owner:

```bash
repo=my-app
docker rm --force "app-$repo"
rm "/var/lib/app-server/sites/$repo.caddy"
docker exec caddy caddy reload --config /etc/caddy/Caddyfile
```
