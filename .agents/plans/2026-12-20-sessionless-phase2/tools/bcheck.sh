#!/bin/bash
# bcheck.sh UNIT... : compare current working-tree content (LF-normalized sha256) of each unit path with its expected postimage
# B06/B06b/B06c use the controlled re-baseline file
B=.agents/plans/2026-12-20-sessionless-phase2/evidence/B; rc=0
for u in "$@"; do
  src=$B/$u-fingerprint.txt; case $u in B06|B06b|B06c) src=$B/B06-chain-rebaseline-d8df22c.txt;; esac
  grep -E "^(path|unit $u path) " $src | grep -E "^path |^unit $u " | while read -r line; do
    p=$(sed -E 's/.*path ([^ ]+) preimage.*/\1/' <<<"$line"); post=$(grep -oE 'postimage [0-9a-f]{64}' <<<"$line" | cut -c11-)
    cur=$(tr -d '\r' < "$p" | sha256sum | cut -c1-64)
    [ "$cur" = "$post" ] && echo "$u $p post-ok" || echo "$u $p POST-DEV cur=$cur exp=$post"
  done
done
