# The targets the project contract asks for, in the standards plugin's project-contract.md.
.PHONY: setup check test

# --locked fails when uv.lock doesn't match pyproject.toml, so setup never rewrites uv.lock, which
# the contract doesn't allow.
setup:
	uv sync --locked

check:
	bash tools/check-code.sh

# With no FILE, pytest gets src, the folder tools/check-code.sh runs the tests in. Otherwise it
# would look in the whole repo, and could run a test that make check doesn't, which the contract
# doesn't allow.
test:
	uv run --locked pytest $(or $(FILE),src)
