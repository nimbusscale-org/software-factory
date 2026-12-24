<!-- Restates TR-62, TR-63, FR-597-1, FR-598-1 and FR-790-1 for projects, which can't read the
factory's specs. -->

# Tests

The standards for a project's tests: which tests are written, how each one names the rule it checks,
how a project's UI is tested, and how an acceptance test is written. They cover each test a change
adds or changes. Tests already in a repo aren't changed to meet them, with three exceptions. A
comment that names a rule, and names the wrong one, or sits in the wrong place or form, is fixed
wherever it's found, since a reader trusts it. A test that names no rule gets a comment that names
one, since the test check script below flags it. An older test that checks what an issue's
acceptance tests check is deleted, or keeps only the part they don't check, as "A rule isn't tested
twice for the same case" below says.

A test is worth its cost when its expected value comes from somewhere the code's author didn't
write, such as a spec item or a test written before the work. A test written after the code copies
its expected values from that code. When the author misreads the issue, the code and the test are
wrong in the same way, and the test passes.

## Each test names the rule it checks

The rule is the ID of a spec item, such as an `FR`, `TR`, `TD` or `CS`, or the bug the test guards
against. For example, FR-5 says the loop refuses a run with fewer than 1 round. A test that passes
0 and checks for the refusal names FR-5. An item counts only when its own text holds the rule the
asserts check, so FR-5 isn't the rule of a test that checks the loop refuses 1,000 rounds, though
it's about rounds too.

The name goes in a comment right above the asserts that check the rule:

```python
# FR-5.
assert "at least 1 round" in str(error.value)
```

A comment can name several IDs, such as `# FR-5, FR-26.`, when the asserts below it check each of
them. When one test checks different rules in different asserts, each group of asserts gets its own
comment.

When the asserts check a detail of how the code meets an item, and no spec item holds that detail,
the comment names the item, then the detail:

```python
# AD-7: git gets the token only from the credential helper.
assert logins == [f"Basic {login}"]
```

*Why:* whoever changes or deletes an item then finds every test it could affect, and the detail
says how each one relates to it.

A detail says only how the code meets the item's own rule. It can't add a rule the item doesn't
hold, so `# FR-5: the loop refuses 1,000 rounds.` names no rule.

A test that guards against a bug names it with `Bug:` and a sentence that says what went wrong,
such as `# Bug: a settings file saved in Latin-1 was refused as invalid TOML.` The marker sets the
comment apart from other comments, so a reader can tell why the test is there. Like any comment,
it holds no issue number or date.

Sample text with a spec ID in it, such as a sample source file in a string, uses an ID with issue
number 0, such as `# FR-0-1.`, as "The fact is written down once" in `changing-items.md` says.

### Run the test check script

Before you count a change to a test as done, run the test check script, `check_tests.py` in this
folder, from the repo root: `python3 <this folder>/check_tests.py`. It needs git and Python 3.10 or
newer, and no other package. It reads the Python and TypeScript tests in each file git doesn't
ignore. It prints one line for each test whose body has no comment that names a spec ID or starts
with `Bug:`, with its file, its line and its name, and exits with 1 when it prints any. It exits
with 2 instead when it can't run, or can't read a test file, with the reason on stderr. It leaves
out every path that `[check_tests] ignore` in `software-factory.toml` at the repo root matches, if
the project sets it, such as test fixtures, which aren't the project's tests. The patterns are
written like a `.gitignore`. Give each test it prints a comment that names its rule, as above.

The script checks only that the comment is in the test's body. Check yourself that it sits right
above the asserts it's about, and that it names the rule they check.

## A test with no rule to name isn't written

A test that checks a helper returns the same list it returns today names nothing, so it isn't
written.

*Why:* each test costs something to read, write and keep up to date. A test with no rule to name
checks only that the code does what it does today, so it pays back none of that cost.

## A rule isn't tested twice for the same case

Before you write a test, search the project's tests for the ID of the rule it checks. If a test
already checks that rule for the same case, don't write another. A different number is the same
case, unless the code treats it differently.

When an issue's acceptance tests check what an older test checks, the implementer deletes the older
test as part of the work. If the older test also checks something else, it keeps only that part.

*Why:* a second test of the same case costs as much to keep up to date as the first, and catches
nothing the first one doesn't.

## A test checks behavior, not the wording of a comment, a doc or a prompt

A test checks what the code does, not the wording of a comment, a doc or a prompt, such as which
spec IDs a comment cites. It can check that a prompt and the code agree, such as that the prompt
names each command the code refuses. Text the code outputs, such as a command's last line, is what
it does, so a test can check it.

*Why:* a test of a comment's, a doc's or a prompt's wording has to change each time the wording
does. When the wording changes and the test doesn't, the test asserts something that's no longer
true.

