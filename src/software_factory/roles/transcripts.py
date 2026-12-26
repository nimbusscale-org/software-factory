"""Each role session's transcript in the run folder (FR-40).

Claude Code writes a role's transcript in the role user's own home folder, which only
that user can read, so the workflow gets each line through the Agent SDK's session
store and writes it into the run folder itself. The files are then the workflow's
user's, which is the owner outside the SFE (FR-91). A session from another SFE is put
back from there into the role user's home folder (TD-381-3).
"""

import asyncio
import io
import json
import os
import tarfile
from pathlib import Path
from typing import TYPE_CHECKING

from claude_agent_sdk import SessionStore

from software_factory.role_users import RoleCommandError, run_as

if TYPE_CHECKING:
    from claude_agent_sdk import SessionKey, SessionStoreEntry

    from software_factory.role_users import RoleUser

# Where tools/run-sfe.sh mounts the run folder.
RUN_FOLDER = Path("/home/sfe/run")
TRANSCRIPTS = RUN_FOLDER / "transcripts"

# The folder of Claude Code's transcripts in its config folder.
PROJECTS = "projects"


class TranscriptError(Exception):
    """A role's transcript couldn't be kept in the run folder. The message says why."""


def claude_config_folder(user: RoleUser) -> Path:
    """The folder of Claude Code's config and sessions, in the role user's home."""
    return user.home / ".claude"


class TranscriptStore(SessionStore):
    """Writes each transcript line of one role session, and of its subagents, into
    `folder`, laid out as Claude Code lays them out in its own folder.
    """

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        # The project key of each session the store got lines for, by session ID.
        self.sessions: dict[str, str] = {}

    async def append(self, key: SessionKey, entries: list[SessionStoreEntry]) -> None:
        path = self.path_of(key)
        text = "".join(json.dumps(entry) + "\n" for entry in entries)
        await asyncio.to_thread(append_text, path, text)
        if "subpath" not in key:
            self.sessions[key["session_id"]] = key["project_key"]

    async def load(self, _: SessionKey) -> list[SessionStoreEntry] | None:
        # None, so the Agent SDK resumes a session from the transcript in the role
        # user's own home folder. A session it loaded from here would go in a folder
        # of the workflow's user, which the role's user can't read.
        return None

    # The SessionStore protocol's own, which tell the Agent SDK the store has none of
    # these. The SDK uses them only to list, delete or load sessions from the store.
    list_sessions = SessionStore.list_sessions
    list_session_summaries = SessionStore.list_session_summaries
    delete = SessionStore.delete
    list_subkeys = SessionStore.list_subkeys

    def path_of(self, key: SessionKey) -> Path:
        """The file of the transcript `key` names, in `folder`.

        Raises TranscriptError for a key that would name a file outside it.
        """
        parts = [key["project_key"], key["session_id"]]
        subpath = key.get("subpath")
        if subpath is not None:
            parts.extend(subpath.split("/"))
        if any(part in {"", ".", ".."} or "/" in part for part in parts):
            message = f"The session key {key} names a file outside the run folder."
            raise TranscriptError(message)
        return self.folder.joinpath(*parts).with_name(f"{parts[-1]}.jsonl")


