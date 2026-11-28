MODE ?= release

all:
	python build_amlFastLibrary.py $(MODE)

debug release fast:
	$(MAKE) all MODE=$@

.PHONY: all debug release fast
