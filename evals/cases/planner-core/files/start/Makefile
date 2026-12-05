.PHONY: setup test

# There's nothing to install (TD-1).
setup:
	@true

test:
	python3 -m unittest $(or $(FILE),discover -s tests)
