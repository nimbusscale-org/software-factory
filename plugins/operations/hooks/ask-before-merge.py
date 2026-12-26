"""A Claude Code PreToolUse hook that refuses a `gh pr merge` by a subagent other than the run
supervisor (FR-812-1). It has the owner allow any other `gh pr merge` when the PR changes a
protected file, unless it's a run's PR whose description lists each one (FR-664-1), or when the hook
can't tell whether the PR changes one (FR-664-3).

Run it with a Bash tool call's JSON on stdin: python3 ask-before-merge.py. To refuse, it prints a
`permissionDecision` of "deny", and to ask, one of "ask", each with the reason. Otherwise it prints
nothing. It always exits with 0. It needs `gh`, logged in. It uses only Python's standard library,
since the machine's `python3` may have no other package. With a Python older than 3.11, which can't
read TOML, it asks about every merge it doesn't refuse in a repo that has a settings file.
"""

# A Python older than 3.10 can't evaluate `str | None`. The script would then fail before main
# runs, and the merge would go ahead.
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import time
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterator

# Claude Code names a plugin's agent `<plugin's name>:<agent's name>`.
RUN_SUPERVISOR = "software-factory-operations:run-supervisor"

# FR-812-3.
REFUSAL = (
    "Only a main session or the run supervisor may merge a PR, and you're another subagent."
    " Don't merge it: hand the merge back to the session that started you."
)

SETTINGS_FILE = "software-factory.toml"

# Claude Code lets the command run when a hook goes past its time limit, 600 seconds by default.
# So the calls to gh end well before that, and the script asks.
SECONDS_FOR_GH = 240

# GitHub's API lists at most this many of a PR's files, with no sign that it left any out.
MOST_FILES_LISTED = 3000

# TD-664-2.
RUN_BRANCH = re.compile(r"factory/issue-\d+-\d{8}-\d{6}")
# TD-664-1.
PROTECTED_FILES_HEADING = "## Changes to protected files"

PR_URL = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)")

# gh takes the repo flag before `pr` and before `merge` too.
REPO_FLAG_TEXT = r"(?:(?:-R|--repo)[\s\\=]*\S+[\s\\]+)*"
MERGE_TEXT = re.compile(rf"\bgh[\s\\]+{REPO_FLAG_TEXT}pr[\s\\]+{REPO_FLAG_TEXT}merge\b")

# The flags of `gh pr merge`, each long one with its short one.
FLAGS_WITH_VALUE = {
    "--author-email": "A",
    "--body": "b",
    "--body-file": "F",
    "--match-head-commit": "",
    "--repo": "R",
    "--subject": "t",
}
FLAGS_WITHOUT_VALUE = {
    "--admin": "",
    "--auto": "",
    "--delete-branch": "d",
    "--disable-auto": "",
    "--help": "h",
    "--merge": "m",
    "--rebase": "r",
    "--squash": "s",
}
# With one of these, `gh pr merge` merges nothing.
FLAGS_THAT_MERGE_NOTHING = ("--disable-auto", "--help")
# The values gh reads as true, as in `--help=true`.
TRUE_VALUES = ("1", "t", "T", "true", "TRUE", "True")
LONG_FLAGS = {
    short: long
    for long, short in {**FLAGS_WITH_VALUE, **FLAGS_WITHOUT_VALUE}.items()
    if short
}

SHELLS = ("sh", "bash", "dash", "ksh", "zsh", "eval")
# Programs that only print, search for or look up the words they get.
PROGRAMS_THAT_RUN_NO_WORDS = (
    *("echo", "printf"),
    *("grep", "egrep", "fgrep", "rg"),
    *("man", "type", "which"),
)
GIT_FLAGS_WITH_VALUE = ("-C", "-c", "--git-dir", "--namespace", "--work-tree")

# A `$(...)`. Each unquoted pair of parentheses inside it can hold no parenthesis of its own.
SUBSTITUTION = r"""\$\((?:[^()"'\\]|\\.|"(?:[^"\\]|\\.)*"|'[^']*'|\([^()]*\))*\)"""

