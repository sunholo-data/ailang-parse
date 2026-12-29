#!/bin/sh
# Start command of the Docker image: docparse with the arguments given.
#
# The program runs in /app, so outputs written to the current folder stayed in
# the container and were lost. Write them to /data, where documents are mounted.
# Left alone: a DOCPARSE_OUTPUT_DIR the caller set, a missing or read-only /data,
# and --convert, which writes only the file it names unless an output dir is set.
if [ -z "${DOCPARSE_OUTPUT_DIR:-}" ] && [ -d /data ] && [ -w /data ]; then
  case " $* " in
    *" --convert "*) ;;
    *) export DOCPARSE_OUTPUT_DIR=/data ;;
  esac
fi
exec ailang run --entry main --caps IO,FS,Env --max-memory cgroup docparse/main.ail "$@"
