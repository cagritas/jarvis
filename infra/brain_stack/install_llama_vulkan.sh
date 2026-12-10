#!/usr/bin/env bash
set -euo pipefail

BUILD_DIR="/tmp/llama-cpp-build"
INSTALL_BIN="/opt/jarvis/bin"

mkdir -p "$INSTALL_BIN"
rm -rf "$BUILD_DIR"

echo "Cloning ggml-org/llama.cpp into $BUILD_DIR..."
git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$BUILD_DIR"

cd "$BUILD_DIR"
cmake -B build -G Ninja \
  -DBUILD_SHARED_LIBS=OFF \
  -DGGML_VULKAN=ON \
  -DGGML_NATIVE=ON \
  -DCMAKE_BUILD_TYPE=Release \
  -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_EXAMPLES=OFF \
  -DLLAMA_BUILD_SERVER=ON

cmake --build build --config Release -j 12 --target llama-server llama-cli llama-bench

cp -f build/bin/llama-server build/bin/llama-cli build/bin/llama-bench "$INSTALL_BIN/"
chmod +x "$INSTALL_BIN/llama-server" "$INSTALL_BIN/llama-cli" "$INSTALL_BIN/llama-bench"

rm -rf "$BUILD_DIR"

echo "Verifying Vulkan device visibility..."
GGML_VK_VISIBLE_DEVICES=0 "$INSTALL_BIN/llama-server" --version
GGML_VK_VISIBLE_DEVICES=0 "$INSTALL_BIN/llama-server" --list-devices
