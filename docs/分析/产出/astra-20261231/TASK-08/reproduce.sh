#!/bin/sh
# 仅需 Node.js 20+ 与 POSIX sh；不安装 npm 包。业务输入、产出均从脚本路径定位。
set -eu
task_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
node "$task_dir/benchmark.mjs" --seed 20261231
exec node "$task_dir/verify.mjs"
