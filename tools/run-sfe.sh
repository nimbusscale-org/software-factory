#!/usr/bin/env bash
# Starts a run in a new SFE (AD-12), a review of one PR with --review (FR-600-2), or the planning of
# one PR's draft blueprint with --plan (FR-406-1).
#
#   bash tools/run-sfe.sh [--factory PATH] [--image IMAGE] [--checkout PATH] <owner/name> <issue number>
#   bash tools/run-sfe.sh [--factory PATH] [--image IMAGE] --review <owner/name> <PR number> [--reviewer NAME]
#   bash tools/run-sfe.sh [--factory PATH] [--image IMAGE] --plan <owner/name> <PR number>
#   bash tools/run-sfe.sh --resume [--fix-request FILE] <owner/name> <issue number>
#
# --factory mounts the checkout of the factory's repo at PATH at /factory, in place of the image's
# copy, to try a change before building an image. It runs software-factory-sfe:latest, the image
# tools/build-sfe.sh makes. --image picks the image. Without either, the script pulls the newest
# published image, and the SFE runs that. When SFE_PULLED_IMAGE holds the ID of an image that's
# already pulled, the SFE runs that one, and the script pulls nothing.
# --review runs the review command, and --plan the plan command, in place of the implementation
# loop's command. --entrypoint runs another command in the SFE, such as pytest.
# --env NAME passes the variable NAME from this command's environment into the SFE, when it's set.
# The other arguments go to the command the SFE runs.
#
# --checkout, for a new run, takes the path of the owner's checkout of the issue's repo. Before the
# SFE starts, the script removes from it the acceptance test writer's worktree and local branch for
# the issue (FR-698-1). When it leaves either in place, it prints why, and the run starts all the
# same.
#
# --resume carries on the issue's newest run on this machine (FR-381-1), in a new SFE made from the
# image the run started with (TD-381-5), with the run's own run folder and copies folder. It
# refuses, with every reason that holds and with no change made (FR-381-7), when the issue has no
# run here, an SFE still runs it, it used --factory, a copy a resumed agent worked in is gone for any
# reason but TR-524-1, its run.json records no image ID or its image is gone, or its run folder has
# no jobs.jsonl, and when it can't ask GitHub or Docker. Without --fix-request, it also refuses when
# the run opened its PR and has no continuation that stopped partway (FR-381-13). It takes --env, and
# no other option that picks the factory code or the command.
# --fix-request, with --resume, continues a run that opened its PR (FR-744-1). FILE is a Markdown
# file in UTF-8 that says what's wrong with the PR, and what has to be true once it's fixed. The
# script adds all of its text to fix-requests.jsonl in the run folder. Besides the cases that hold
# for any resume, it refuses when the file can't be read or is blank, the run's PR isn't open,
# jobs.jsonl has no record that the run opened it, or the run's image has no label
# software-factory.continues-runs with the value true. A continuation that stopped partway is
# carried on with --resume alone, while the PR is open.
# --wait-for-reset, for a run or a resume, waits once the SFE has ended, when the run ended on the
# 5-hour usage limit, until the reset margin has passed since the limit reset (TR-525-1). The reset
# margin is FACTORY_RESET_MARGIN_SECONDS in this script's environment, in whole seconds, else 60.
# Without --wait-for-reset, the script ignores it.
#
# The Claude Code token comes from FACTORY_CLAUDE_CODE_OAUTH_TOKEN in the machine's settings file,
# ${XDG_CONFIG_HOME:-~/.config}/software-factory/.env, or in the file FACTORY_ENV_FILE names. The
# GitHub token comes from `gh auth token`.
# The name in the machine's settings file isn't the CLAUDE_CODE_OAUTH_TOKEN that Claude Code reads,
# so a shell that sources the file never hands the token to an interactive Claude Code session.
#
# Each run gets a run folder, which holds its transcripts, the list of its roles, run.json with
# what the run used, the --factory checkout's changes not committed, the fix requests the run was
# given, and how the run ended (FR-39). It's made in the folder FACTORY_RUNS_FOLDER names in the same
# file, else in
# ${XDG_DATA_HOME:-~/.local/share}/software-factory/runs. A run of the implementation loop also
# gets a folder named for its run folder with -copies after it, next to it, which holds the copies
# folder the SFE mounts at /home/sfe/copies. The script removes it when the run leaves the copies
# folder empty.
set -euo pipefail

