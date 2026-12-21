#!/bin/bash
# Run inside WSL Ubuntu: ubuntu-latest jobs of agent-contracts.yml on Linux, node steps blocked (user decision)
set -u
C=$1; M=$2; EV=/mnt/f/CodeSource/self_agents-sessionless-p2/.agents/plans/2026-12-20-sessionless-phase2/evidence
rm -rf ~/p2ci && git clone -q --no-checkout /mnt/f/CodeSource/self_agents ~/p2ci && git -C ~/p2ci -c advice.detachedHead=false checkout -q --detach "$C" || exit 9
cp /mnt/c/Users/leope/AppData/Local/Temp/p2/ci_replay.py ~/ci_replay.py
mkdir -p ~/p2bin && ln -sf "$(command -v python3)" ~/p2bin/python && export PATH=~/p2bin:$PATH   # setup-python equivalent: python -> python3.12
cd ~/p2ci
L=$EV/$M-CI-linux-wsl-$C.log; D=$EV/$M-CI-linux-wsl-$C
{ echo "CI-A replay ubuntu jobs on WSL $(. /etc/os-release; echo $PRETTY_NAME); tree $(git rev-parse HEAD) clean=$(git status --short | wc -l); $(python3 -V); node=$(command -v node || echo absent) -> node steps blocked (user decision); event=pull_request"
  env -u OMP_SCOPE_AUTO_CONFIRM CI_SKIP_NODE=1 CI_EVENT=pull_request CI_JOBS=validate,default-activation,lifecycle-diagnostics,unit,candidate-integration \
    python3 ~/ci_replay.py "$D" 3; echo "exit=$?"; } > $L 2>&1
echo "$M $(tail -1 $L) $(sha256sum $L | cut -c1-64)"
