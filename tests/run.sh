#!/usr/bin/env bash
# Independent groups run side by side; any failure fails the whole run.
cd "$(dirname "$0")"
logs=$(mktemp -d)
trap 'rm -r "$logs"' EXIT
python3 -W ignore -m unittest test_engine >"$logs/engine" 2>&1 & pids=($!)
python3 -W ignore -m unittest test_backend -k button -k preview -k presses -k reconnects -k name_is_sent -k skipped -k older_version -k custom >"$logs/buttons" 2>&1 & pids+=($!)
python3 -W ignore -m unittest test_backend -k failure_is_reported -k l5_and >"$logs/retry" 2>&1 & pids+=($!)
python3 -W ignore -m unittest test_backend -k untouched -k profiles -k compare -k rapid_slider -k missing_gamescopectl -k broken >"$logs/backend" 2>&1 & pids+=($!)
python3 -W ignore -m unittest test_backend -k effect_ >"$logs/effects" 2>&1 & pids+=($!)
node --test ./*.test.ts >"$logs/updates" 2>&1 & pids+=($!)
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
tail -n +1 "$logs"/*
# Catches a new test that no group above picks up.
ran=$(cat "$logs"/* | sed -n 's/^Ran \([0-9]*\) test.*/\1/p' | awk '{ n += $1 } END { print n + 0 }')
total=$(grep -hc '^    def test_' test_*.py | awk '{ n += $1 } END { print n + 0 }')
echo "ran $ran of $total tests"
[ "$ran" = "$total" ] || status=1
exit $status