TOKEN = re.compile(
    rf"""
    (?P<continuation>\\\n)
    | (?P<space>[^\S\n]+)
    | (?P<comment>(?<![^\s;&|()])\#[^\n]*)
    | (?P<redirect>\d*(?:&>>?|[<>]&|>>|>\||<>|<<<|>|<))
    | (?P<backtick>`)
    | (?P<separator>[\n;&|()])
    | (?P<single>'[^']*')
    | (?P<double>"(?:[^"\\$]|\\.|{SUBSTITUTION}|\$(?!\())*")
    | (?P<escape>\\.)
    | (?P<plain>[^\s'"\\;&|()<>`]+)
    """,
    re.VERBOSE | re.DOTALL,
)

HEREDOC = re.compile(
    r"""(?<!<)<<(?!<)-?[ \t]*(?P<quote>['"\\]?)(?P<end>[\w.-]+)['"]?(?P<rest>[^\n]*)\n"""
    r"""(?P<body>.*?)^[ \t]*(?P=end)[ \t]*$""",
    re.DOTALL | re.MULTILINE,
)
SHELL_NAME = r"(?<![\w./-])(?:/\S*/)?(?:ba|da|k|z)?sh(?=\s|$)"
SHELL_BEFORE_HEREDOC = re.compile(rf"{SHELL_NAME}[^\n]*\Z")
PIPE_INTO_SHELL = re.compile(rf"\|[^\n|;&]*?{SHELL_NAME}")

EXPANSION = re.compile(rf"\\.|(?P<run>{SUBSTITUTION}|`(?:\\.|[^`\\])*`)", re.DOTALL)


class CannotTellError(Exception):
    """The script can't tell which PR a command merges, or what the PR changes."""


class Word(NamedTuple):
    text: str
    # The shell can turn an unquoted expansion into any number of words.
    has_unquoted_expansion: bool


class Opened(NamedTuple):
    """A `(` or a backtick that isn't closed yet."""

    text: str
    # The command the substitution is part of, up to it, or None for a plain `(`.
    words: list[Word] | None
    word: Word | None
    is_redirect_target: bool


class Merge(NamedTuple):
    # The PR as the command gives it, or None when it names none.
    pull_request: str | None
    repo: str | None


def runs_a_merge(text: str) -> bool:
    """Whether a `$(...)` or a pair of backticks in `text` holds a merge."""
    return any(
        match["run"] and MERGE_TEXT.search(match["run"])
        for match in EXPANSION.finditer(text)
    )


def without_heredoc(match: re.Match[str]) -> str:
    before = match.string[: match.start()].rpartition("\n")[2]
    if SHELL_BEFORE_HEREDOC.search(before) or PIPE_INTO_SHELL.search(match["rest"]):
        return f"{match['rest']}\n{match['body']}"
    if not match["quote"] and runs_a_merge(match["body"]):
        raise CannotTellError("a heredoc in the command runs a merge")
    return match["rest"]


def split_commands(text: str) -> list[list[Word]]:
    """The words of each simple command in `text`, in order, without its redirects
    and comments. The commands in an unquoted `$(...)` or pair of backticks come before the
    command it's in, since the shell runs them first. A heredoc is left out too, unless
    SHELL_BEFORE_HEREDOC or PIPE_INTO_SHELL matches its line. Its lines then count as
    commands. Neither matches every line that has a shell run its heredoc (FR-664-1)."""
    while (shorter := HEREDOC.sub(without_heredoc, text)) != text:
        text = shorter
    commands: list[list[Word]] = [[]]
    word: Word | None = None
    is_redirect_target = False
    opened: list[Opened] = []
    position = 0
    while position < len(text):
        token = TOKEN.match(text, position)
        if token is None:
            raise CannotTellError("the script can't read the shell command")
        position = token.end()
        kind = token.lastgroup
        part = token_text(token)
        if part is not None:
            unquoted = kind == "plain" and "$" in part
            word = Word(
                (word.text if word else "") + part,
                unquoted or (word is not None and word.has_unquoted_expansion),
            )
            continue
        if kind == "continuation":
            continue
        closes = bool(opened) and (opened[-1].text, token[0]) in (
            ("(", ")"),
            ("`", "`"),
        )
        if not closes and starts_substitution(token):
            if kind == "backtick":
                # The word reads as an expansion.
                word = Word((word.text if word else "") + "$", True)
            opened.append(Opened(token[0], commands.pop(), word, is_redirect_target))
            commands.append([])
            word, is_redirect_target = None, False
            continue
        if word is not None and not is_redirect_target:
            commands[-1].append(word)
        if word is not None or kind != "space":
            is_redirect_target = kind == "redirect"
        word = None
        if closes:
            outer = opened.pop()
            if outer.words is not None:
                if {"case", "in"} <= {word.text for word in commands[-1]}:
                    # This `)` can end a pattern of the `case`, not the `$(`.
                    raise CannotTellError("the command has a `case` in a `$(...)`")
                commands.append(outer.words)
                word, is_redirect_target = outer.word, outer.is_redirect_target
                continue
        elif token[0] == "(":
            opened.append(Opened("(", None, None, False))
        if kind == "separator":
            commands.append([])
    if word is not None and not is_redirect_target:
        commands[-1].append(word)
    if any(outer.words is not None for outer in opened):
        raise CannotTellError("the command has a `$(` or a backtick that isn't closed")
    return commands


