#!/usr/bin/env bash
set -euo pipefail
if [[ -z "\${KAGGLE_API_TOKEN:-}" && ( -z "\${KAGGLE_USERNAME:-}" || -z "\${KAGGLE_KEY:-}" ) ]]; then
  echo "::error::Add KAGGLE_API_TOKEN, or both KAGGLE_USERNAME and KAGGLE_KEY, as repository Actions secrets."
  exit 1
fi
rm -f .env.proxy
kaggle benchmarks auth --yes --env-file .env.proxy
if [[ ! -s .env.proxy ]] || ! grep -q '^MODEL_PROXY_URL=' .env.proxy || ! grep -q '^MODEL_PROXY_API_KEY=' .env.proxy; then
  echo "::error::Kaggle CLI did not create valid Model Proxy credentials."
  exit 1
fi
echo "Kaggle Model Proxy credentials refreshed for this run."
