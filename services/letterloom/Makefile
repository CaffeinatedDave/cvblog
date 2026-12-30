.PHONY: package test

package: .build/app.py .build/database.py .build/players.py .build/scores.py .build/enable.txt .build/rack-seeds.txt

.build:
	mkdir -p $@

.build/%.py: %.py | .build
	cp $< $@

.build/enable.txt: ../../static/projects/letterloom/enable.txt | .build
	cp $< $@

.build/rack-seeds.txt: .build/enable.txt build_seeds.py app.py | .build
	python3 -B build_seeds.py $< > $@.tmp && mv $@.tmp $@

test: package
	cd .build && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s ../tests
