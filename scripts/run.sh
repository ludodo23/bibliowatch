#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p data
exec .venv/bin/python -m bibliowatch.cli run >> data/scheduler.log 2>&1