def starts_substitution(token: re.Match[str]) -> bool:
    """Whether the token is a backtick, or the `(` of a `$(`."""
    return token[0] == "`" or (
        token[0] == "(" and token.string[: token.start()].endswith("$")
    )


def token_text(token: re.Match[str]) -> str | None:
    """What the token adds to the word it's in, or None when it's not part of a word."""
    text = token[0]
    kind = token.lastgroup
    if kind == "single":
        return text[1:-1]
    if kind == "double":
        if runs_a_merge(text):
            raise CannotTellError("a quoted part of the command runs a merge")
        return re.sub(r'\\(["\\])', r"\1", text[1:-1])
    if kind == "escape":
        return text[1:]
    return text if kind == "plain" else None


def commands_in(command: str) -> list[list[Word]]:
    try:
        return split_commands(command)
    except CannotTellError:
        # Claude Code runs the hook on each command it can't match against the hook's `if`
        # pattern, such as one with a `$(...)`, so most commands it runs on merge nothing.
        if MERGE_TEXT.search(command):
            raise
        return []


def program(word: Word) -> str:
    return word.text.rpartition("/")[2]


def split_at_merge(words: list[Word]) -> tuple[list[Word], list[Word]] | None:
    """The words before `gh pr merge` and its arguments, or None when `words` holds no
    merge."""
    if words and program(words[0]) in PROGRAMS_THAT_RUN_NO_WORDS:
        return None
    if [word.text for word in words[:2]] in (["command", "-v"], ["command", "-V"]):
        return None
    for index, word in enumerate(words):
        if program(word) != "gh":
            continue
        rest = words[index + 1 :]
        repo_flags: list[Word] = []
        for subcommand in ("pr", "merge"):
            while rest and re.match(r"-R|--repo(=|$)", rest[0].text):
                size = 2 if rest[0].text in ("-R", "--repo") else 1
                repo_flags += rest[:size]
                rest = rest[size:]
            if not rest or rest[0].text != subcommand:
                break
            rest = rest[1:]
        else:
            return words[:index], repo_flags + rest
    return None


def flags_in(argument: str) -> list[tuple[str, str | None]]:
    """Each flag in `argument` by its long name, with the value given in the same word, or
    None when there's none. `-sR=a/b` holds two flags."""
    if argument.startswith("--"):
        name, equals, value = argument.partition("=")
        return [(name, value if equals else None)]
    flags: list[tuple[str, str | None]] = []
    letters = argument[1:]
    while letters:
        name = LONG_FLAGS.get(letters[0], f"-{letters[0]}")
        letters = letters[1:]
        if name in FLAGS_WITH_VALUE and letters:
            value = letters[1:] if letters.startswith("=") else letters
            return [*flags, (name, value)]
        flags.append((name, None))
    return flags


