#!/bin/sh
# Start command of the Docker image: docparse with the arguments given.
# Grants only what this run needs, like assets/bin/docparse.
set -eu

caps="IO,FS,Env"
model="" pdf=false convert=false

# --ai MODEL is an option of `ailang run`, so take it out of docparse's arguments.
n=$#
while [ "$n" -gt 0 ]; do
  arg=$1; shift; n=$((n - 1))
  case "$arg" in
    --ai)
      if [ "$n" -eq 0 ]; then
        echo "Error: --ai needs a model, e.g. --ai gemini-3.5-flash-lite" >&2; exit 1
      fi
      model=$1; shift; n=$((n - 1)); continue ;;
    --convert) convert=true ;;
    *.[pP][dD][fF]) pdf=true ;;
  esac
  set -- "$@" "$arg"
done

# The program runs in /app, so outputs written to the current folder stayed in
# the container and were lost. Write them to /data, where documents are mounted.
# Left alone: a DOCPARSE_OUTPUT_DIR the caller set, a missing or read-only /data,
# and --convert, which writes only the file it names unless an output dir is set.
if [ -z "${DOCPARSE_OUTPUT_DIR:-}" ] && ! $convert && [ -d /data ] && [ -w /data ]; then
  export DOCPARSE_OUTPUT_DIR=/data
fi

# PDFs are read with poppler, the only programs a run may start.
if $pdf; then
  caps="$caps,Process"
  set -- --process-allowlist pdftotext,pdfinfo,pdfimages,pdftoppm,pdftohtml \
    --process-timeout 20m docparse/main.ail -- "$@"
else
  set -- docparse/main.ail -- "$@"
fi

if [ -n "$model" ]; then
  caps="$caps,AI,Clock"
  set -- --ai "$model" "$@"
  # Asking for AI on a PDF means the model reads it, unless a backend was chosen.
  if $pdf; then export DOCPARSE_PDF_BACKEND="${DOCPARSE_PDF_BACKEND:-ai}"; fi
fi

exec ailang run --entry main --caps "$caps" --max-memory cgroup "$@"
