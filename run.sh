#!/bin/sh
# One command: set up Python the first time, then run the whole pipeline
# (src/pipeline/run.py). Options are passed on, e.g. ./run.sh --no-backup,
# or ./run.sh --mock to run on the invented mock export in data_mock/.
# The app (src/app/, local only):
#   ./run.sh --app        the pipeline, then the app
#   ./run.sh --app-only   the app on the output already made
# Add --mock to either for the mock output in data_mock/derived/. The app
# opens in your default browser at http://localhost:8501 once it is up;
# --no-browser leaves that to you.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 is needed: install Python 3.11 or newer (python.org), then run again."
    exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    echo "Python 3.11 or newer is needed; found $(python3 --version)."
    exit 1
fi
if [ ! -x .venv/bin/python ]; then
    echo "Setting up Python in .venv (first run only) ..."
    python3 -m venv .venv
fi
# Install the requirements when they changed since the last install.
if ! cmp -s requirements.txt .venv/requirements.installed; then
    echo "Installing requirements ..."
    .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
    cp requirements.txt .venv/requirements.installed
fi

# Take --app, --app-only and --no-browser out of the options; the rest go
# to the pipeline.
APP=""
MOCK=""
BROWSER=1
for a do
    shift
    case "$a" in
        --app) APP=after ;;
        --app-only) APP=only ;;
        --no-browser) BROWSER="" ;;
        *) [ "$a" = "--mock" ] && MOCK=1
           set -- "$@" "$a" ;;
    esac
done

if [ -z "$APP" ]; then
    exec .venv/bin/python -I -B src/pipeline/run.py "$@"
fi
if [ "$APP" = after ]; then
    .venv/bin/python -I -B src/pipeline/run.py "$@" \
        || echo "Some pipeline steps failed (see above); starting the app on what was made."
fi
if [ -n "$MOCK" ]; then
    LINKEDIN_DERIVED="$PWD/data_mock/derived"
    export LINKEDIN_DERIVED
fi
# A fixed port keeps the address the same; Streamlit stops with "Port 8501 is
# already in use" if an earlier run still holds it.
PORT=8501
URL="http://localhost:$PORT"
echo "Starting the app on this machine only: $URL (127.0.0.1). Stop it with Ctrl+C."
set -- .venv/bin/python -I -B -u -m streamlit run src/app/app.py \
    --server.address 127.0.0.1 --server.port "$PORT" --server.headless true \
    --browser.gatherUsageStats false
if [ -z "$BROWSER" ]; then
    exec "$@"
fi
# Headless keeps Streamlit from asking for an email on first run, so it opens
# no browser itself: pass its output through and open the browser once it
# says the app is ready.
"$@" 2>&1 | while IFS= read -r line; do
    printf '%s\n' "$line"
    case "$line" in
        *"You can now view your Streamlit app"*)
            .venv/bin/python -I -m webbrowser -t "$URL" >/dev/null 2>&1 || true ;;
    esac
done
