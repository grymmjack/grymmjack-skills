#!/usr/bin/env bash
# Activity logger hook for Claude Code.
#
# Writes a structured plain-text log to .claude/activity.log designed for lnav.
# Each event begins with a header line:
#
#   <ISO8601-ts>  <LEVEL>  <ev>  <summary>
#
# followed by zero or more indented body lines beginning with "  | " (stdout
# content), "  ! " (stderr), or "  > " (user prompts / agent prompts). lnav's
# regex format attributes the indented lines to the preceding header, so the
# entire event reads as one collapsible log entry in the viewer.
#
# Wired by the grymmjack-skills plugin's hooks/hooks.json (or by hand in ~/.claude/settings.json):
#   - PreToolUse  (Bash|Agent)   logs the launch
#   - PostToolUse (Bash|Agent)   logs stdout/stderr/response
#   - UserPromptSubmit           logs the user's prompt
#
# OFF BY DEFAULT. Set CLAUDE_ACTIVITY_LOG=1 to turn it on, e.g. in the "env" object
# of ~/.claude/settings.json. The log holds your prompts and raw command output,
# secrets included, inside the project: gitignore .claude/activity.log first.
#
# Open with: lnav .claude/activity.log
# Useful lnav keys:
#   /regex   search; n / N for next / prev
#   e / E    next / prev error  (interrupted commands)
#   w / W    next / prev warning  (stderr present)
#   :filter-in INTERRUPTED       show only red entries
#   :filter-in "prompt|bash_end" focus on results
#   P        pretty-print the JSON view of this line
#   t        toggle raw-text view (shows the underlying log bytes)

set -u

# Opt-in: installing the plugin must never start recording on its own.
[ "${CLAUDE_ACTIVITY_LOG:-0}" = 1 ] || exit 0

# The log is for reading in lnav on your own machine. In a cloud session (claude.ai
# chats, Claude Code on the web) it would only leave .claude/activity.log in the repo.
[ "${CLAUDE_CODE_REMOTE:-}" = true ] && exit 0

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
LOG_FILE="$PROJECT_DIR/.claude/activity.log"
MAX_LINES=80      # cap stdout/stderr lines per record
MAX_CHARS=8000    # cap total bytes shown per stream
SUMMARY_MAX=200   # cap chars in the one-line summary

input="$(cat)"
[ -z "$input" ] && exit 0

mkdir -p "$(dirname "$LOG_FILE")" 2>/dev/null || exit 0
command -v jq >/dev/null 2>&1 || exit 0

event=$(printf '%s' "$input" | jq -r '.hook_event_name // empty')
tool=$(printf '%s'  "$input" | jq -r '.tool_name // empty')

# Local ISO 8601 with offset; lnav parses %Y-%m-%dT%H:%M:%S%z natively.
ts=$(date +"%Y-%m-%dT%H:%M:%S%z")

