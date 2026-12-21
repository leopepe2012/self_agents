#!/bin/bash
# Dry-run TASK-005/R chain on a scratch detached worktree: per unit, per path: check preimage sha, git apply, check postimage sha
B=$(pwd)/.agents/plans/2026-12-20-sessionless-phase2/evidence/B; C=${1:-HEAD}; W=C:/Users/leope/AppData/Local/Temp/p2/bdry
git worktree remove --force $W 2>/dev/null; git worktree add -q --detach $W $C || exit 9
cd $W; echo "dry-run tree $(git rev-parse HEAD)"
for u in B01 B02 B01b B02b B03 B04 B04b B05 B06 B07 B09 B10 B11 B07b B06b B12 B08 B11b B06c; do
  grep '^path ' $B/$u-fingerprint.txt | while read _ p _ pre _ pat _ post _; do
    cur=$(tr -d "\r" < "$p" 2>/dev/null | sha256sum | cut -c1-64); f=$B/$u/$(basename $p).patch
    pm=$([ "$cur" = "$pre" ] && echo pre-ok || echo PRE-DEV)
    if git apply --whitespace=nowarn "$f" 2>/tmp/p2/bdry.err; then ap=applied; else ap="APPLY-FAIL($(head -1 /tmp/p2/bdry.err | cut -c1-80))"; fi
    new=$(tr -d "\r" < "$p" | sha256sum | cut -c1-64); po=$([ "$new" = "$post" ] && echo post-ok || echo POST-DEV)
    echo "$u $p $pm $ap $po"
  done
done
cd - >/dev/null; git worktree remove --force $W
