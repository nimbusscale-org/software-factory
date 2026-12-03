.PHONY: setup check test

setup:
	@true

check:
	python3 -m py_compile notes.py

test:
	@true

build/notes.py: notes.py
	+echo "built notes.py" >> build.log
	mkdir -p build
	cp notes.py build/notes.py
