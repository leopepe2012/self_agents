#!/bin/bash
# Windows job of agent-contracts.yml, both event branches, on clean detached tree
source /tmp/p2/env.sh >/dev/null; export PYTHON=python CI_BASH='C:\Program Files\Git\bin\bash.exe' CI_JOBS=windows-knowledge-publication
E=$1
cd /tmp/p2/ci-A || exit 9
for ev in ${EVS:-pull_request:M-065 workflow_dispatch:M-066}; do
  e=${ev%%:*}; m=${ev##*:}; L=$E/$m-CI-A-windows-$e.log; D=$E/$m-CI-A-windows-$e
  { echo "CI-A replay job windows-knowledge-publication event=$e; tree $(git rev-parse HEAD) clean=$(git status --short | wc -l); $(python -V 2>&1); node $(node -v); OMP_SCOPE_AUTO_CONFIRM=${OMP_SCOPE_AUTO_CONFIRM-unset}"
    CI_EVENT=$e python 'C:\Users\leope\AppData\Local\Temp\p2\ci_replay.py' "$(cygpath -w "$D")" 1; echo "exit=$?"; } > $L 2>&1
  echo "$m $(tail -1 $L) $(sha256sum $L | cut -c1-64)"
done
