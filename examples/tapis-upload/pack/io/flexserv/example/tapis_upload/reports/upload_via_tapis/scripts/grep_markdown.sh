#!/bin/bash
set -eu

keyword=$(printf '%s' "$FCS_INPUT_JSON" | jq -r '.keyword')
mount_at=$(printf '%s' "$FCS_INPUT_JSON" | jq -r '.mount_at')
generated_file=$(printf '%s' "$FCS_INPUT_JSON" | jq -r '.generated_file')
tapis_path=$(printf '%s' "$FCS_INPUT_JSON" | jq -r '.tapis_path')
case "/$tapis_path/" in
    */./*|*/../*)
        printf '%s\n' 'Tapis path contains a dot segment' >&2
        exit 2
        ;;
esac

# Search the existing source in glob order, then the exact generated file.
# FCS applies each mount's filter to listing, metadata and direct reads.
matches=$(
    for file in "$mount_at"/*.md "$generated_file"; do
        if [ "$file" != "$generated_file" ] && [ ! -f "$file" ]; then
            continue
        fi
        if grep -F -e "$keyword" "$file"; then
            continue
        else
            status=$?
            [ "$status" -eq 1 ] || exit "$status"
        fi
    done
)
if [ -z "$matches" ]; then
    printf '%s\n' 'No matching Markdown lines' >&2
    exit 1
fi

jq -cn --arg text "$matches" --arg directory "${tapis_path%/*}" \
    --arg filename "${tapis_path##*/}" \
    '{text: ($text + "\n"), remote_directory: $directory, remote_filename: $filename}'
