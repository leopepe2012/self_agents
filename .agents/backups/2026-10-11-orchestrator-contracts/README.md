# Orchestrator contracts restructuring backup

This directory preserves the initial versions of all 16 tracked artifacts
changed by the 2026-10-11 orchestrator-contracts restructuring. It is
historical reference material only; validators and active workflow instructions
must not read it.

Source revision: `3bddc0c378de5d7e93e35b46fa58875bd34fe6b3`

Seven entries are byte-for-byte workspace copies captured before their edits.
The remaining nine are recovered from the initial clean Git commit after the
edits; those blobs preserve Git's LF bytes and may therefore differ from the
pre-edit workspace newline form. Their provenance, source blobs, sizes, and
SHA-256 hashes are in [`MANIFEST.md`](MANIFEST.md). [`TRACE.md`](TRACE.md)
maps original sections to their active destinations.

This backup's `.gitattributes` disables Git text normalization for its archived `.agents/**` files so staging and checkout preserve their manifest-recorded bytes.

## Restore safely

1. Inspect the current working tree and the intended source file before copying
   anything from this archive.
2. Restore only the named file required for a rollback from its matching path
   under this directory.
3. Verify its SHA-256 against `MANIFEST.md` after restoration. For a
   Git-recovered artifact, preserve its archived LF bytes or consciously apply
   the repository's checkout line-ending policy.
4. Do not recursively copy this directory over `.agents`; that can overwrite
   unrelated changes made after this snapshot.
