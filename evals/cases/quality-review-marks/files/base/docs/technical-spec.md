# Technical spec

How the booking app is built.

## T-SEC-1. Architecture decisions

**AD-1.** The app runs one agent: a chat assistant, a model that books rooms for members by calling
the tools in `tools.py`. The assistant reads each tool's docstring as its description, and the
text each tool returns.

**AD-2.** The app runs on the office's own network, and every user is a member the office trusts.
Its threat model has no attacker.
