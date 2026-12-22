#!/usr/bin/env bash
# The entrypoint of the SFE's image. It starts as root, gives the user sfe the owner's user ID, and
# then runs a command as sfe, in its own place, with the arguments it was given:
#
#   SFE_UID      the owner's user ID, as `id -u` gives it. It can't be root's.
#   SFE_COMMAND  the command to run, else the implementation loop's.
set -euo pipefail

# As root, the workflow could change anything in the SFE, not only what its own user and the roles'
# users can.
if [[ ! "${SFE_UID:-}" =~ ^[1-9][0-9]*$ ]]; then
  echo "SFE_UID is '${SFE_UID:-}'. Set it to your user ID, as id -u gives it, which can't be" \
    "root's." >&2
  exit 1
fi

# usermod also gives sfe's files in its home folder the new ID. It fails when another user of the
# image has the ID, and the SFE then doesn't start.
usermod --uid "$SFE_UID" sfe

# setpriv leaves HOME as it is, which is root's here.
export HOME=/home/sfe
exec setpriv --reuid=sfe --regid=sfe --init-groups -- "${SFE_COMMAND:-/opt/sfe/venv/bin/run}" "$@"
