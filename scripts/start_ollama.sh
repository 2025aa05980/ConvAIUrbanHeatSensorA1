#!/usr/bin/env bash
# Start Ollama and load the NLU model on a lab GPU node (e.g. BITS Prayogshala).
# Safe to re-run: each step is skipped if already done.
# Usage:  bash scripts/start_ollama.sh        then:  USE_LLM=1 python -m src.app
set -euo pipefail

MODEL="${OLLAMA_MODEL:-qwen2.5:7b-instruct}"
export OLLAMA_MODELS="${OLLAMA_MODELS:-/workspace/ollama-models}"   # survives in /workspace if the node keeps it
LOG="${OLLAMA_LOG:-/workspace/ollama-serve.log}"

if ! command -v ollama >/dev/null 2>&1; then
  echo "Installing Ollama..."
  curl -fsSL https://ollama.com/install.sh | sh
fi

if ! curl -s localhost:11434/api/tags >/dev/null 2>&1; then
  echo "Starting ollama serve (no systemd in the container), log: $LOG"
  nohup ollama serve > "$LOG" 2>&1 &
  for _ in $(seq 1 30); do
    curl -s localhost:11434/api/tags >/dev/null 2>&1 && break
    sleep 1
  done
fi

if ! ollama list | grep -q "^${MODEL}"; then
  echo "Pulling $MODEL (about 4.7 GB)..."
  ollama pull "$MODEL"
fi

echo "Loading $MODEL into GPU memory (first load on a fresh node can take ~2 minutes)..."
ollama run "$MODEL" "hi" --keepalive 24h >/dev/null
ollama ps
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader || true
echo "Ready. Run:  USE_LLM=1 python -m src.app"
