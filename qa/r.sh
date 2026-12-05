#!/bin/bash
T=/home/anike/hqnn/_t_$$.py
cp "$1" $T; chown anike:anike $T
shift
su anike -c "source /home/anike/hqnn/runenv.sh && python $T $*"
rm -f $T
