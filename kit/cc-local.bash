#!/usr/bin/env bash
# Sources docker/cc.local once per session, on the Mac, and reports what it
# set. The launcher runs it before the container starts.
#
# docker/cc.local is yours alone, and optional. It is sourced inside a
# function, with the arguments for Claude or bash as $@. It can:
#
#   - export the variables that docker/compose.local.yaml copies
#   - append to local_setup the commands to run inside before Claude
#   - name in skip_marketplaces the folder marketplaces to keep out
#   - add to nested_clones
#
# The arguments are the file descriptor to report on, the path of cc.local
# (empty when there is none), the repo, the count of nested_clones and each
# one, then the arguments for Claude or bash.
#
# The report is a list of fields, each ending in a NUL byte: local_setup, the
# count of skip_marketplaces and each one, the count of nested_clones and each
# one, then the count of exported variables and each one as NAME=value.
set -euo pipefail

# Names that start with _cc_ are the helper's own. repo and docker_dir are
# there for cc.local, as the bash launcher had them.
# shellcheck disable=SC2034 # repo is for cc.local
_cc_report=$1 _cc_local=$2 repo=$3 _cc_count=$4
shift 4
nested_clones=("${@:1:_cc_count}")
shift "$_cc_count"
# shellcheck disable=SC2034 # for cc.local
docker_dir=${_cc_local%/*}

load_local_overrides() {
  local_setup=true
  skip_marketplaces=()
  if [ -n "$_cc_local" ]; then
    # shellcheck source=/dev/null
    . "$_cc_local"
  fi
}

load_local_overrides "$@"

_cc_names=()
while IFS= read -r _cc_name; do
  case $_cc_name in _ | SHLVL) ;; *) _cc_names+=("$_cc_name") ;; esac
done < <(compgen -e)
{
  printf '%s\0' "$local_setup" "${#skip_marketplaces[@]}" \
    ${skip_marketplaces[@]+"${skip_marketplaces[@]}"} \
    "${#nested_clones[@]}" ${nested_clones[@]+"${nested_clones[@]}"} "${#_cc_names[@]}"
  for _cc_name in ${_cc_names[@]+"${_cc_names[@]}"}; do
    printf '%s=%s\0' "$_cc_name" "${!_cc_name}"
  done
} >&"$_cc_report"