tools="$(cd "$(dirname "$0")" && pwd)"
local_image=software-factory-sfe
published_image=ghcr.io/nimbusscale-org/software-factory-sfe:latest
image="$local_image:latest"
chosen_image=""
entrypoint=""
other_entrypoint=""
# --review or --plan, when one of them picks the command the SFE runs.
command_flag=""
factory=""
version=""
resume=""
fix_request_file=""
wait_for_reset=""
checkout=""
# Each option given that picks the factory code or the command, which --resume refuses.
other_than_resume=()
docker_args=()

while (($# > 0)); do
  case "$1" in
    --resume)
      resume=1
      shift
      continue
      ;;
    --fix-request)
      fix_request_file="${2:-}"
      if [[ -z "$fix_request_file" ]]; then
        echo "Give --fix-request the path of the file that holds the fix request." >&2
        exit 1
      fi
      shift 2
      continue
      ;;
    --wait-for-reset)
      wait_for_reset=1
      shift
      continue
      ;;
    --checkout)
      checkout="${2:-}"
      if [[ -z "$checkout" ]]; then
        echo "Give --checkout the path of your checkout of the issue's repo." >&2
        exit 1
      fi
      shift 2
      continue
      ;;
    --factory | --image | --review | --plan | --entrypoint)
      other_than_resume+=("$1")
      ;;&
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
      shift
      ;;
    --entrypoint)
      entrypoint="$2"
      other_entrypoint=1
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
# Only a new run on an issue cleans up in the checkout (FR-698-1).
if [[ -n "$checkout" && (-n "$resume" || -n "$entrypoint") ]]; then
  other_option="${command_flag:---entrypoint}"
  if [[ -n "$resume" ]]; then
    other_option=--resume
  fi
  echo "Give --checkout or $other_option, not both. Only a new run on an issue takes --checkout." >&2
  exit 1
fi
if [[ -n "$fix_request_file" && -z "$resume" ]]; then
  echo "Give --fix-request only with --resume, which continues the issue's newest run." >&2
  exit 1
