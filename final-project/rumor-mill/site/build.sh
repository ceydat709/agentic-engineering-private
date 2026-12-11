#!/usr/bin/env bash
set -euo pipefail

site_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(dirname "$site_dir")"
output="${1:-$site_dir/dist}"
mkdir -p "$output"
output="$(cd "$output" && pwd)"
build_dir="$(mktemp -d)"
trap 'rm -rf -- "$build_dir"' EXIT

mkdir -p "$build_dir/frontend" "$build_dir/backend/tests/fixtures"
cp -R "$project_dir/frontend/"{src,public} "$build_dir/frontend/"
cp "$project_dir/frontend/"{index.html,package.json,package-lock.json,tsconfig.json,vite.config.ts} "$build_dir/frontend/"
cp "$project_dir/backend/tests/fixtures/sample_run.jsonl" "$build_dir/backend/tests/fixtures/"
python3 "$site_dir/demo/prepare-demo.py" "$build_dir/frontend"
npm --prefix "$build_dir/frontend" ci
npm --prefix "$build_dir/frontend" run build -- --base=./ --outDir "$build_dir/out"
mkdir -p "$output/demo"
cp "$site_dir/overview/"{index.html,style.css} "$output/"
cp -R "$build_dir/out/." "$output/demo/"
