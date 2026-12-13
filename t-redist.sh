#!/bin/bash
./run-tests.py -d $1 -t bgp --limit 3
./run-tests.py -d $1 -t ospfv2 --limit 1
./run-tests.py -d $1 -t ospfv3 --limit 1
./run-tests.py -d $1 -t isis --limit 21
./run-tests.py -d $1 -t ripv2 --limit 21

