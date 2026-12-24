# The SFE's image: the factory at /factory, and the tools every run needs.
# Build it with tools/build-sfe.sh, which tags it with its factory version.
FROM debian:trixie-slim

# python3 runs the doc check script in the standards plugin. The factory's own Python, below,
# isn't on the PATH.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates curl git make python3 sudo \
    && curl --fail --silent --show-error --location \
        --output /usr/share/keyrings/githubcli-archive-keyring.gpg \
        https://cli.github.com/packages/githubcli-archive-keyring.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg]" \
        "https://cli.github.com/packages stable main" \
        > /etc/apt/sources.list.d/github-cli.list \
    && apt-get update \
    && apt-get install --yes --no-install-recommends gh \
    && rm -rf /var/lib/apt/lists/*

# Node 24, with its npm, since the projects the factory runs on need it. Debian's nodejs package
# isn't Node 24.
ARG NODE_VERSION=24.21.0
RUN case "$(dpkg --print-architecture)" in \
        amd64) arch=x64 sha256=6e1db87ef58b8819e5d5402eff1536491b18edd8eb7bee5ef7897876e88dc5ff ;; \
        arm64) arch=arm64 sha256=724282c3b43aec998aa9527380465b45d229e021b58035f5f4f63095eabfe5d5 ;; \
        *) echo "No Node build for $(dpkg --print-architecture)" >&2; exit 1 ;; \
    esac \
    && tarball="node-v$NODE_VERSION-linux-$arch.tar.gz" \
    && curl --fail --silent --show-error --location --output "/tmp/$tarball" \
        "https://nodejs.org/dist/v$NODE_VERSION/$tarball" \
    && echo "$sha256  /tmp/$tarball" | sha256sum --check --strict \
    && tar --extract --gzip --file "/tmp/$tarball" --directory /usr/local --strip-components 1 \
        --exclude CHANGELOG.md --exclude LICENSE --exclude README.md \
    && rm "/tmp/$tarball"

# Meets TD-790-1. It comes this early so a change to anything below it reuses the layer, which is
# large.
#
# The browsers are outside the package, so a project's own copy of the same version finds them
# through PLAYWRIGHT_BROWSERS_PATH.
ARG PLAYWRIGHT_VERSION=1.66.1
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN npm install --global "playwright@$PLAYWRIGHT_VERSION" \
    && playwright install --with-deps --no-progress chromium webkit \
    && rm -rf /root/.npm /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.9.21 /uv /usr/local/bin/uv

# Python 3.14 for the projects to use, since the projects the factory runs on need it.
# uv links python3.14 into /usr/local/bin, where a project's `uv sync` finds it on the PATH, so
# it downloads no Python. This runs before the factory's uv settings below, so the projects'
# Python stays apart from the factory's.
RUN UV_PYTHON_INSTALL_DIR=/opt/python UV_PYTHON_BIN_DIR=/usr/local/bin UV_NO_CACHE=1 \
    uv python install 3.14.2

# The factory's Python and virtual environment are outside /factory, so a checkout
# mounted at /factory leaves them in place. These settings are only for the build.
# The roles inherit the container's environment, so with them set there, `uv run` in a
# project would try to change the factory's own environment, which root owns.
ARG UV_PYTHON_INSTALL_DIR=/opt/sfe/python \
    UV_PROJECT_ENVIRONMENT=/opt/sfe/venv \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_NO_CACHE=1
# Python doesn't write bytecode into /factory, which is read-only.
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /factory
# The packages first, so a change to the factory's own files reuses this layer.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-install-project
# Claude Code's program, which comes with the Agent SDK, can be run by every user but read only by
# root. The kernel then keeps each other process of the user that runs it from reading its
# environment through /proc. So no role's shell can take Claude Code's token from the Claude Code
# it runs under (TR-21, TR-22, TR-601-1).
#
# This comes before the factory's own files, since the layer holds a copy of the whole program. After
# them, each change to the factory would make a new copy to download.
RUN chmod 0711 /opt/sfe/venv/lib/python3.*/site-packages/claude_agent_sdk/_bundled/claude
COPY . .
# The factory is installed from /factory as it stands, so a mounted checkout's code is
# the code that runs.
RUN uv sync --locked

# The image's own users and groups have fixed IDs from 64000 up, so an owner's user ID is unlikely to
# be one of theirs, which the image can't work for (TR-689-1). useradd warns that they're above its
# usual range, which does no harm.
#
# Other users can go through the workflow's home folder, but not list it, since a role's user
# works in the working copy the run keeps under it.
RUN groupadd --gid 64000 sfe \
    && useradd --create-home --uid 64000 --gid sfe sfe \
    && chmod 0711 /home/sfe

# A user for each role, with a group and a home folder of its own (TD-32). The workflow's user is
# in each role's group, so it reads and writes a role's files through the group. A role can take
# the group's access away from a file it owns, such as with chmod 600, and some tools make files
# that way. The workflow then can't read the file, and the job fails with an error. Nothing leaks,
# so that's accepted. The sudo rule
# lets it run commands as each role's user, and as no other user, so it can't change anything
# beyond what its own user and the role users can. A reviewer works in a review copy, the fact
# checker in a check copy and the fix validator in a validation copy, each of which the workflow's
# user owns, and git refuses to work in a repo another user owns unless the user's git config
# trusts it.
#
# sudo drops each variable no rule keeps, so env_keep is what gets the browsers' folder to a role
# (TR-790-1).
RUN id=64001 \
    && for role in implementer quality-reviewer doc-reviewer decision-reviewer fact-checker fix-validator planner plan-reviewer; do \
        groupadd --gid "$id" "$role" \
        && useradd --create-home --uid "$id" --gid "$role" "$role" \
        && usermod --append --groups "$role" sfe \
        && id=$((id + 1)) \
        || exit 1; \
    done \
    && for role in quality-reviewer doc-reviewer decision-reviewer fact-checker fix-validator; do \
        git config --file "/home/$role/.gitconfig" safe.directory '*' \
        && chown "$role:$role" "/home/$role/.gitconfig"; \
    done \
    && printf '%s\n' 'Defaults env_keep += "PLAYWRIGHT_BROWSERS_PATH"' \
        'sfe ALL=(implementer,quality-reviewer,doc-reviewer,decision-reviewer,fact-checker,fix-validator,planner,plan-reviewer) NOPASSWD: ALL' \
        > /etc/sudoers.d/software-factory \
    && chmod 0440 /etc/sudoers.d/software-factory \
    && visudo --check --quiet --file /etc/sudoers.d/software-factory

WORKDIR /home/sfe

ARG FACTORY_VERSION
ENV FACTORY_VERSION=$FACTORY_VERSION
# run-sfe.sh reads it to record the version in the run folder.
LABEL software-factory.version=$FACTORY_VERSION
# The factory code in this image can carry out a continuation (FR-744-8).
LABEL software-factory.continues-runs=true

# The image sets no USER, since its start script has to start as root (TR-689-1).
ENTRYPOINT ["bash", "/factory/tools/start-sfe.sh"]
