"""The page check's command: `check-page <address>`.

Its exit status is 0 when the page works, 1 when it's broken, with each reason on
stdout, and 2 when the page couldn't be checked.
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from software_factory.config import factory_config

OPEN_PAGE = Path(__file__).with_name("open-page.js")
REASONS = TypeAdapter(list[str])


class CouldNotCheckError(Exception):
    """The page couldn't be checked, so nothing shows whether it's broken."""


async def output_of(*command: str, env: dict[str, str] | None = None) -> str:
    """The command's stdout. Its stderr goes to this process's stderr."""
    try:
        process = await asyncio.create_subprocess_exec(
            *command, env=env, stdout=asyncio.subprocess.PIPE
        )
    except OSError as error:
        message = f"{command[0]} didn't start: {error}"
        raise CouldNotCheckError(message) from error
    stdout, _ = await process.communicate()
    if process.returncode != 0:
        message = f"{command[0]} ended with exit status {process.returncode}."
        raise CouldNotCheckError(message)
    return stdout.decode()


async def reasons_page_is_broken(address: str) -> list[str]:
    """Meets FR-791-8 and FR-791-9. The list is empty when the page works."""
    limit = factory_config().page_check.load_time_limit_seconds
    # Node finds a global package only through NODE_PATH.
    packages = (await output_of("npm", "root", "--global")).strip()
    env = {**os.environ, "NODE_PATH": packages}
    output = await output_of("node", str(OPEN_PAGE), address, str(limit), env=env)
    try:
        return REASONS.validate_json(output)
    except ValidationError as error:
        message = f"The page's check printed no list of reasons: {output!r}"
        raise CouldNotCheckError(message) from error


def web_address(text: str) -> str:
    if not text.startswith(("http://", "https://")):
        message = f"{text!r} doesn't start with http:// or https://."
        raise argparse.ArgumentTypeError(message)
    return text


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Checks that the page at an address works in a real browser.",
    )
    parser.add_argument(
        "address", type=web_address, help="the page's address, such as https://..."
    )
    address: str = parser.parse_args().address
    try:
        reasons = asyncio.run(reasons_page_is_broken(address))
    except CouldNotCheckError as error:
        # Meets FR-791-10.
        sys.stderr.write(f"The page couldn't be checked: {error}\n")
        sys.exit(2)
    if reasons:
        sys.stdout.write("".join(f"{reason}\n" for reason in reasons))
        sys.exit(1)
    sys.stdout.write("The page works.\n")
