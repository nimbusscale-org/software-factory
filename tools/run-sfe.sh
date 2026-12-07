#!/usr/bin/env bash
# Starts a run in a new SFE (AD-12), a review of one PR with --review (FR-47), or the planning of
# one PR's draft blueprint with --plan (FR-406-1).
#
#   bash tools/run-sfe.sh [--factory PATH] [--image IMAGE] <owner/name> <issue number>
#   bash tools/run-sfe.sh [--factory PATH] [--image IMAGE] --review <owner/name> <PR number> [--reviewer NAME]
#   bash tools/run-sfe.sh [--factory PATH] [--image IMAGE] --plan <owner/name> <PR number>
#
# --factory mounts the checkout of the factory's repo at PATH at /factory, in place of the image's
# copy, to try a change before building an image. --image picks the image. Without either, the SFE
# runs software-factory-sfe:latest, which the script first builds from origin/main when the image
# is from another commit. --review runs the review command, and --plan the plan command, in place
# of the implementation loop's command. --entrypoint runs another command in the SFE, such as
# pytest.
# --env NAME passes the variable NAME from this command's environment into the SFE, when it's set.
# The other arguments go to the command the SFE runs.
#
# The Claude Code token comes from FACTORY_CLAUDE_CODE_OAUTH_TOKEN in the .env file at the repo's
# root, or in the file FACTORY_ENV_FILE names. The GitHub token comes from `gh auth token`.
# The name in .env isn't the CLAUDE_CODE_OAUTH_TOKEN that Claude Code reads, so a shell that sources
# .env never hands the token to an interactive Claude Code session.
#
# Each run gets a run folder, which holds its transcripts, the list of its roles, run.json with
# what the run used, and the --factory checkout's changes not committed (FR-39). It's made in the
# folder FACTORY_RUNS_FOLDER names in the same file, else in
# ${XDG_DATA_HOME:-~/.local/share}/software-factory/runs. A run of the implementation loop also
# gets a folder named for its run folder with -copies after it, next to it, which holds the copies
# folder the SFE mounts at /home/sfe/copies. The script removes it when the run leaves the copies
# folder empty.
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
image=software-factory-sfe:latest
chosen_image=""
entrypoint=""
other_entrypoint=""
# --review or --plan, when one of them picks the command the SFE runs.
command_flag=""
factory=""
version=""
docker_args=()

while (($# > 0)); do
  case "$1" in
    --factory)
      factory="$(cd "$2" && pwd)"
      version="$(git -C "$factory" rev-parse --short=12 HEAD)-local"
      docker_args+=(--volume "$factory:/factory:ro" --env "FACTORY_VERSION=$version")
      shift 2
      ;;
    --image)
      image="$2"
      chosen_image=1
      shift 2
      ;;
    --review | --plan)
      command_flag="$1"
      entrypoint="/opt/sfe/venv/bin/${1#--}"
      docker_args+=(--entrypoint "$entrypoint")
      shift
      ;;
    --entrypoint)
      entrypoint="$2"
      other_entrypoint=1
      docker_args+=(--entrypoint "$2")
      shift 2
      ;;
    --env)
      docker_args+=(--env "$2")
      shift 2
      ;;
    *)
      break
      ;;
  esac
done

# Each sets the command the SFE runs, so with both, the run folder's name and the command would
# disagree.
if [[ -n "$command_flag" && -n "$other_entrypoint" ]]; then
  echo "Give $command_flag or --entrypoint, not both." >&2
  exit 1
fi

# Read, not sourced, so no other line of the file runs or reaches this shell.
env_file="${FACTORY_ENV_FILE:-$repo_root/.env}"
claude_token="$(sed -n 's/^FACTORY_CLAUDE_CODE_OAUTH_TOKEN=//p' "$env_file" | tail -n 1)"
claude_token="${claude_token%\"}"
claude_token="${claude_token#\"}"
if [[ -z "$claude_token" ]]; then
  echo "$env_file has no FACTORY_CLAUDE_CODE_OAUTH_TOKEN." >&2
  exit 1
