#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
PYTHON=python3
if [ -x .venv/bin/python ]; then
    PYTHON=.venv/bin/python
fi
if ! "$PYTHON" -c 'import pymupdf, sklearn, streamlit; assert tuple(map(int,streamlit.__version__.split(".")[:2])) >= (1,55)' >/dev/null 2>&1; then
    echo "Installing the app dependencies into .venv"
    python3 -m venv .venv
    PYTHON=.venv/bin/python
    "$PYTHON" -m pip install -r requirements.txt
fi
exec "$PYTHON" -m streamlit run app.py --server.address=127.0.0.1
