#!/usr/bin/env bash
# Update an existing Amazon Linux deployment. Keep host TLS, nginx and secrets.
set -euo pipefail
cd /opt/vesh
[[ "$(git branch --show-current)" == main && "$(git rev-parse HEAD)" == "${2:?expected main commit SHA}" ]]
git diff --quiet HEAD -- backend/app frontend/src deploy/amazon-linux
case "${1:-}" in
  backend)
    test -s backend/.env
    test -x backend/venv/bin/python
    (cd backend && venv/bin/python -m compileall -q app)
    for service in tailorbird-backend tailorbird-worker; do
      sudo install -m 0644 "deploy/amazon-linux/$service.service" "/etc/systemd/system/$service.service"
    done
    echo "d /var/cache/tailorbird-handoff 0700 ec2-user ec2-user 30m" | sudo tee /etc/tmpfiles.d/tailorbird-handoff.conf >/dev/null
    sudo systemctl daemon-reload
    sudo systemctl restart tailorbird-backend tailorbird-worker
    curl --fail --silent --show-error --max-time 5 --retry 12 --retry-connrefused --retry-delay 5 http://127.0.0.1:8000/ready >/dev/null
    sudo systemctl is-active tailorbird-backend tailorbird-worker
    ;;
  frontend)
    cd frontend
    npm ci
    node_modules/.bin/tsc -p tsconfig.app.json
    stage=$(mktemp -d dist.release.XXXXXXXX)
    VITE_API_BASE_URL=https://api.tailorbird.tech/api/v1 node_modules/.bin/vite build --outDir "$stage"
    test -s "$stage/index.html"
    chmod 755 "$stage"
    sudo nginx -t
    # Publish bundles before HTML, keeping existing hashed assets for open tabs.
    mkdir -p dist
    mv "$stage/index.html" "$stage.html"
    cp -R "$stage/." dist/
    mv "$stage.html" dist/index.html
    ;;
  *) echo "Usage: release.sh backend|frontend COMMIT_SHA" >&2; exit 2 ;;
esac