def read_arguments(arguments: list[Word]) -> Iterator[tuple[str | None, str | None]]:
    """Each flag in the arguments of `gh pr merge` by its long name, with its value, and each
    other argument with None in place of a name."""
    texts = iter([word.text for word in arguments])
    for text in texts:
        if text == "--":
            for rest in texts:
                yield None, rest
        elif not text.startswith("-") or text == "-":
            yield None, text
        else:
            for name, value in flags_in(text):
                if name in FLAGS_WITH_VALUE and value is None:
                    yield name, next(texts, "")
                else:
                    yield name, value


def turns_off_merge(name: str | None, value: str | None) -> bool:
    return name in FLAGS_THAT_MERGE_NOTHING and (value is None or value in TRUE_VALUES)


def read_merge(arguments: list[Word]) -> Merge | None:
    """The merge that the arguments of `gh pr merge` ask for, or None when they ask for
    none."""
    if any(word.has_unquoted_expansion for word in arguments):
        raise CannotTellError("the shell fills in part of the command")
    named: list[str] = []
    repo = None
    for name, value in read_arguments(arguments):
        if turns_off_merge(name, value):
            return None
        if name is None:
            named.append(value or "")
        elif name == "--repo":
            repo = value
        elif name not in FLAGS_WITH_VALUE and name not in FLAGS_WITHOUT_VALUE:
            raise CannotTellError(f"the script doesn't know the flag {name}")
    if len(named) > 1:
        raise CannotTellError("the command names more than one PR")
    pull_request = named[0] if named else None
    for text in (pull_request or "", repo or ""):
        if "$" in text or "`" in text or text.startswith("-"):
            raise CannotTellError("the script can't read which PR the command names")
    return Merge(pull_request, repo)


def arguments_of(name: str, words: list[Word]) -> list[str]:
    """What follows the program `name` in a command, or an empty list when the command
    doesn't run it."""
    for index, word in enumerate(words):
        if program(word) == name:
            return [word.text for word in words[index + 1 :]]
    return []


def git_subcommand(words: list[Word]) -> str | None:
    rest = iter(arguments_of("git", words))
    for text in rest:
        if text in GIT_FLAGS_WITH_VALUE:
            next(rest, None)
        elif not text.startswith("-"):
            return text
    return None


def changes_folder_or_repo(words: list[Word], cwd: str) -> bool:
    """Whether a command can make a later `gh` in the same shell look at another folder or
    another repo."""
    texts = [word.text for word in words]
    if any(text.startswith(("GH_REPO=", "GH_HOST=")) for text in texts):
        return True
    if texts[0] in ("eval", "source", ".") or {"pushd", "popd"} & set(texts):
        return True
    if "set-default" in arguments_of("gh", words) or any(
        text.startswith(("-C", "--chdir")) for text in arguments_of("env", words)
    ):
        return True
    if "cd" not in texts:
        return False
    # A `cd` to the folder the command already runs in changes nothing, so it doesn't count.
    target = texts[texts.index("cd") + 1 :]
    return len(target) != 1 or (
        os.path.realpath(os.path.join(cwd, os.path.expanduser(target[0])))
        != os.path.realpath(cwd)
    )


def changes_branch(words: list[Word]) -> bool:
    return git_subcommand(words) in ("switch", "checkout") or (
        "checkout" in arguments_of("gh", words)
    )


def refuse_earlier_changes(merge: Merge, earlier: list[list[Word]], cwd: str) -> None:
    """Raises when what runs before the merge can change which PR it merges, since
    the script looks for the PR before any of it runs."""
    names_repo = merge.pull_request is not None and (
        merge.repo is not None or PR_URL.match(merge.pull_request) is not None
    )
    for words in earlier:
        if not words:
            continue
        if not names_repo and changes_folder_or_repo(words, cwd):
            raise CannotTellError("the command changes folder or repo before it merges")
        if merge.pull_request is None and changes_branch(words):
            raise CannotTellError("the command changes branch before it merges")


