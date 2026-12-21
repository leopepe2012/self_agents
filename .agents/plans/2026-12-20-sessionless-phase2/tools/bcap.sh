# usage: bcap.sh UNIT path...   (after tester edit; preimage = current index blob; per-path patch = git diff -- path)
unit=$1; shift
cd F:/CodeSource/self_agents-sessionless-p2
E=.agents/plans/2026-12-20-sessionless-phase2/evidence/B; mkdir -p $E/$unit
A_TREE=82b5c732edf944bcb2108e0f8aa88ca36a09b38a
: > $E/$unit.patch
{ echo "unit $unit head $(git rev-parse HEAD) snapshotA-tests-tree $A_TREE"
  for f in "$@"; do
    p=$E/$unit/$(basename $f).patch
    git diff -- "$f" > $p; cat $p >> $E/$unit.patch
    pre=$(git show :$f | sha256sum | cut -c1-64)
    git add -- "$f"
    post=$(git show :$f | sha256sum | cut -c1-64)
    echo "path $f preimage $pre patch $(sha256sum < $p | cut -c1-64) postimage $post lines $(wc -l < $p)"
  done
  echo "combined-patch $(sha256sum < $E/$unit.patch | cut -c1-64) $E/$unit.patch"
  echo "index-tests-tree $(git write-tree --prefix=.agents/tests/)"; } > $E/$unit-fingerprint.txt
cat $E/$unit-fingerprint.txt
