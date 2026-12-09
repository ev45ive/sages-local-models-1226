#!/bin/sh
# Starts the Ollama server, then (in the background of the same container):
#   1. pulls the base models listed in OLLAMA_PULL (space separated),
#   2. builds one model per /modelfiles/<name>.Modelfile as "<name>".
# Setup errors are logged but never stop the server.

ollama serve &
server_pid=$!
trap 'kill -TERM "$server_pid" 2>/dev/null' TERM INT

until ollama list >/dev/null 2>&1; do
  kill -0 "$server_pid" 2>/dev/null || exit 1
  sleep 1
done

for model in $OLLAMA_PULL; do
  echo "[setup] pull $model"
  ollama pull "$model" || echo "[setup] FAILED to pull $model"
done

for file in /modelfiles/*.Modelfile; do
  [ -e "$file" ] || continue
  name=$(basename "$file" .Modelfile)
  echo "[setup] create $name from $file"
  ollama create "$name" -f "$file" || echo "[setup] FAILED to create $name"
done

echo "[setup] done"
wait "$server_pid"
