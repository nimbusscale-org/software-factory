"""The deploy workflow the init script adds to a deployed project's repo, and what the
owner needs to know about it."""

import json

DEPLOY_WORKFLOW_FILE = ".github/workflows/deploy.yml"
DOCKERFILE = "Dockerfile"

# Meets FR-774-3. DEFAULT_BRANCH is replaced with the repo's.
DEPLOY_WORKFLOW = """\
# Runs this project's app on the owner's server, as it is on the default branch. The
# software factory's init script writes this file, and writes it again when it differs.
#
# It uses no Action from outside GitHub, since a hacked one could read the key to the
# server.
name: Deploy

on:
  push:
    branches: [DEFAULT_BRANCH]

permissions:
  contents: read
  packages: write

# One group for every run, so an older version never goes up last. GitHub keeps only the
# newest run that waits, and cancels the others that wait. That leaves no change out,
# since each run deploys the branch's newest commit.
concurrency:
  group: deploy
  cancel-in-progress: false

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      # The branch, not the commit that started the workflow, so running an old run
      # again can't put an older version up.
      - uses: actions/checkout@v7
        with:
          ref: DEFAULT_BRANCH

      - name: Log in to the registry
        env:
          REGISTRY_TOKEN: ${{ github.token }}
        run: |
          docker login ghcr.io --username "$GITHUB_ACTOR" --password-stdin \\
            <<< "$REGISTRY_TOKEN"

      # An image's name can't have capitals, and a repo's can.
      - name: Build and publish the app's image
        run: |
          image="ghcr.io/${GITHUB_REPOSITORY,,}:latest"
          docker build --platform linux/amd64 --tag "$image" .
          docker push "$image"

      - name: Have the server run the image
        env:
          DEPLOY_KEY: ${{ secrets.SFE_DEPLOY_KEY }}
          DEPLOY_HOST: ${{ vars.SFE_DEPLOY_HOST }}
          DEPLOY_KNOWN_HOSTS: ${{ vars.SFE_DEPLOY_KNOWN_HOSTS }}
          DEPLOY_TOKEN: ${{ github.token }}
        run: |
          # ssh refuses a key file that other users can read.
          umask 077
          key="$RUNNER_TEMP/deploy-key"
          known_hosts="$RUNNER_TEMP/deploy-known-hosts"
          printf '%s\\n' "$DEPLOY_KEY" > "$key"
          printf '%s\\n' "$DEPLOY_KNOWN_HOSTS" > "$known_hosts"
          ssh -i "$key" -o UserKnownHostsFile="$known_hosts" \\
            -o StrictHostKeyChecking=yes \\
            "deploy@$DEPLOY_HOST" "$GITHUB_REPOSITORY" <<< "$DEPLOY_TOKEN"
"""


def deploy_workflow(default_branch: str) -> str:
    # In quotes, since YAML reads some branch names, such as `1.0`, as another type.
    quoted = json.dumps(default_branch, ensure_ascii=False)
    return DEPLOY_WORKFLOW.replace("DEFAULT_BRANCH", quoted)


def deploy_warnings(
    name_with_owner: str, *, is_private: bool, has_dockerfile: bool
) -> list[str]:
    """What keeps a deployed project's deploys from working."""
    warnings: list[str] = []
    if not has_dockerfile:
        # Meets FR-774-4.
        warnings.append(
            f"{name_with_owner} has no {DOCKERFILE} at its root on its default branch."
            " The project can't be deployed without one."
        )
    if is_private:
        # Meets FR-774-5.
        warnings.append(
            f"{name_with_owner} is private. On GitHub Free, a private repo's GitHub"
            " Actions workflows can't read the organization's secrets, so its deploy"
            " workflow can't connect to the server, and each deploy fails."
        )
    return warnings