def append_text(path: Path, text: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(file, "a", encoding="utf-8") as opened:
        opened.write(text)


async def copy_tool_results(store: TranscriptStore, user: RoleUser) -> None:
    """Copies the `tool-results` folder of each session `store` got lines for, from
    the role user's home folder into the run folder.

    Claude Code writes a long tool output to a file in that folder, and the transcript
    line keeps only the start of it, so the end of a long test run is only there. The
    role's user reads it, since only that user can, and the workflow's user writes
    it.
    """
    for session_id, project_key in store.sessions.items():
        projects = claude_config_folder(user) / PROJECTS / project_key
        try:
            # A session whose tool outputs were all short has no such folder, and
            # tar then leaves it out of the archive.
            archive = await run_as(
                user,
                *("tar", "--create", "--ignore-failed-read"),
                *(f"--directory={projects}", "--", f"{session_id}/tool-results"),
            )
            await asyncio.to_thread(extract, archive, store.folder / project_key)
        except (RoleCommandError, OSError, tarfile.TarError) as error:
            message = (
                f"The tool results of the session {session_id} couldn't be copied"
                f" into the run folder: {error}"
            )
            raise TranscriptError(message) from error


async def kept_transcript(
    store: TranscriptStore, user: RoleUser, mirror_errors: list[str]
) -> TranscriptError | None:
    """Copies the session's tool results into the run folder, when every line of its
    transcript reached it. Hands back why the session's transcript isn't all in the run
    folder, or None when it is."""
    if mirror_errors:
        message = (
            "Lines of a role's transcript couldn't be written to the run folder:"
            f" {'; '.join(mirror_errors)}"
        )
        return TranscriptError(message)
    try:
        await copy_tool_results(store, user)
    except TranscriptError as error:
        return error
    return None


async def put_back_session(folder: Path, session_id: str, user: RoleUser) -> str | None:
    """Puts the files of the session `session_id` back from `folder` in the role user's
    Claude Code config folder, under the project key `folder` files them under: its
    transcript, its subagents' transcripts and its tool results. Hands back its
    transcript, or None when `folder` holds none.

    The role's user writes them, since only that user can open its home folder (TD-32).
    """
    found = await asyncio.to_thread(transcripts_of, folder, session_id)
    if not found:
        return None
    project = found[0].parent
    projects = claude_config_folder(user) / PROJECTS / project.name
    try:
        transcript, archive = await asyncio.to_thread(
            session_archive, project, session_id
        )
        await run_as(user, "mkdir", "--parents", "--", str(projects))
        await run_as(
            user,
            *("tar", "--extract", "--file=-", f"--directory={projects}"),
            given=archive,
        )
    except (RoleCommandError, OSError, tarfile.TarError) as error:
        message = (
            f"The session {session_id} couldn't be put back from the run folder:"
            f" {error}"
        )
        raise TranscriptError(message) from error
    return transcript


def transcripts_of(folder: Path, session_id: str) -> list[Path]:
    """The transcript of the session `session_id` under each project key in `folder`."""
    return sorted(folder.glob(f"*/{session_id}.jsonl"))


def messages_given(transcript: str) -> list[str]:
    """Each message the session was given as text, by its transcript."""
    messages = []
    for line in transcript.splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict) or entry.get("type") != "user":
            continue
        given = entry.get("message")
        content = given.get("content") if isinstance(given, dict) else None
        if isinstance(content, str):
            messages.append(content)
    return messages


def replies_made(transcript: str) -> list[tuple[str, object]]:
    """The ID and the `usage` of each reply the session's own model made, by its
    transcript, with no subagent's. A reply can be there more than once."""
    replies = []
    for line in transcript.splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict) or entry.get("type") != "assistant":
            continue
        reply = entry.get("message")
        if entry.get("isSidechain") is True or not isinstance(reply, dict):
            continue
        message_id = reply.get("id")
        if isinstance(message_id, str):
            replies.append((message_id, reply.get("usage")))
    return replies


def session_archive(project: Path, session_id: str) -> tuple[str, bytes]:
    """The session's transcript, and an archive of each of its files in `project`, by
    their paths in it."""
    transcript = project / f"{session_id}.jsonl"
    session = project / session_id
    files = [transcript]
    if session.is_dir():
        files.extend(sorted(path for path in session.rglob("*") if path.is_file()))
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for path in files:
            data = path.read_bytes()
            if path.suffix == ".jsonl":
                data = whole_lines(data)
            entry = tarfile.TarInfo(str(path.relative_to(project)))
            entry.size = len(data)
            entry.mode = 0o600
            archive.addfile(entry, io.BytesIO(data))
    return whole_lines(transcript.read_bytes()).decode(), buffer.getvalue()


def whole_lines(data: bytes) -> bytes:
    """`data` with no last line that a machine stop cut off before its end."""
    return data[: data.rfind(b"\n") + 1]


def extract(archive: bytes, folder: Path) -> None:
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        # The data filter refuses a file that would land outside the folder.
        files.extractall(folder, filter="data")
