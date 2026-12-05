# Technical spec

How trips is built.

## T-SEC-1. The tool

**TR-1.** The tool shall run on any python3 from 3.10 on, with nothing to install.

**TR-2.** The tool shall write no file but trips.json, in the folder it runs in. A cache of an
outside service's answers is such a file too.

*Why:* the user copies trips.json alone between their computers, so a second file goes stale on one
of them.

**TD-1.** The tool uses only Python's standard library. This meets TR-1.

*Why:* every python3 has its standard library, and any other package would need installing.
