#!/bin/sh
set -eu

ollama serve 
# &
# server_pid=$!
# trap 'kill "$server_pid" 2>/dev/null || true' EXIT

# until ollama list >/dev/null 2>&1; do
#     if ! kill -0 "$server_pid" 2>/dev/null; then
#         wait "$server_pid" || exit 1
#         exit 1
#     fi
#     sleep 2
# done

# ollama pull qwen2.5-coder:7b
# ollama pull nomic-embed-text

# wait "$server_pid"