emit_header() {
    # $1=LEVEL  $2=ev  $3=summary
    local lvl="$1" ev="$2" summary="$3"
    # Cap summary length and collapse newlines.
    summary=$(printf '%s' "$summary" | awk -v max="$SUMMARY_MAX" '
        BEGIN { ORS = ""; out = "" }
        {
            if (NR > 1) out = out " | "
            out = out $0
        }
        END {
            gsub(/[[:space:]]+/, " ", out)
            if (length(out) > max) out = substr(out, 1, max - 1) "…"
            print out
        }')
    printf '%s  %-7s  %-12s  %s\n' "$ts" "$lvl" "$ev" "$summary" >> "$LOG_FILE"
}

emit_body() {
    # $1=prefix (e.g., "  | ", "  ! ", "  > ")  stdin=body text
    local prefix="$1"
    awk -v prefix="$prefix" -v max_lines="$MAX_LINES" -v max_chars="$MAX_CHARS" '
        BEGIN { lines = 0; chars = 0; truncated = 0 }
        {
            lines++
            chars += length($0) + 1
            if (lines > max_lines || chars > max_chars) {
                if (!truncated) { print prefix "...[truncated]"; truncated = 1 }
                next
            }
            print prefix $0
        }
    ' >> "$LOG_FILE"
}

case "$event" in
    UserPromptSubmit)
        prompt=$(printf '%s' "$input" | jq -r '.prompt // ""')
        [ -z "$prompt" ] && exit 0
        summary=$(printf '%s' "$prompt" | head -1)
        emit_header "NOTICE" "prompt" "$summary"
        printf '%s' "$prompt" | emit_body "  > "
        ;;

    PreToolUse)
        case "$tool" in Bash|Agent) ;; *) exit 0 ;; esac
        if [ "$tool" = "Bash" ]; then
            cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // ""')
            desc=$(printf '%s' "$input" | jq -r '.tool_input.description // ""')
            bg=$(printf '%s'  "$input" | jq -r '.tool_input.run_in_background // false')
            timeout_ms=$(printf '%s' "$input" | jq -r '.tool_input.timeout // ""')
            cwd=$(printf '%s'  "$input" | jq -r '.cwd // ""')

            sum="${desc:+$desc — }${cmd}"
            [ "$bg" = "true" ] && sum="[BG] $sum"
            [ -n "$timeout_ms" ] && sum="[t=${timeout_ms}ms] $sum"
            emit_header "INFO" "bash_start" "$sum"
            [ -n "$cwd" ] && printf '  > cwd: %s\n' "$cwd" >> "$LOG_FILE"
            printf '%s' "$cmd" | emit_body "  $ "
        else
            subagent=$(printf '%s' "$input" | jq -r '.tool_input.subagent_type // "general-purpose"')
            agent_desc=$(printf '%s' "$input" | jq -r '.tool_input.description // ""')
            agent_prompt=$(printf '%s' "$input" | jq -r '.tool_input.prompt // ""')
            agent_bg=$(printf '%s' "$input"  | jq -r '.tool_input.run_in_background // false')

            sum="${agent_desc} (${subagent})"
            [ "$agent_bg" = "true" ] && sum="[BG] $sum"
            emit_header "INFO" "agent_start" "$sum"
            printf '%s' "$agent_prompt" | emit_body "  > "
        fi
        ;;

    PostToolUse)
        case "$tool" in Bash|Agent) ;; *) exit 0 ;; esac
        if [ "$tool" = "Bash" ]; then
            desc=$(printf '%s' "$input" | jq -r '.tool_input.description // ""')
            stdout_raw=$(printf '%s' "$input" | jq -r '.tool_response.stdout // ""')
            stderr_raw=$(printf '%s' "$input" | jq -r '.tool_response.stderr // ""')
            interrupted=$(printf '%s' "$input" | jq -r '.tool_response.interrupted // false')

            stdout_lines=$(printf '%s' "$stdout_raw" | awk 'END{print NR}')
            stderr_lines=$(printf '%s' "$stderr_raw" | awk 'END{print NR}')

            if [ "$interrupted" = "true" ]; then
                lvl="ERROR"; status="INTERRUPTED"
            elif [ -n "$stderr_raw" ] && [ "$stderr_raw" != "null" ]; then
                lvl="WARNING"; status="stderr"
            else
                lvl="INFO"; status="ok"
            fi

            sum="[${status}] ${stdout_lines}L stdout"
            [ "${stderr_lines:-0}" -gt 0 ] 2>/dev/null && sum="$sum / ${stderr_lines}L stderr"
            [ -n "$desc" ] && sum="$sum — $desc"
            emit_header "$lvl" "bash_end" "$sum"

            if [ -n "$stdout_raw" ] && [ "$stdout_raw" != "null" ]; then
                printf '%s' "$stdout_raw" | emit_body "  | "
            fi
            if [ -n "$stderr_raw" ] && [ "$stderr_raw" != "null" ]; then
                printf '%s' "$stderr_raw" | emit_body "  ! "
            fi
        else
            response_raw=$(printf '%s' "$input" | jq -r '.tool_response // ""')
            agent_desc=$(printf '%s' "$input" | jq -r '.tool_input.description // ""')
            response_lines=$(printf '%s' "$response_raw" | awk 'END{print NR}')

            sum="[ok] ${response_lines}L response"
            [ -n "$agent_desc" ] && sum="$sum — $agent_desc"
            emit_header "INFO" "agent_end" "$sum"
            if [ -n "$response_raw" ] && [ "$response_raw" != "null" ]; then
                printf '%s' "$response_raw" | emit_body "  | "
            fi
        fi
        ;;
esac

exit 0
