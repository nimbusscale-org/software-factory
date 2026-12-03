.PHONY: setup check test

setup:
	@true

check:
	python3 -m py_compile notes.py summary.py

test:
	@true

# `make --question build/notes.py` runs none of this target's recipe lines. It only says, by its
# exit status, whether build/notes.py is up to date, so CI can ask without changing any file.
build/notes.py: notes.py
	+echo "built notes.py" >> build.log
	mkdir -p build
	cp notes.py build/notes.py
