#!/usr/bin/env bash
# Claude Code statusLine script
# Shows: model + effort | project + git branch | context tokens left/total | 5h % left/100 | 7d % left/100
#
# Canonical copy of this script. The active copy lives at ~/.claude/statusline-command.sh
# and is referenced from the global ~/.claude/settings.json via the "statusLine" key
# (see README.md in this folder for install/reuse instructions).

input=$(cat)

# --- Colors (ANSI, dim-friendly) ---
C_RESET="\033[0m"
C_MODEL="\033[36m"    # cyan
C_PROJECT="\033[33m"  # yellow
C_CTX="\033[35m"      # magenta
C_FIVE="\033[32m"     # green
C_WEEK="\033[34m"     # blue
C_SEP="\033[90m"      # gray

SEP=" ${C_SEP}|${C_RESET} "

# --- Helpers ---
# Abbreviate a token count: 1200000 -> 1.2M, 90000 -> 90k, 500 -> 500
fmt_num() {
  awk -v n="$1" 'BEGIN{
    if (n >= 1000000) { v = n/1000000; unit="M" }
    else if (n >= 1000) { v = n/1000; unit="k" }
    else { printf "%d", n; exit }
    if (v == int(v)) printf "%d%s", v, unit
    else printf "%.1f%s", v, unit
  }'
}

# Format a unix epoch (seconds) as local time; empty if not parseable
# $1 = epoch, $2 = date format (default HH:MM)
fmt_time() {
  [ -n "$1" ] && date -d "@$1" "${2:-+%H:%M}" 2>/dev/null
}

# --- Model + reasoning effort ---
model=$(echo "$input" | jq -r '.model.display_name // "?"')
effort=$(echo "$input" | jq -r '.effort.level // empty')
if [ -n "$effort" ]; then
  model_info="${C_MODEL}${model} (${effort})${C_RESET}"
else
  model_info="${C_MODEL}${model}${C_RESET}"
fi

# --- Project name + git branch ---
project_dir=$(echo "$input" | jq -r '.workspace.project_dir // .cwd // empty')
cwd=$(echo "$input" | jq -r '.cwd // .workspace.current_dir // empty')
project=$(basename "${project_dir:-$cwd}")

branch=$(git -C "$cwd" --no-optional-locks branch --show-current 2>/dev/null)
if [ -z "$branch" ]; then
  branch=$(echo "$input" | jq -r '.worktree.branch // empty')
fi
if [ -n "$branch" ]; then
  project_info="${C_PROJECT}${project} (${branch})${C_RESET}"
else
  project_info="${C_PROJECT}${project}${C_RESET}"
fi

# --- Context window: remaining/total tokens ---
ctx_total=$(echo "$input" | jq -r '.context_window.context_window_size // empty')
ctx_used=$(echo "$input" | jq -r '.context_window.total_input_tokens // empty')
ctx_info=""
if [ -n "$ctx_total" ] && [ -n "$ctx_used" ]; then
  ctx_remaining=$((ctx_total - ctx_used))
  ctx_info="${C_CTX}Ctx $(fmt_num "$ctx_remaining")/$(fmt_num "$ctx_total")tok${C_RESET}"
fi

# --- 5h usage: remaining/total percentage + reset time ---
five_used=$(echo "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty')
five_resets_at=$(echo "$input" | jq -r '.rate_limits.five_hour.resets_at // empty')
five_info=""
if [ -n "$five_used" ]; then
  five_remaining=$(awk -v u="$five_used" 'BEGIN{printf "%.0f", 100-u}')
  five_reset=$(fmt_time "$five_resets_at")
  if [ -n "$five_reset" ]; then
    five_info="${C_FIVE}5h ${five_remaining}%/100% (reset ${five_reset})${C_RESET}"
  else
    five_info="${C_FIVE}5h ${five_remaining}%/100%${C_RESET}"
  fi
fi

# --- 7d usage: remaining/total percentage + reset time ---
week_used=$(echo "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty')
week_resets_at=$(echo "$input" | jq -r '.rate_limits.seven_day.resets_at // empty')
week_info=""
if [ -n "$week_used" ]; then
  week_remaining=$(awk -v u="$week_used" 'BEGIN{printf "%.0f", 100-u}')
  week_reset=$(fmt_time "$week_resets_at" "+%a %H:%M")
  if [ -n "$week_reset" ]; then
    week_info="${C_WEEK}7d ${week_remaining}%/100% (reset ${week_reset})${C_RESET}"
  else
    week_info="${C_WEEK}7d ${week_remaining}%/100%${C_RESET}"
  fi
fi

# --- Assemble output (skip empty segments) ---
out="$model_info"
for seg in "$project_info" "$ctx_info" "$five_info" "$week_info"; do
  if [ -n "$seg" ]; then
    out="${out}${SEP}${seg}"
  fi
done

printf "%b\n" "$out"
