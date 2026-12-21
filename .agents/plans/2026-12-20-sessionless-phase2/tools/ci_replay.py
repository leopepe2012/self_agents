"""Local replay of .github/workflows/agent-contracts.yml (event=pull_request).
Runs every `run` step of every job (matrix expanded) with bash -eo pipefail;
jobs run in a small parallel pool (CI runs jobs on separate runners).
Usage: python ci_replay.py <logdir> [workers]
"""
import concurrent.futures as cf, itertools, os, re, subprocess, sys, tempfile, time
import yaml

ROOT = os.getcwd()
WF = yaml.safe_load(open('.github/workflows/agent-contracts.yml', encoding='utf-8'))
LOGDIR = sys.argv[1]
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
EVENT = os.environ.get('CI_EVENT', 'pull_request')

def cond_ok(expr):
    if expr is None:
        return True
    if expr.replace(" ", "") == "${{!cancelled()}}":
        return True
    m = re.fullmatch(r"github\.event_name\s*(==|!=)\s*'([^']+)'", expr.strip())
    if not m:
        raise SystemExit(f'unsupported if: {expr}')
    return (EVENT == m.group(2)) == (m.group(1) == '==')

def expand(job):
    matrix = (job.get('strategy') or {}).get('matrix') or {}
    keys = [k for k in matrix if k not in ('include', 'exclude')]
    return [dict(zip(keys, v)) for v in itertools.product(*(matrix[k] for k in keys))] if keys else [{}]

def subst(text, mx):
    return re.sub(r'\$\{\{\s*matrix\.(\w+)\s*\}\}', lambda m: str(mx[m.group(1)]), text)

def run_job(name, job, mx):
    label = name + ''.join(f'-{k}{v}' for k, v in mx.items())
    tmp = tempfile.mkdtemp(prefix='ci-' + label + '-')
    out = []
    for i, step in enumerate(job['steps']):
        if 'run' not in step:
            continue
        sname = subst(step.get('name') or step['run'].splitlines()[0], mx)
        if os.environ.get("CI_SKIP_NODE") == "1" and re.search(r"\bnode\b|npm|\.mjs", step["run"]):
            out.append((label, i, sname, "blocked(no-node)", 0.0)); continue
        if not cond_ok(step.get('if')):
            out.append((label, i, sname, 'skipped(if)', 0.0)); continue
        env = dict(os.environ)
        env.pop('OMP_SCOPE_AUTO_CONFIRM', None)
        env.update({k: str(v) for k, v in (step.get('env') or {}).items()})
        env.update({'RUNNER_TEMP': tmp, 'CI': 'true', 'GITHUB_EVENT_NAME': EVENT})
        script = subst(step['run'], mx)
        log = os.path.join(LOGDIR, f'{label}--{i:02d}.log')
        t0 = time.time()
        with open(log, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(f'# job={label} step={i} name={sname}\n# run:\n{script}\n# ---\n'); fh.flush()
            rc = subprocess.run([os.environ.get('CI_BASH', 'bash'), '--noprofile', '--norc', '-eo', 'pipefail', '-c', script],
                                cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT).returncode
            fh.write(f'\n# exit={rc}\n')
        dt = time.time() - t0
        out.append((label, i, sname, f'exit={rc}', dt))
        print(f'[{time.strftime("%H:%M:%S")}] {label} #{i} exit={rc} {dt:.0f}s {sname}', flush=True)
    return out

os.makedirs(LOGDIR, exist_ok=True)
ONLY = set(filter(None, os.environ.get("CI_JOBS", "").split(",")))
work = [(n, j, mx) for n, j in WF["jobs"].items() if not ONLY or n in ONLY for mx in expand(j)]
print(f'jobs={len(work)} event={EVENT} workers={WORKERS}', flush=True)
res = []
with cf.ThreadPoolExecutor(WORKERS) as ex:
    for r in ex.map(lambda w: run_job(*w), work):
        res.extend(r)
print('\n## SUMMARY')
bad = 0
for label, i, sname, status, dt in sorted(res):
    print(f'{status:12} {dt:7.0f}s  {label} #{i} {sname}')
    bad += status.startswith('exit=') and status != 'exit=0'
print(f'steps={len(res)} failed={bad}')
sys.exit(1 if bad else 0)