fi
github_token="$(gh auth token)"

# The folder that holds the run folders is a setting of this machine, not of a project, so it's in
# .env. A project's software-factory.toml is read in the SFE, after the run folder has to exist.
runs_folder="$(sed -n 's/^FACTORY_RUNS_FOLDER=//p' "$env_file" | tail -n 1)"
runs_folder="${runs_folder%\"}"
runs_folder="${runs_folder#\"}"
if [[ "$runs_folder" == "~/"* ]]; then
  runs_folder="$HOME/${runs_folder#"~/"}"
fi
runs_folder="${runs_folder:-${XDG_DATA_HOME:-$HOME/.local/share}/software-factory/runs}"
# Docker refuses a mount whose path isn't absolute, with an error that doesn't name the setting.
if [[ "$runs_folder" != /* ]]; then
  echo "FACTORY_RUNS_FOLDER in $env_file is $runs_folder, which isn't a full path." \
    "Give one that starts with / or ~/." >&2
  exit 1
fi

# With --factory or --image, the owner chose the factory code, so the image is left as it is
# (FR-101). With --factory, the image can be one built from the checkout's own branch, and a build
# from main would replace it.
if [[ -z "$factory" && -z "$chosen_image" ]]; then
  # The refspec names origin/main, since a clone of one other branch wouldn't update it.
  git -C "$repo_root" fetch --quiet origin +refs/heads/main:refs/remotes/origin/main
  main_commit="$(git -C "$repo_root" rev-parse origin/main)"
  main_version="${main_commit:0:12}"
  image_version="$(docker image inspect --format '{{ index .Config.Labels "software-factory.version" }}' "$image" 2>/dev/null || true)"
  if [[ "$image_version" != "$main_version" ]]; then
    echo "Building the SFE's image from origin/main, at $main_version." >&2
    # To stderr, so what the SFE prints, such as the review command's findings, is all that's on
    # stdout.
    bash "$repo_root/tools/build-sfe.sh" origin/main >&2
  fi
fi

# Meets TR-381-6. Everything below reads the image by its ID, and the SFE starts from it, so the
# image that runs is the one run.json records, even when another call of this script builds a new
# image under the same name meanwhile.
image_id="$(docker image inspect --format '{{.Id}}' "$image")"

# Claude Code in the SFE writes each file as its user, so the files would belong to someone else
# here, and could fail to be written, if the user IDs differed.
image_uid="$(docker image inspect --format '{{ index .Config.Labels "software-factory.sfe-uid" }}' "$image_id")"
if [[ "$image_uid" != "$(id -u)" ]]; then
  echo "The SFE's user in $image has user ID $image_uid, and yours is $(id -u)." \
    "Build the image as yourself with tools/build-sfe.sh." >&2
  exit 1
fi
if [[ -z "$version" ]]; then
  version="$(docker image inspect --format '{{ index .Config.Labels "software-factory.version" }}' "$image_id")"
fi

# The run folder's name says when the run started, which command the SFE ran when it isn't the
# implementation loop's, and what it ran on when the arguments name a repo and an issue or a PR.
read -r started_at run_name < <(date -u '+%Y-%m-%dT%H:%M:%SZ %Y%m%dT%H%M%SZ')
if [[ -n "$entrypoint" ]]; then
  run_name+="-$(basename "$entrypoint")"
fi
if [[ (-z "$entrypoint" || -n "$command_flag") \
  && "${1:-}" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ && "${2:-}" =~ ^[0-9]+$ ]]; then
  run_name+="-${1%%/*}-${1#*/}-$2"
fi
run_folder="$runs_folder/$run_name"
mkdir -p "$runs_folder"
# Without -p, so two runs started in the same second never share a folder. Only the owner can open
# it (FR-91).
mkdir --mode 700 "$run_folder"
mkdir "$run_folder/transcripts"
echo "The run folder is $run_folder" >&2
# Meets FR-44. Python, since it writes the arguments as JSON whatever they hold.
python3 -c '
import json, sys
started_at, version, image, image_id, entrypoint, *arguments = sys.argv[1:]
run = {
    "started_at": started_at,
    "factory_version": version,
    "image": image,
    "image_id": image_id,
    "entrypoint": entrypoint or None,
    "arguments": arguments,
}
print(json.dumps(run, indent=2))
' "$started_at" "$version" "$image" "$image_id" "$entrypoint" "$@" > "$run_folder/run.json"
# Meets FR-45. Files git ignores, such as .env, are left out, since they aren't the factory's.
if [[ -n "$factory" ]]; then
  changes="$run_folder/factory-changes.diff"
  git -C "$factory" diff --binary HEAD > "$changes"
  while IFS= read -r -d '' path; do
    # git diff exits with 1 when the files differ, which they always do here.
    git -C "$factory" diff --binary --no-index /dev/null "$path" >> "$changes" || (($? == 1))
  done < <(git -C "$factory" ls-files --others --exclude-standard -z)
  if [[ ! -s "$changes" ]]; then
    rm "$changes"
  fi
fi
# The workflow writes each role's transcript into the run folder as the role works (FR-40). The SFE
# gets only this run's folder, so no role reads another run's transcripts (TR-21, TR-22).
docker_args+=(
  --volume "$run_folder:/home/sfe/run"
  --env "FACTORY_RUN_FOLDER=$run_name"
)

# The commits the workflow makes carry the owner's git identity.
for part in name email; do
  if ! value="$(git config --get "user.$part")"; then
    echo "git has no user.$part set. Set it with: git config --global user.$part <$part>" >&2
    exit 1
  fi
  docker_args+=(--env "GIT_AUTHOR_${part^^}=$value" --env "GIT_COMMITTER_${part^^}=$value")
done

# Meets TD-381-1, for a run of the implementation loop. The SFE gets only the copies folder, at the
# same path for every run, so a copy's path in the SFE depends only on its run and its job
# (TD-381-2). Only the owner can open the holder, as for the run folder (FR-91), so no one else on
# the machine reaches the copies. Made last, so a refusal above leaves no holder.
holder=""
if [[ -z "$entrypoint" ]]; then
  holder="$run_folder-copies"
  copies_folder="$holder/copies"
  mkdir --mode 700 "$holder"
  # Other users can go through it but not list it, since each role runs as a user of its own
  # (TD-32), and its copies are in this folder (TD-381-1).
  mkdir --mode 711 "$copies_folder"
  docker_args+=(--volume "$copies_folder:/home/sfe/copies")
fi

# --env with a name and no value takes the value from this command's environment, so neither token
# is on a command line, where other users of the machine could see it.
# Docker runs as a child, not in place of this shell, so the holder can be removed once it ends.
# Job control puts it in a process group of its own, so a Ctrl-C in the terminal reaches it once,
# through the trap below, not twice.
set -m
CLAUDE_CODE_OAUTH_TOKEN="$claude_token" GH_TOKEN="$github_token" docker run \
  --rm --init \
  --env CLAUDE_CODE_OAUTH_TOKEN \
  --env GH_TOKEN \
  "${docker_args[@]}" \
  "$image_id" \
  "$@" &
docker_pid=$!
set +m
# So stopping this script still stops the SFE. HUP too, since a terminal that closes sends it only
# to the script's process group.
signalled=""
pass_on() {
  signalled=1
  kill "-$1" "$docker_pid" 2>/dev/null || true
}
for signal in INT TERM HUP; do
  trap "pass_on $signal" "$signal"
done
# A trapped signal ends wait early, with the signal's status, so it waits again for Docker's own
# exit code. bash keeps the code of a child that ended meanwhile until wait reports it.
while :; do
  signalled=""
  docker_exit=0
  wait "$docker_pid" || docker_exit=$?
  [[ -n "$signalled" ]] || break
done

# Meets TR-522-1. rmdir removes only an empty folder, so a holder with copies in it stays, whatever
# Docker's exit code was.
if [[ -n "$holder" ]] && rmdir "$copies_folder" 2>/dev/null; then
  rmdir "$holder"
fi
exit "$docker_exit"
