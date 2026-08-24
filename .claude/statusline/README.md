# Claude Code statusLine config

Reusable copy of the custom Claude Code status line, so it can be reinstalled
on any machine instead of being recreated from scratch.

Shows: `model + effort | project + git branch | context tokens left/total | 5h % left/100 | 7d % left/100`

## Files

- `statusline-command.sh` — the status line script. Reads the JSON payload
  Claude Code feeds on stdin and prints one formatted line.

## Install / reuse on a new machine

1. Copy the script to the global Claude config dir:
   ```bash
   cp statusline-command.sh ~/.claude/statusline-command.sh
   ```
2. Point `~/.claude/settings.json` at it via the `statusLine` key:
   ```json
   {
     "statusLine": {
       "type": "command",
       "command": "bash ~/.claude/statusline-command.sh"
     }
   }
   ```

Requires `bash`, `jq`, and `awk` on PATH (Git Bash on Windows works).

## Updating

Edit `~/.claude/statusline-command.sh` directly when iterating, then copy the
final version back into this file so future machines/projects stay in sync.
