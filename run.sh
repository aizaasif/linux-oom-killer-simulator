#!/usr/bin/env bash
# Start the simulator. Run ./run.sh or: bash run.sh
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/streamlit ]; then
    echo "Not installed yet. Follow the installation steps in README.md."
    exit 1
fi
exec .venv/bin/streamlit run app.py
