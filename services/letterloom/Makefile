.PHONY: package test

package: .build/app.py .build/enable.txt

.build:
	mkdir -p $@

.build/app.py: app.py | .build
	cp $< $@

.build/enable.txt: ../../static/projects/letterloom/enable.txt | .build
	cp $< $@

test: package
	cd .build && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s ../tests