class GitHub:
    def __init__(self, cwd: str) -> None:
        self.cwd = cwd
        self.ends_at = time.monotonic() + SECONDS_FOR_GH

    def run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["gh", *arguments],
            cwd=self.cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            timeout=max(self.ends_at - time.monotonic(), 0),
            check=False,
        )

    def pull_request(self, merge: Merge) -> dict:
        named = [] if merge.pull_request is None else [merge.pull_request]
        repo = [] if merge.repo is None else ["--repo", merge.repo]
        fields = "number,url,body,headRefName,changedFiles"
        return json.loads(
            output(self.run("pr", "view", *named, *repo, "--json", fields))
        )

    def protected_paths(self, repo: str) -> list[str]:
        # With no ref, GitHub gives the default branch's copy (FR-664-5).
        reply = self.run("api", f"repos/{repo}/contents/{SETTINGS_FILE}")
        if reply.returncode == 1 and "HTTP 404" in reply.stderr:
            return []
        content = json.loads(output(reply))
        if content["encoding"] != "base64":
            raise CannotTellError(f"GitHub didn't give the text of {SETTINGS_FILE}")
        # Python has no tomllib before 3.11. An import at the top would then fail outside
        # main's try, and the merge would go ahead.
        import tomllib

        settings = tomllib.loads(base64.b64decode(content["content"]).decode())
        if "protected_files" not in settings:
            return []
        paths = settings["protected_files"].get("paths", [])
        if not isinstance(paths, list) or not all(
            isinstance(path, str) and path and not path.startswith("/")
            for path in paths
        ):
            raise CannotTellError(
                f"`paths` under [protected_files] in {SETTINGS_FILE} isn't valid"
            )
        return paths

    def files(self, repo: str, number: int) -> list[dict]:
        endpoint = f"repos/{repo}/pulls/{number}/files?per_page=100"
        pages = json.loads(output(self.run("api", "--paginate", "--slurp", endpoint)))
        return [file for page in pages for file in page]


def output(reply: subprocess.CompletedProcess[str]) -> str:
    if reply.returncode != 0:
        raise CannotTellError(f"gh failed: {reply.stderr.strip()}")
    return reply.stdout


def is_protected(path: str, paths: list[str]) -> bool:
    """Meets TD-647-1."""
    return any(
        path.startswith(entry) if entry.endswith("/") else path == entry
        for entry in paths
    )


def is_run_pr_that_lists(pull_request: dict, files: list[str]) -> bool:
    """Whether the PR is a run's, and its description lists each of `files` (FR-647-3)."""
    if not RUN_BRANCH.fullmatch(pull_request["headRefName"]):
        return False
    listed: list[str] = []
    in_list = False
    for line in pull_request["body"].splitlines():
        if line.startswith("## "):
            in_list = line.rstrip() == PROTECTED_FILES_HEADING
        elif in_list:
            listed.append(line)
    return all(
        any(line.startswith(f"- `{file}`: ") for line in listed) for file in files
    )


def reason_to_ask(merge: Merge, github: GitHub, *, pushes_first: bool) -> str | None:
    """Why the owner has to allow `merge`, or None when they don't."""
    pull_request = github.pull_request(merge)
    name = f"PR #{pull_request['number']} ({pull_request['url']})"
    # A prompt names the PR even when the rest of it can't be read (FR-664-2).
    try:
        return reason_to_ask_about(
            pull_request, name, github, pushes_first=pushes_first
        )
    except Exception as error:
        return f"{cannot_tell(error)} The PR: {name}"


def reason_to_ask_about(
    pull_request: dict, name: str, github: GitHub, *, pushes_first: bool
) -> str | None:
    url = PR_URL.fullmatch(pull_request["url"])
    if url is None:
        raise CannotTellError(f"{pull_request['url']} isn't a PR on github.com")
    repo = url[1]
    paths = github.protected_paths(repo)
    if not paths:
        return None
    files = github.files(repo, pull_request["number"])
    changed = {file["filename"] for file in files}
    changed |= {
        file["previous_filename"] for file in files if "previous_filename" in file
    }
    protected = sorted(path for path in changed if is_protected(path, paths))
    names = ", ".join(protected)
    unseen = None
    if len(files) < pull_request["changedFiles"] or len(files) >= MOST_FILES_LISTED:
        unseen = "GitHub doesn't list every file it changes"
    elif pushes_first:
        unseen = "the command pushes commits before it merges"
    if unseen is not None:
        found = f"It changes at least: {names}." if names else "So far it changes none."
        return (
            f"The hook can't tell every protected file that {name} changes, since"
            f" {unseen}. {found}"
        )
    if not protected or is_run_pr_that_lists(pull_request, protected):
        return None
    return (
        f"{name} changes protected files: {names}. {SETTINGS_FILE} on the repo's default"
        " branch lists them under [protected_files]."
    )