## A test doesn't check a choice the code only writes down

A test doesn't check a choice that the code only writes down, such as which model a role uses or
which library the project is built on. A decision gets a test only when it changes what the system
does, and the test then checks what the system does.

*Why:* such a test only reads the choice back. It fails when someone changes the choice on purpose,
with nothing broken.

## A rule for every member of a set

When a rule covers every member of a set, such as "every role sets its cache life", the test checks
every member the system has when the test runs, not a list of today's members. For example, it runs
the whole system with fakes and checks each call it makes.

*Why:* a test that lists today's members still passes when a member added later breaks the rule.

## A requirement that names a setting

A test of a requirement that names a setting gives the setting a value of its own, and checks that
the code applies it. It never depends on the value the project ships with.

*Why:* the project can change the value for many reasons, such as what it costs, and still meet the
requirement. A test that depends on the value would then fail with nothing broken.

## How a project's UI is tested

### UI requirements

UI behavior that matters, such as a button's smallest size, is a requirement in the project's spec.
It's also in the acceptance criteria of the issue that builds it. The agent that writes the spec or
the issue proposes these requirements, and the owner approves them. A project with a UI also gets a
short list of basic requirements for every screen, such as that nothing is cut off.

### Which kind of test a UI criterion gets

An acceptance criterion about the UI gets a fast test in a simulated browser, such as jsdom. It gets
an end-to-end test, one that uses the project's app in a real browser as a user would, only when
nothing else can show that it's met. That's so for size, layout, scrolling and touch, which a
simulated browser doesn't work out.

A project with a UI also has a few end-to-end tests that go through the whole app.

"End-to-end tests" in `project-contract.md` says how a project runs them.

### An end-to-end test runs the same every time

- It fixes whatever is random, such as with a set seed.
- It waits for what it needs to appear, never for a set time.
- No agent takes part in it.

## How an acceptance test is written

An acceptance test checks one of an issue's acceptance criteria. It's written from them before the
work, just before the issue's run, as "An issue's acceptance tests" in `github.md` says. It
tests from the outside, through the project's commands, its API, its files or its UI, never its
internals.
It names the `FR` or `TR` it checks, as above. It fails before the work is done.

Once the issue's PR merges, an acceptance test is one of the project's tests like any other. While
a run works on the issue, the implementer can read and run it, and can change only its file's
comment lines. A comment line here is a line that holds a comment and nothing else, in a language
the factory reads: in a `.py` file, a line that starts with `#` after any spaces, and in a `.ts`,
`.tsx` or `.go` file, one that starts with `//`. A line inside a string or a `/* */` comment, each
line of a `.tsx` file that holds JSX or of a file in any other language, a comment at the end of a
line of code, a docstring, and a line that changes how the file is built or run, such as
`// @ts-ignore` or `//go:build ignore`, aren't comment lines. When the implementer changes any other
line of the file, the factory puts the whole file back as the run last took it in, from the issue's
acceptance branch or from a commit someone else put on the run branch. So a reviewer's finding about a
comment line, such as a rule comment that names the wrong spec item, goes to the implementer like
any other. Only the owner can fix a problem in any other line of the file. Write each comment in
an acceptance test as comment lines, so the implementer can fix it.

### What it calls is settled first

Before a test is written, the issue's Design section, or a spec item the issue lists, says what the
test calls that doesn't exist yet. That covers a command's flags, a function's name and arguments,
a file's path and format, and the output the test checks, such as an error message. A test checks
only what the issue or the specs say. When they don't say the exact output, it checks something
looser, such as that the command fails and names the bad flag.

*Why:* otherwise whoever writes the test picks the interface. The implementer then has to build
what the test picked, since it can change only the test's comment lines.

### Which items get one

Each item in the issue's Acceptance criteria that can be tested from the outside gets an acceptance
test. An item about the code's insides, such as how two modules call each other, may have none. The
implementer writes its test as part of the work. An item that only the wording of a prompt or a doc
meets gets no acceptance test.

### Where it goes

An acceptance test goes where the project keeps its tests, in a file named for what it tests, like
any other test file. Nothing in the name marks it as an acceptance test. It goes only in a new file,
never in a change to a file the repo already has. Anything the test needs, such as the data it
expects, goes in the test file itself, not in a file of its own.

*Why:* the implementer can change only the comment lines of any file that holds an acceptance
test. A test added to an existing file would lock every line of the file but its comment lines, so the implementer
couldn't fix or add the file's other tests. A run treats each file the issue's acceptance branch adds as a test file, and runs it, so
a data file there would fail as a test.

### It fails before the work

Run each file on its own, and see it fail. A test that passes before the work may not check it, so
fix it or drop it. "An issue's acceptance tests" in `github.md` says how the tests are pushed.
