#!/bin/bash
# Builds the release binary and copies it into BenchMonitor.app. Run this after any source
# change; `swift build` alone updates .build/release but not the app bundle's copy.
set -euo pipefail
cd "$(dirname "$0")"
swift build -c release
mkdir -p BenchMonitor.app/Contents/MacOS
cp .build/release/mac_bench_monitor BenchMonitor.app/Contents/MacOS/mac_bench_monitor
echo "Built BenchMonitor.app. Launch with: open BenchMonitor.app"
echo "(or run tools/bench/mac_bench_monitor/BenchMonitor.app/Contents/MacOS/mac_bench_monitor from a Terminal to see console output)"