def another_shell_merges(words: list[Word], earlier: list[list[Word]]) -> bool:
    """Whether a command hands a merge to another shell, as an argument or, when the shell
    has no arguments, in text that an earlier command could pipe into it."""
    for index, word in enumerate(words):
        if program(word) in SHELLS:
            arguments = words[index + 1 :]
            if any(MERGE_TEXT.search(argument.text) for argument in arguments):
                return True
            return all(argument.text.startswith("-") for argument in arguments) and any(
                MERGE_TEXT.search(" ".join(other.text for other in command))
                for command in earlier
            )
    return False


def reason_for(
    words: list[Word], earlier: list[list[Word]], github: GitHub
) -> str | None:
    """Why the owner has to allow the simple command in `words`, or None when they
    don't."""
    parts = split_at_merge(words)
    if parts is None:
        if another_shell_merges(words, earlier):
            raise CannotTellError("the command has another shell run the merge")
        return None
    before, arguments = parts
    if any(program(word) == "xargs" for word in before):
        raise CannotTellError("xargs can fill in the PR")
    merge = read_merge(arguments)
    if merge is None:
        return None
    refuse_earlier_changes(merge, [*earlier, before], github.cwd)
    pushes_first = any(git_subcommand(command) == "push" for command in earlier)
    return reason_to_ask(merge, github, pushes_first=pushes_first)


def reasons(tool_call: dict) -> list[str]:
    """Why the owner has to allow each merge in the tool call that they have to allow."""
    commands = commands_in(tool_call["tool_input"]["command"])
    github = GitHub(tool_call["cwd"])
    found: list[str] = []
    for index, words in enumerate(commands):
        # One merge the script can't read doesn't hide what another one changes.
        try:
            reason = reason_for(words, commands[:index], github)
        except Exception as error:
            text = " ".join(word.text for word in words)
            reason = f"{cannot_tell(error)} The merge: {text}"
        if reason is not None and reason not in found:
            found.append(reason)
    return found


def cannot_tell(error: Exception) -> str:
    return (
        "The hook can't tell whether this merges a PR that changes a protected file:"
        f" {error if isinstance(error, CannotTellError) else repr(error)}."
    )


def merges(words: list[Word]) -> bool:
    """Whether the simple command in `words` runs a `gh pr merge` that merges, even one whose
    PR the script can't read."""
    parts = split_at_merge(words)
    return parts is not None and not any(
        turns_off_merge(name, value) for name, value in read_arguments(parts[1])
    )


def is_refused(tool_call: dict) -> bool:
    """Whether a subagent that FR-812-1 doesn't let merge goes to merge a PR."""
    # A main session started with `claude --agent` has an `agent_type` too, but no `agent_id`.
    if not tool_call.get("agent_id"):
        return False
    name = tool_call.get("agent_type")
    # FR-812-2.
    if not isinstance(name, str) or name in ("", RUN_SUPERVISOR):
        return False
    return any(
        merges(words) for words in commands_in(tool_call["tool_input"]["command"])
    )


def decide(tool_call: dict) -> tuple[str, str] | None:
    """The hook's `permissionDecision` and its reason, or None when it has none."""
    try:
        refused = is_refused(tool_call)
    except Exception:
        # A command the check can't read can be one that merges nothing, so it isn't refused.
        refused = False
    if refused:
        return "deny", REFUSAL
    found = reasons(tool_call)
    return ("ask", "\n".join(found)) if found else None


def main() -> None:
    try:
        decision = decide(json.loads(sys.stdin.buffer.read()))
    except Exception as error:
        decision = "ask", cannot_tell(error)
    if decision is not None:
        fields = {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision[0],
            "permissionDecisionReason": decision[1],
        }
        print(json.dumps({"hookSpecificOutput": fields}))


if __name__ == "__main__":
    main()
