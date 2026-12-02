#!/bin/bash
# Proves the template still produces a working service.
#
# A template is not source that anyone compiles directly: it is
# scaffolding, and a change to it is only known to be good once a
# function has been built from it and answered a request. Checking the
# files parse is not enough -- a template can parse, build, and still
# serve the platform's placeholder because a handler landed at the wrong
# depth, which no unit test in the template can see.
#
# So this does what a team does on their first morning: scaffold a
# function, build it, run it, and ask it something.
#
#   bash verify.sh              build and check every template here
#   KEEP_IMAGE=true bash ...    leave the image behind to inspect
set -euo pipefail

CLI=faas-cli
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"

if ! command -v $CLI >/dev/null 2>&1; then
  echo "faas-cli is required: curl -sSL https://cli.openfaas.com | sh" >&2
  exit 1
fi

echo "Verifying with faas-cli $($CLI version --short-version)"

# A scaffolded function and its stack file are build output. Removing
# them first is what makes a second run mean the same as the first.
cleanup() {
  for template in $(templates); do
    rm -rf "$HERE/${template}-ci"
  done
  rm -f "$HERE/stack.yaml" "$HERE/stack.yml" "$HERE/${FUNC:-}.yml"
}

templates() {
  for dir in "$HERE"/template/*/; do
    basename "${dir%/}"
  done
}

verify() {
  local template="$1"
  local func="${template}-ci"
  local image="$func:latest"
  FUNC=$func

  echo
  echo "=== $template ==="

  rm -rf "$HERE/$func" "$HERE/$func.yml"
  $CLI new "$func" --lang "$template" >/dev/null

  # The scaffolded function builds under the same gate a real service
  # does -- lint, the dependency contract, unit and integration tests
  # all run inside the Dockerfile -- so a template that produces code
  # which cannot pass its own tests fails here.
  $CLI build -f "$func.yml"

  # Built is not the same as working. Run it and ask it something.
  local container
  container=$(docker run -d -p 18081:8080 "$image")
  # shellcheck disable=SC2064  # expand the id now, not at trap time
  trap "docker rm -f $container >/dev/null 2>&1 || true" RETURN

  local body=""
  for _ in $(seq 1 30); do
    body=$(curl -fsS -m 2 http://127.0.0.1:18081/healthz 2>/dev/null) && break
    sleep 1
  done

  if [ -z "$body" ]; then
    echo "FAILED: $template built but never answered /healthz" >&2
    docker logs "$container" 2>&1 | tail -30 >&2
    return 1
  fi

  # The placeholder every OpenFaaS template ships with. Seeing it means
  # the scaffolded handler was never reached, which is a broken template
  # that looks healthy from the outside.
  local root
  root=$(curl -fsS -m 5 -X POST --data 'verify' http://127.0.0.1:18081/ 2>/dev/null || true)
  case "$root" in
    *"Hello from OpenFaaS"*)
      echo "FAILED: $template serves the template placeholder; the handler is not wired" >&2
      return 1
      ;;
  esac

  echo "OK: $template built, started, and answered"

  # What was verified, for a caller that wants to push it rather than
  # recompose the name from the template's own.
  if [ -n "${GITHUB_OUTPUT:-}" ]; then
    echo "image=$image" >> "$GITHUB_OUTPUT"
  fi

  if [ "${KEEP_IMAGE:-false}" != "true" ]; then
    docker rmi "$image" >/dev/null 2>&1 || true
  fi
}

trap cleanup EXIT

failed=0
for template in $(templates); do
  verify "$template" || failed=1
done

echo
if [ "$failed" -ne 0 ]; then
  echo "At least one template failed verification." >&2
  exit 1
fi
echo "Every template verified."
