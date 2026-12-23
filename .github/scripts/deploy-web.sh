#!/usr/bin/env bash
# deploy-web.sh - roll out one image tag of one app in the shared web-folders stack.
# Runs on the VPS. Sent over SSH by the CI workflow: ssh host bash -s -- <args> < deploy-web.sh
#
# Usage: deploy-web.sh <web-folders-dir> <tag-var> <git-sha> <image-repo> <service>...
#   web-folders-dir  infra repository directory (holds docker-compose.yaml and .env)
#   tag-var          .env key that selects the image tag, for example MYAPP_IMAGE_TAG
#   git-sha          40 hex characters; the image tag becomes sha-<git-sha>
#   image-repo       image name without tag (used for log lines only)
#   service          compose services to start, in order; one-shot services (migrate) first
#
# Safe by design: one flock, only the named services are touched (up -d --no-deps),
# never `down`, never `-v`, no secret is printed. Rolls back to the previous tag on failure.
set -euo pipefail

if [ "$#" -lt 5 ]; then
  echo "usage: deploy-web.sh <dir> <tag-var> <git-sha> <image-repo> <service>..." >&2
  exit 2
fi
dir="$1"; tag_var="$2"; sha="$3"; image="$4"; shift 4
services=("$@")

[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "invalid sha" >&2; exit 2; }
[[ "$tag_var" =~ ^[A-Z][A-Z0-9_]*_IMAGE_TAG$ ]] || { echo "invalid tag variable" >&2; exit 2; }
for s in "${services[@]}"; do
  [[ "$s" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo "invalid service name: $s" >&2; exit 2; }
done
cd "$dir"
[ -f .env ] && [ -f docker-compose.yaml ] || { echo "infra files not found in the target directory" >&2; exit 2; }

exec 9>"/tmp/deploy-${tag_var}.lock"
flock -n 9 || { echo "another deploy of $tag_var is running" >&2; exit 3; }

new_tag="sha-${sha}"
previous_tag="$(grep -E "^${tag_var}=" .env | tail -n 1 | cut -d= -f2- || true)"

set_tag() { # set_tag <value>: replace or append the key atomically, keep file mode
  local value="$1" tmp
  tmp="$(mktemp .env.XXXXXX)"
  cp -p .env "$tmp"
  { grep -v -E "^${tag_var}=" .env || true; printf '%s=%s\n' "$tag_var" "$value"; } > "$tmp"
  mv "$tmp" .env
}

wait_healthy() { # wait_healthy <service>: 0 when healthy, running, or finished with exit code 0
  local svc="$1" cid state code i
  for i in $(seq 1 30); do
    cid="$(docker compose ps -a -q "$svc" | head -n 1)"
    if [ -n "$cid" ]; then
      state="$(docker inspect -f '{{if eq .State.Status "exited"}}exited{{else if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid")"
      code="$(docker inspect -f '{{.State.ExitCode}}' "$cid")"
      case "$state" in
        healthy|running) [ "$i" -ge 3 ] || { sleep 2; continue; }; return 0 ;;
        exited) [ "$code" = 0 ] && return 0; return 1 ;;
        unhealthy|dead) return 1 ;;
      esac
    fi
    sleep 4
  done
  return 1
}

show_logs() { # pydantic errors echo the settings input, so mask it
  docker compose logs --no-color --tail=40 "$1" 2>&1 | sed -E 's/input_value=.*/input_value=[REDACTED]/' >&2 || true
}

roll_out() { # roll_out <tag>
  # set -e is off inside "if roll_out", so every step needs an explicit check.
  set_tag "$1" || return 1
  docker compose pull "${services[@]}" || return 1
  local s
  for s in "${services[@]}"; do
    docker compose up -d --no-deps "$s" || return 1
    wait_healthy "$s" || { show_logs "$s"; return 1; }
  done
}

echo "deploying ${image}:${new_tag} (previous: ${previous_tag:-none})"
if roll_out "$new_tag"; then
  echo "deploy ok: ${new_tag}"
  exit 0
fi

echo "deploy failed, rolling back" >&2
if [ -n "$previous_tag" ]; then
  if roll_out "$previous_tag"; then
    echo "rolled back to ${previous_tag}" >&2
  else
    echo "rollback did not become healthy" >&2
  fi
else
  echo "no previous tag recorded, nothing to roll back to" >&2
fi
exit 1