fi
# A resume uses the run's own image (TD-381-5) and the implementation loop's command.
if [[ -n "$resume" ]]; then
  if ((${#other_than_resume[@]} > 0)); then
    echo "Give --resume or ${other_than_resume[*]}, not both. A resume uses the run's own image" \
      "and command." >&2
    exit 1
  fi
  if (($# != 2)); then
    echo "Give --resume the repo, as <owner/name>, and the issue number, and nothing else." >&2
    exit 1
  fi
fi

# Meets TR-743-1.
reset_margin="${FACTORY_RESET_MARGIN_SECONDS:-60}"
if [[ -n "$wait_for_reset" && ! "$reset_margin" =~ ^0*[1-9][0-9]*$ ]]; then
  echo "FACTORY_RESET_MARGIN_SECONDS is $reset_margin. Give a whole number of 1 or more." >&2
  exit 1
fi

# The SFE can't start with root's user ID (TR-689-1). Checked before anything is made or recorded, so
# a refusal here changes nothing.
if [[ "$(id -u)" == 0 ]]; then
  echo "Run this as your own user, not as root. The SFE can't take on root's user ID." >&2
  exit 1
fi

# The repo and the issue of a run or a resume of the implementation loop, whose SFE slot
# reservation is deleted once its SFE has started.
slot_repo=""
slot_issue=""
if [[ -z "$entrypoint" && "${1:-}" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ && "${2:-}" =~ ^[0-9]+$ ]]
then
  slot_repo="$1"
  slot_issue="$2"
fi

# Meets FR-689-2.
env_file="${FACTORY_ENV_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/software-factory/.env}"
if [[ "$env_file" != /* ]]; then
  env_file="$PWD/$env_file"
fi
# Read, not sourced, so no other line of the file runs or reaches this shell.
claude_token=""
if [[ -e "$env_file" ]]; then
  claude_token="$(sed -n 's/^FACTORY_CLAUDE_CODE_OAUTH_TOKEN=//p' "$env_file" | tail -n 1)"
fi
claude_token="${claude_token%\"}"
claude_token="${claude_token#\"}"
# Meets FR-689-3.
if [[ -z "$claude_token" ]]; then
  echo "There's no Claude Code token in $env_file. Make one with: claude setup-token" >&2
  echo "Then add this line to that file, and make the file first if it doesn't exist:" >&2
  echo "FACTORY_CLAUDE_CODE_OAUTH_TOKEN=<token>" >&2
  exit 1
fi
github_token="$(gh auth token)"

# The folder that holds the run folders is a setting of this machine, not of a project, so it's in
# the machine's settings file. A project's software-factory.toml is read in the SFE, after the run
# folder has to exist.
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

if [[ -n "$resume" ]]; then
  # Finds the run, and prints its run folder, its image's name, its image's ID, and the fix
  # request's text as JSON, or null with no fix request, one a line. It goes by run.json, not by the
  # run folder's name, since a hyphen in a repo's owner or name lets two repos give the same name. It
  # exits with 1 and prints every reason on stderr when it refuses (FR-381-7).
  run_found="$(python3 -c '
import json, pathlib, subprocess, sys

runs_folder, repo, issue, fix_request_path = sys.argv[1:]
copies_mount = "/home/sfe/copies"
reasons = []

fix_request = None
if fix_request_path:
    try:
        # Bytes, since read_text would change the line ends.
        fix_request = pathlib.Path(fix_request_path).read_bytes().decode()
    except OSError as error:
        reasons.append(f"The fix request, {fix_request_path}, can'\''t be read: {error.strerror}.")
    except UnicodeDecodeError:
        reasons.append(f"The fix request, {fix_request_path}, isn'\''t UTF-8 text.")
    else:
        if not fix_request.strip():
            reasons.append(f"The fix request, {fix_request_path}, is blank.")


# A stop as a file is written can leave it cut off, so a file that isn'\''t JSON counts as not
# written, as a missing one does.
def read_json(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None


runs = []
for run_json in sorted(pathlib.Path(runs_folder).glob("*/run.json")):
    run = read_json(run_json)
    if (
        isinstance(run, dict)
        and run.get("entrypoint") is None
        and run.get("arguments") == [repo, issue]
    ):
        runs.append((run.get("started_at") or "", run_json.parent.name, run))
# Meets FR-381-4, and nothing else about a run can be checked.
if not runs:
    for reason in (f"There is no run of {repo} issue {issue} in {runs_folder}.", *reasons):
        print(reason, file=sys.stderr)
    sys.exit(1)
_, name, run = max(runs)
folder = pathlib.Path(runs_folder) / name
copies_folder = pathlib.Path(f"{folder}-copies") / "copies"

# Meets TR-525-3.
jobs = None
jobs_path = folder / "jobs.jsonl"
if jobs_path.exists():
    # Bytes, since a machine stop can cut the last line off inside a character. A last line with no
    # line end counts as not written, even when it is whole JSON.
    lines = jobs_path.read_bytes().split(b"\n")[:-1]
    jobs = []
    for number, line in enumerate(lines, 1):
        try:
            jobs.append(json.loads(line))
        except ValueError:
            reasons.append(f"Line {number} of {jobs_path} isn'\''t JSON.")
else:
    reasons.append(f"The run folder has no job list, {jobs_path}.")
run_branch = next(
    (job.get("run_branch") for job in jobs or [] if job.get("line") == "run_branch"),
    None,
)


def job_key(job):
    return job.get("fix_request"), job.get("kind"), job.get("count")


finishes = {job_key(job): job for job in jobs or [] if job.get("line") == "finish"}
opening = finishes.get((None, "pull_request", 1))
requests_path = folder / "fix-requests.jsonl"
requests = len(requests_path.read_bytes().splitlines()) if requests_path.exists() else 0
# Only the newest fix request counts, since it takes in each earlier one that is not done
# (FR-744-22).
newest = f"fix-request-{requests}" if requests else None
stopped_partway = (
    opening is not None and newest is not None and (newest, "pull_request", 1) not in finishes
)
run_end = read_json(folder / "run-end.json")
run_end = run_end if isinstance(run_end, dict) else {}
recorded_pr = ((opening or {}).get("handed_back") or {}).get("pull_request") or {}

# Meets TR-744-1.
if fix_request_path and jobs is not None and opening is None:
    reasons.append(f"The job list, {jobs_path}, has no record that the run opened its PR.")


# The PRs GitHub has from the run branch, or None when it could not say, which is then a reason.
def prs_on_github():
    asked = subprocess.run(
        ["gh", "pr", "list", "--repo", repo, "--head", run_branch, "--state", "all",
         "--json", "number,state"],
        capture_output=True, text=True,
    )
    if asked.returncode == 0:
        return json.loads(asked.stdout or "[]")
    reasons.append(
        f"GitHub couldn'\''t say whether the run branch, {run_branch}, has a PR:"
        f" {asked.stderr.strip()}"
    )
    return None


if fix_request_path or stopped_partway:
    # Meets FR-744-7.
    prs = prs_on_github() if run_branch else None
    if jobs is not None and not run_branch:
        reasons.append(
            f"The job list, {jobs_path}, names no run branch, so nothing can say whether the"
            " run has an open PR."
        )
    if prs and "number" in recorded_pr:
        # Someone can have opened another PR from the run branch.
        prs = [pr for pr in prs if pr["number"] == recorded_pr["number"]]
    if prs is not None and not any(pr["state"] == "OPEN" for pr in prs):
        state = "is " + prs[0]["state"].lower() if prs else "isn'\''t on GitHub"
        reasons.append(f"The run'\''s PR, from its run branch, {run_branch}, {state}.")
# Meets FR-381-13. GitHub covers a run that stopped after it opened its PR and before it
# recorded that.
elif opening is not None or run_end.get("outcome") in ("opened_pr", "updated_pr"):
    url = recorded_pr.get("url") or run_end.get("pull_request")
    branch = run_branch or "which jobs.jsonl doesn'\''t name"
    reasons.append(
        f"The run opened its PR, {url}, from its run branch, {branch}, and has no continuation"
        " that stopped partway."
    )
elif run_branch and prs_on_github():
    reasons.append(f"The run opened its PR, from its run branch, {run_branch}.")

# Meets FR-381-5.
asked = subprocess.run(
    ["docker", "ps", "--quiet", "--filter", f"label=software-factory.run-folder={name}"],
    capture_output=True, text=True,
)
if asked.returncode != 0:
    reasons.append(f"Docker couldn'\''t say whether an SFE runs it: {asked.stderr.strip()}")
for container_id in asked.stdout.split():
    reasons.append(f"An SFE still runs it, in the container {container_id}.")

# Meets FR-381-6. A version that ends in -local is one --factory gave (TD-25).
factory_version = run.get("factory_version") or ""
if factory_version.endswith("-local"):
    reasons.append(
        f"It used a checkout of the factory'\''s repo, at the factory version {factory_version}."
    )


# Whether the run has a whole working copy since it last put work on its PR. A start with no finish
# after it means the copy is gone or half made, even when an older copy had a finish.
def copy_made_again():
    for job in reversed(jobs):
        if job.get("kind") == "working_copy":
            return job["line"] == "finish"
        if job.get("kind") == "pull_request":
            return False
    return False


# Meets TR-381-5. The resume carries on in the working copy once the admission phase has finished,
# unless TR-524-1 had the copy removed and it was not made again.
carried_on = []
admission = finishes.get((None, "admission", 1))
if admission is not None and (opening is None or copy_made_again()):
    carried_on.append((admission.get("handed_back") or {}).get("working_copy"))
for job in jobs or []:
    # A start with no session is no agent'\''s.
    if job.get("line") != "start" or job.get("session_id") is None or job_key(job) in finishes:
        continue
    # Once the run opened its PR, only the newest fix request'\''s jobs are carried on, and none of
    # them when there is a new fix request (FR-744-12).
    if opening is None or (stopped_partway and not fix_request_path and job_key(job)[0] == newest):
        carried_on.append(job.get("copy"))
for copy in dict.fromkeys(carried_on):
    relative = str(copy or "").removeprefix(f"{copies_mount}/")
    if not copy or relative == copy or not (copies_folder / relative).is_dir():
        reasons.append(f"A copy a resumed agent worked in, {copy}, isn'\''t in {copies_folder}.")

# Meets FR-381-14.
image_id = run.get("image_id")
if not image_id:
    reasons.append("Its run.json records no image ID, so its factory code can'\''t be found.")
elif subprocess.run(
    ["docker", "image", "inspect", "--format", "{{.Id}}", image_id], capture_output=True
).returncode != 0:
    reasons.append(f"Its image, {image_id}, isn'\''t on this machine.")
elif fix_request_path:
    # Meets FR-744-8. It goes by the image, since this script can be newer than the image.
    label = "software-factory.continues-runs"
    asked = subprocess.run(
        ["docker", "image", "inspect", "--format",
         "{{ index .Config.Labels \"" + label + "\" }}", image_id],
        capture_output=True, text=True,
    )
    if asked.returncode != 0:
        reasons.append(
            f"Docker couldn'\''t say whether its image has the label {label}:"
            f" {asked.stderr.strip()}"
        )
    elif asked.stdout.strip() != "true":
        reasons.append(
            f"Its image, {image_id}, can'\''t continue a run. It has no label {label} with the"
            " value true."
        )

if reasons:
    print(f"The run in {folder} can'\''t be resumed:", file=sys.stderr)
    for reason in reasons:
        print(f"- {reason}", file=sys.stderr)
    sys.exit(1)
print(folder)
print(run.get("image") or image_id)
print(image_id)
print(json.dumps(fix_request))
' "$runs_folder" "$1" "$2" "$fix_request_file")"
  {
    read -r run_folder
    read -r image
    read -r image_id
    read -r fix_request
  } <<<"$run_found"
  run_name="$(basename "$run_folder")"
fi

# Meets FR-709-1. With --factory or --image, the owner chose the factory code. A resume uses the
# run's own image (TD-381-5).
published=""
if [[ -z "$resume" && -z "$factory" && -z "$chosen_image" ]]; then
  published=1
  image="${SFE_PULLED_IMAGE:-$published_image}"
  if [[ -z "${SFE_PULLED_IMAGE:-}" ]]; then
    # To stderr, so what the SFE prints, such as the review command's findings, is all that's on
    # stdout.
    if ! docker pull "$image" >&2; then
      echo "Couldn't pull the image $image, so no SFE was started." >&2
      exit 1
    fi
  fi
fi

# Meets TR-381-6. Everything below reads the image by its ID, and the SFE starts from it, so the
# image that runs is the one run.json records, even when the name moves to a new image meanwhile.
if [[ -z "$resume" ]]; then
  image_id="$(docker image inspect --format '{{.Id}}' "$image")"
fi

# An image with no start script keeps the user ID it was built with, and runs the implementation
# loop's command whatever SFE_COMMAND says. A resume takes one, since it runs that command, and its
# run already ran on that image.
if [[ -z "$resume" ]]; then
  image_entrypoint="$(docker image inspect --format '{{json .Config.Entrypoint}}' "$image_id")"
  if [[ "$image_entrypoint" != *"/start-sfe.sh"* ]]; then
    advice="Build it again with tools/build-sfe.sh."
    # The machine may have no checkout to build a published image from.
    if [[ -n "$published" ]]; then
      advice="Pull another published image with docker pull, and give its name with --image."
    fi
    echo "The image $image has no start script, so it can't take on your user ID or run another" \
      "command. $advice" >&2
    exit 1
  fi
fi
# Meets TR-689-1.
docker_args+=(--env "SFE_UID=$(id -u)")
# Not Docker's own --entrypoint, which would skip the start script and run the command as root.
if [[ -n "$entrypoint" ]]; then
  docker_args+=(--env "SFE_COMMAND=$entrypoint")
fi
if [[ -z "$version" ]]; then
  version="$(docker image inspect --format '{{ index .Config.Labels "software-factory.version" }}' "$image_id")"
fi
# So the image keeps a name once `latest` moves to a new one. `docker image prune` removes an image
# with no name, and a resume needs the run's own image (FR-381-8).
if [[ -n "$published" ]]; then
  image="$local_image:$version"
  docker tag "$image_id" "$image"
fi

# The commits the workflow makes carry the owner's git identity. Checked before the run folder is
# made or a resume is recorded, so a refusal here changes nothing.
for part in name email; do
  if ! value="$(git config --get "user.$part")"; then
    echo "git has no user.$part set. Set it with: git config --global user.$part <$part>" >&2
    exit 1
  fi
  docker_args+=(--env "GIT_AUTHOR_${part^^}=$value" --env "GIT_COMMITTER_${part^^}=$value")
done

if [[ -z "$resume" ]]; then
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
  # Without -p, so two runs started in the same second never share a folder. Only the owner can
  # open it (FR-91).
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
else
  # Meets FR-381-10 and TR-525-2. The line is written before run-end.json is removed, so a stop
  # between them loses no end. The fix request comes on standard input, since Linux limits how long
  # an argument can be.
  python3 -c '
import json, os, pathlib, sys
folder, resumed_at = sys.argv[1:]
fix_request = json.load(sys.stdin)
if fix_request is not None:
    requests = pathlib.Path(folder) / "fix-requests.jsonl"
    earlier = requests.read_bytes() if requests.exists() else b""
    # A file edited by hand can lack the last line end.
    if earlier and not earlier.endswith(b"\n"):
        earlier += b"\n"
    line = json.dumps({"text": fix_request, "asked_at": resumed_at}) + "\n"
    # Written whole, then moved into place, so a stop never leaves half a line.
    whole = requests.with_name(requests.name + ".new")
    with open(whole, "wb") as file:
        file.write(earlier + line.encode())
        file.flush()
        os.fsync(file.fileno())
    whole.replace(requests)
run_end = pathlib.Path(folder) / "run-end.json"
try:
    previous_end = json.loads(run_end.read_text())
# A run-end.json that a stop cut off counts as not written.
except (FileNotFoundError, ValueError):
    previous_end = None
line = {"resumed_at": resumed_at, "previous_end": previous_end}
with open(pathlib.Path(folder) / "resumes.jsonl", "a") as resumes:
    resumes.write(json.dumps(line) + "\n")
run_end.unlink(missing_ok=True)
' "$run_folder" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" <<<"$fix_request"
  echo "Resuming the run in $run_folder" >&2
  set -- --resume "$@"
fi
# The workflow writes each role's transcript into the run folder as the role works (FR-40). The SFE
# gets only this run's folder, so no role reads another run's transcripts (TR-21, TR-22). The label
# lets --resume find an SFE that still runs the run folder (FR-381-5).
docker_args+=(
  --volume "$run_folder:/home/sfe/run"
  --env "FACTORY_RUN_FOLDER=$run_name"
  --label "software-factory.run-folder=$run_name"
)

# Meets TD-381-1, for a run of the implementation loop. The SFE gets only the copies folder, at the
# same path for every run, so a copy's path in the SFE depends only on its run and its job
# (TD-381-2). Only the owner can open the holder, so no one else on the machine reaches the copies
# (TR-521-1). Made last, so a refusal above leaves no holder. A resume finds them there when the run
# kept its copies, and makes them again otherwise, since Docker would make a missing mount's folder
# as root.
holder=""
if [[ -z "$entrypoint" ]]; then
  holder="$run_folder-copies"
  copies_folder="$holder/copies"
  [[ -d "$holder" ]] || mkdir --mode 700 "$holder"
  # Other users can go through it but not list it, since each role runs as a user of its own
  # (TD-32), and its copies are in this folder (TD-381-1).
  [[ -d "$copies_folder" ]] || mkdir --mode 711 "$copies_folder"
  docker_args+=(--volume "$copies_folder:/home/sfe/copies")
fi

# Removes the acceptance test writer's worktree and local branch for the issue from the owner's
# checkout. It fails when it leaves either in place, once it has printed why.
clean_up_after_writer() {
  local branch="acceptance/issue-$slot_issue"
  local origin message error status line path main_checkout="" worktree=""

  # Meets FR-698-2, on one line, though git's errors can have several.
  leave() {
    echo "Didn't remove $branch from the checkout $checkout: ${1//$'\n'/ }" >&2
    return 1
  }

  # In a checkout of another repo, the branch would be for that repo's issue of the same number.
  origin="$(git -C "$checkout" remote get-url origin 2>&1)" || { leave "$origin"; return; }
  path="${origin%/}"
  path="/${path%.git}"
  path="${path//://}"
  if [[ "${path,,}" != *"/${slot_repo,,}" ]]; then
    # The origin's URL stays out of the message, since it can hold a token.
    leave "its origin isn't $slot_repo."
    return
  fi
  if ! git -C "$checkout" show-ref --verify --quiet "refs/heads/$branch"; then
    return 0
  fi

  # The line TR-576-1 gives tells the writer's branch from someone else's, such as the owner's.
  message="$(git -C "$checkout" log -1 --format=%B "refs/heads/$branch" 2>&1)"
  if ! grep -qxF 'Written-by: acceptance-test-writer' <<<"$message"; then
    leave "its last commit isn't the acceptance test writer's."
    return
  fi

  # git can wait with no limit for a login, or for a server that went silent, and the run would then
  # never start (FR-698-3). timeout also stops what git started, such as ssh, which would otherwise
  # hold the pipe that $(...) reads open.
  local git_remote=(
    env GIT_TERMINAL_PROMPT=0 timeout --kill-after=10 120 git -C "$checkout"
  )
  # The refspec names the remote-tracking branch, since a clone of one other branch wouldn't
  # update it.
  status=0
  error="$("${git_remote[@]}" fetch --quiet origin \
    "+refs/heads/$branch:refs/remotes/origin/$branch" 2>&1)" || status=$?
  # timeout exits with 124 when it stopped git, and with 137 when it had to kill it.
  if ((status == 124 || status == 137)); then
    leave "git can't fetch the branch from origin, which didn't answer in time."
    return
  fi
  if ((status != 0)); then
    # git fetch exits with the same status for a missing branch as for any other failure.
    # ls-remote exits with 2 only when the branch is missing.
    status=0
    "${git_remote[@]}" ls-remote --exit-code origin "refs/heads/$branch" >/dev/null 2>&1 \
      || status=$?
    if ((status == 2)); then
      leave "its commits are not pushed. GitHub has no such branch."
    else
      leave "git can't fetch the branch from origin: $error"
    fi
    return
  fi
  if ! git -C "$checkout" merge-base --is-ancestor \
    "refs/heads/$branch" "refs/remotes/origin/$branch"; then
    leave "it has a commit that's not pushed to the branch on GitHub."
    return
  fi

  while IFS= read -r line; do
    case "$line" in
      "worktree "*)
        path="${line#worktree }"
        # git lists the main worktree first.
        main_checkout="${main_checkout:-$path}"
        ;;
      "branch refs/heads/$branch") worktree="$path" ;;
    esac
  done < <(git -C "$checkout" worktree list --porcelain)
  if [[ -n "$worktree" ]]; then
    # git still lists a worktree whose folder was deleted.
    if [[ -e "$worktree" ]]; then
      # The owner's git config can have git status, and so git worktree remove, leave out untracked
      # files.
      if ! message="$(git -C "$worktree" status --porcelain --untracked-files=normal \
        --ignore-submodules=none 2>&1)"; then
        leave "git can't read the worktree $worktree: $message"
        return
      fi
      if [[ -n "$message" ]]; then
        leave "its worktree, $worktree, has work that's not committed."
        return
      fi
    fi
    # Run from the main worktree, since $checkout can be the worktree that goes.
    if ! error="$(git -C "$main_checkout" worktree remove "$worktree" 2>&1)"; then
      leave "git can't remove its worktree, $worktree: $error"
      return
    fi
  fi
  # -D, since -d compares with the branch's upstream or HEAD, not with the acceptance branch on
  # GitHub.
  if ! error="$(git -C "$main_checkout" branch -D "$branch" 2>&1)"; then
    leave "git can't delete the local branch: $error"
  fi
}

# Runs after every check above that can stop this script, so a call that stops there removes nothing.
if [[ -n "$checkout" && -n "$slot_issue" ]]; then
  # Meets FR-698-3.
  clean_up_after_writer || true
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

# Meets FR-630-2. The reservation is deleted within a second of the SFE's container starting, not
# when it ends, so the SFE doesn't count twice while it runs. It runs alongside the wait for Docker, and ends with Docker, since
# kill -0 fails once this shell has reaped Docker's process.
slot_releaser=""
if [[ -n "$slot_repo" ]]; then
  (
    while kill -0 "$docker_pid" 2>/dev/null; do
      if [[ -n "$(docker ps --quiet --filter "label=software-factory.run-folder=$run_name" \
        2>/dev/null)" ]]; then
        bash "$tools/wait-and-reserve-sfe-slot.sh" --release "$slot_repo" "$slot_issue"
        break
      fi
      sleep 1
    done
  ) &
  slot_releaser=$!
fi
# A trapped signal ends wait early, with the signal's status, so it waits again for Docker's own
# exit code. bash keeps the code of a child that ended meanwhile until wait reports it.
while :; do
  signalled=""
  docker_exit=0
  wait "$docker_pid" || docker_exit=$?
  [[ -n "$signalled" ]] || break
done
if [[ -n "$slot_releaser" ]]; then
  kill "$slot_releaser" 2>/dev/null || true
  wait "$slot_releaser" 2>/dev/null || true
fi

# Meets TR-522-1. rmdir removes only an empty folder, so a holder with copies in it stays, whatever
# Docker's exit code was.
if [[ -n "$holder" ]] && rmdir "$copies_folder" 2>/dev/null; then
  rmdir "$holder"
fi

# Meets TR-525-1. The SFE has ended, so a signal from here on stops this script itself.
if [[ -n "$wait_for_reset" ]]; then
  trap - INT TERM HUP
  wait_seconds="$(python3 -c '
import datetime, json, pathlib, sys, time
try:
    run_end = json.loads(pathlib.Path(sys.argv[1]).read_text())
except (FileNotFoundError, ValueError):
    run_end = None
wait = 0.0
if isinstance(run_end, dict) and run_end.get("usage_limit") == "five_hour":
    resets_at = datetime.datetime.strptime(
        run_end["usage_limit_resets_at"], "%Y-%m-%dT%H:%M:%SZ"
    ).replace(tzinfo=datetime.timezone.utc)
    wait = resets_at.timestamp() + int(sys.argv[2]) - time.time()
print(f"{wait:.3f}" if wait > 0 else "")
' "$run_folder/run-end.json" "$reset_margin")"
  if [[ -n "$wait_seconds" ]]; then
    echo "The run ended on the 5-hour usage limit. Waiting $wait_seconds seconds, until" \
      "$reset_margin seconds after it resets." >&2
    sleep "$wait_seconds"
  fi
fi
exit "$docker_exit"
