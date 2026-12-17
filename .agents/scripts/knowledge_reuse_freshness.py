"""Stable static-check inputs and execution witnesses for the local cache."""
from check_knowledge_targets import (CheckError,canonical_digest,capture_v2_baseline,
    strict_v6_git_boundary,evidence_bytes,digest_bytes)


def reject(message):
    raise CheckError("explicit_reuse_invalid","Explicit reuse: "+message+"; fresh execution required")


def strict_static_fingerprint(root):
    """Same legacy fingerprint domain/encoding; never accept unreadable or linked inputs."""
    import hashlib
    import os
    import stat
    from run_cached_check import FINGERPRINT_ROOTS,EXCLUDED_PARTS,EXCLUDED_SUFFIXES,iter_fingerprint_files
    from impact_handoff_normalization import path_identity,ImpactError
    def inspect(path,*,directory):
        info=path.lstat()
        if (stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400
                or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
            reject("Unsafe static input: "+path.relative_to(root).as_posix())
    def failed(error):
        raise error
    files=[]
    for relative in FINGERPRINT_ROOTS:
        base=root
        for part in relative.split("/"):
            base=base/part
            try:
                inspect(base,directory=True)
            except FileNotFoundError:
                break
        else:
            excluded=EXCLUDED_PARTS if relative==".agents/orchestration" else EXCLUDED_PARTS-{"runtime"}
            for directory,dirs,names in os.walk(base,followlinks=False,onerror=failed):
                from pathlib import Path
                current=Path(directory)
                dirs[:]=[name for name in dirs if name not in excluded]
                for name in dirs:
                    inspect(current/name,directory=True)
                for name in names:
                    file=current/name
                    if file.suffix.lower() in EXCLUDED_SUFFIXES:
                        continue
                    inspect(file,directory=False)
                    files.append(file)
    files.sort(key=lambda p:p.relative_to(root).as_posix())
    if files!=iter_fingerprint_files(root):
        reject("Static input coverage differs from validator fingerprint domain")
    digest=hashlib.sha256()
    for file in files:
        ref=file.relative_to(root).as_posix()
        try:
            path_identity(root,ref)
        except ImpactError as exc:
            reject(str(exc))
        digest.update(ref.encode("utf-8")+b"\n")
        digest.update(digest_bytes(evidence_bytes(root,ref)).encode("ascii")+b"\n")
    return digest.hexdigest(),len(files)


def static_snapshot(root,controls=None,*,frontier=None):
    strict_v6_git_boundary(root,controls)
    workspace=canonical_digest(capture_v2_baseline(root,controls=controls,frontier=frontier))
    fingerprint,count=strict_static_fingerprint(root)
    if (canonical_digest(capture_v2_baseline(root,controls=controls,frontier=frontier))!=workspace
            or strict_static_fingerprint(root)!=(fingerprint,count)):
        reject("Workspace changed during input capture")
    return {"workspace_digest":workspace,"fingerprint":fingerprint,"fingerprint_files":count}


def witness_ref(workflow,cycle,case,command):
    digest=canonical_digest([workflow,cycle,case,command])
    return f".agents/orchestration/runtime/{workflow}-evidence/cached-checks/executed-{digest}.json"
