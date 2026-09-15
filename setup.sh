#!/bin/sh
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/pip ]; then
    if python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
        python3 -m venv .venv
    else
        uv venv --python 3.12 --seed .venv
    fi
fi
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
rm -f .venv/bin/snapdoc
printf '#!/bin/sh\nexec "$(dirname "$0")/python" "$(dirname "$0")/../../snapdoc.py" "$@"\n' > .venv/bin/snapdoc
chmod +x .venv/bin/snapdoc snapdoc.py
echo "CLI: .venv/bin/snapdoc <source> [--format markdown|text] [--lang eng] [-o out.md]"
echo "UI:  .venv/bin/streamlit run app.py"
