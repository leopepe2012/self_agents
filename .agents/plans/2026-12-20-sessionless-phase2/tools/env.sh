export PATH="C:\\Users\\leope\\AppData\\Local\\Microsoft\\WindowsApps;$PATH"
cd F:/CodeSource/self_agents-sessionless-p2
hdr(){ echo "cwd=$(pwd) head=$(git rev-parse --short HEAD) tree=$(git rev-parse HEAD^{tree})"; echo "python=$(python --version 2>&1) exe=$(python -c 'import sys;print(sys.executable)')"; echo "status:"; git status --short; echo "worktree-diff-sha256(tests)=$(git diff -- .agents/tests .omp/extensions | sha256sum | cut -c1-64)"; }
P(){ if [ -n "$2" ]; then echo "\$ python -m unittest discover -s .agents/tests -p '$1.py' -k '$2' -v"; python -m unittest discover -s .agents/tests -p "$1.py" -k "$2" -v 2>&1; else echo "\$ python -m unittest discover -s .agents/tests -p '$1.py' -v"; python -m unittest discover -s .agents/tests -p "$1.py" -v 2>&1; fi; echo "exit=$?"; }

# Default guard behaviour for all M verification runs; opt-in must not leak from the OMP host env.
unset OMP_SCOPE_AUTO_CONFIRM
