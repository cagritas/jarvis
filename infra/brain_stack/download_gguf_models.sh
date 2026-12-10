#!/usr/bin/env bash
set -euo pipefail

# Download quantized GGUF models for JARVIS local inference engines.
# Usage: ./infra/brain_stack/download_gguf_models.sh [--tier 32gb|16gb] [--dest /opt/jarvis/models]

TIER="32gb"
DEST="/opt/jarvis/models"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tier)
      TIER="$2"
      shift 2
      ;;
    --dest)
      DEST="$2"
      shift 2
      ;;
    *)
      echo "Usage: $0 [--tier 32gb|16gb] [--dest /opt/jarvis/models]" >&2
      exit 1
      ;;
  esac
done

mkdir -p "$DEST"

download_file() {
  local url="$1"
  local out="$2"
  if [[ -s "$out" ]]; then
    echo "[SKIP] Already present: $out"
    return 0
  fi
  echo "[GET ] $url -> $out"
  curl -fL --retry 3 --continue-at - -o "${out}.part" "$url"
  mv "${out}.part" "$out"
}

# 1. Fast Reflex & QA Log-Compression Sidecar (shared across tiers)
download_file \
  "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf" \
  "${DEST}/Qwen3-1.7B-Q4_K_M.gguf"

# 2. Local 1024-dim Multilingual Embeddings (shared across tiers)
download_file \
  "https://huggingface.co/gpustack/bge-m3-GGUF/resolve/main/bge-m3-Q8_0.gguf" \
  "${DEST}/bge-m3-Q8_0.gguf"

# 3. Primary Engineering Brain
if [[ "$TIER" == "32gb" ]]; then
  download_file \
    "https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF/resolve/main/Qwen3-Coder-30B-A3B-Instruct-IQ4_XS.gguf" \
    "${DEST}/Qwen3-Coder-30B-A3B-Instruct-IQ4_XS.gguf"
elif [[ "$TIER" == "16gb" ]]; then
  download_file \
    "https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF/resolve/main/qwen2.5-coder-14b-instruct-q4_k_m.gguf" \
    "${DEST}/qwen2.5-coder-14b-instruct-q4_k_m.gguf"
  echo ""
  echo "NOTE (16 GB Tier): Update --model in infra/brain_stack/systemd/jarvis-llm.service to"
  echo "  ${DEST}/qwen2.5-coder-14b-instruct-q4_k_m.gguf (and consider --ctx-size 16384 --parallel 1)."
else
  echo "Unsupported tier: $TIER (choose 32gb or 16gb)" >&2
  exit 1
fi

echo "=== Model download complete ($TIER tier -> $DEST) ==="
ls -lh "$DEST"/*.gguf
