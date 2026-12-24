#!/usr/bin/env bash
# Pulls the newest published image, and runs a script or a command from it (AD-689-2), with its
# arguments, output and exit status:
#
#   run-from-image.sh script <name> [arguments]     runs the image's tools/<name>.sh on this machine
#   run-from-image.sh command <name> [arguments]    runs the image's command <name> in a new container
#   run-from-image.sh tokenless <name> [arguments]  does the same, but gives the command no token, and
#                                                   exits with 2 when it can't start it
#   run-from-image.sh folder <command> [arguments]  runs any command, such as make, in a new container,
#                                                   on the folder this script is called from
#
# Keep it small, since anything here can be older than the image.
set -euo pipefail

kind="$1"
name="$2"
shift 2

# A tokenless command can use 1 for an answer, so 2 says that it never started.
not_started_status=1
[[ "$kind" != tokenless ]] || not_started_status=2

# What Docker prints goes to stderr, so stdout holds only what the script or the command prints.
published_image=ghcr.io/nimbusscale-org/software-factory-sfe:latest
if ! docker pull "$published_image" >&2; then
  echo "Couldn't pull the image $published_image, so $name wasn't started." >&2
  exit "$not_started_status"
fi
# The name can move to a newer image at any time, so everything below uses the ID.
image_id="$(docker image inspect --format '{{.Id}}' "$published_image")" || exit "$not_started_status"

if [[ "$kind" == script ]]; then
  cache="${XDG_CACHE_HOME:-$HOME/.cache}/software-factory"
  # It's never removed here, since bash reads a script from its file while it runs.
  folder="$cache/$image_id"
  if [[ ! -d "$folder" ]]; then
    mkdir -p "$cache"
    (
      container=""
      # In the same folder as the final one, since a rename is one step only within a file system.
      copy="$(mktemp --directory "$cache/copy-XXXXXXXXXX")"
      clean_up() {
        rm -rf "$copy"
        [[ -z "$container" ]] || docker rm "$container" >/dev/null || true
      }
      trap clean_up EXIT
      container="$(docker create "$image_id")"
      docker cp "$container:/factory/tools" "$copy/tools" >&2
      # The rename fails when another command made the folder meanwhile, and its copy is as good.
      if ! error="$(mv --no-target-directory "$copy" "$folder" 2>&1)" && [[ ! -d "$folder" ]]; then
        echo "$error" >&2
        exit 1
      fi
    )
  fi
  SFE_PULLED_IMAGE="$image_id" exec bash "$folder/tools/$name.sh" "$@"
fi

# Docker takes this shell's place, so it gets each signal itself and passes it to the container.
# --init is needed too, since a container's first process ignores a signal it has no handler for.
run_container() {
  exec docker run --rm --init --env "SFE_UID=$(id -u)" "$@"
}

if [[ "$kind" == folder ]]; then
  # It gets no token, since the command runs a project's code (AD-7). The folder has the same path in
  # the container, so a path the command prints opens on this machine too.
  volumes=(--volume="$PWD:$PWD")
  # In a git worktree, .git is a file that points to a folder of the main checkout, and git fails
  # without that folder.
  if [[ -f .git ]]; then
    git_folder="$(git rev-parse --path-format=absolute --git-common-dir)"
    volumes+=(--volume="$git_folder:$git_folder")
  fi
  run_container \
    --interactive \
    "${volumes[@]}" \
    --workdir="$PWD" \
    --env "SFE_COMMAND=$name" \
    "$image_id" \
    "$@"
fi

if [[ "$kind" == tokenless ]]; then
  # The image doesn't work for root (TR-689-1), and would end with 1.
  if [[ "$(id -u)" == 0 ]]; then
    echo "$name can't run as root. Run it as another user." >&2
    exit "$not_started_status"
  fi
  # The command can run code that isn't the factory's, such as a web page's (AD-7).
  run_container --env "SFE_COMMAND=/opt/sfe/venv/bin/$name" "$image_id" "$@"
fi

docker_args=()
for part in name email; do
  if ! value="$(git config --get "user.$part")"; then
    echo "git has no user.$part set. Set it with: git config --global user.$part <$part>" >&2
    exit 1
  fi
  docker_args+=(--env "GIT_AUTHOR_${part^^}=$value" --env "GIT_COMMITTER_${part^^}=$value")
done
# On its own line, since a failure inside export wouldn't stop this script.
GH_TOKEN="$(gh auth token)"
export GH_TOKEN
# --env with a name and no value keeps the token off the command line, where other users of the
# machine could see it.
run_container \
  --workdir=/factory \
  --env "SFE_COMMAND=/opt/sfe/venv/bin/$name" \
  --env GH_TOKEN \
  "${docker_args[@]}" \
  "$image_id" \
  "$@"
