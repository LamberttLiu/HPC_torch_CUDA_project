#!/usr/bin/env bash
# 在 WSL 中运行：bash lab/hello_world/cpu-build.sh
set -eo pipefail

source "$HOME/Ascend/cann/set_env.sh"

experiment="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
record="$experiment/results/cpu-build"
mkdir -p "$record"
cd "$record"
printf '==== Record Dir: %s ====\n' "$record"
printf '==== Start configure and build ====\n'

# 用 CMake 3.24+ 重新配置，复跑时也记录编译器路径和完整构建命令。
cmake --fresh -S "$experiment/src" -B build \
  -DCMAKE_ASC_RUN_MODE=cpu -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
  2>&1 | tee configure.log

cmake --build build --verbose --parallel 1 2>&1 | tee build.log

./build/demo 2>&1 | tee run.log
