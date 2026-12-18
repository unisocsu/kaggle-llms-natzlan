#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${KAGGLE_API_TOKEN:-}" && ( -z "${KAGGLE_USERNAME:-}" || -z "${KAGGLE_KEY:-}" ) ]]; then
  echo "::error::Add KAGGLE_API_TOKEN, or both KAGGLE_USERNAME and KAGGLE_KEY, as repository Actions secrets."
  exit 1
fi

rm -f .env.proxy
# init writes fresh proxy credentials and the exact model IDs authorized for this token.
kaggle benchmarks init --yes --env-file .env.proxy --example-file /tmp/kaggle_model_proxy_example.py

if [[ ! -s .env.proxy ]] \
  || ! grep -q '^MODEL_PROXY_URL=' .env.proxy \
  || ! grep -q '^MODEL_PROXY_API_KEY=' .env.proxy \
  || ! grep -q '^LLMS_AVAILABLE=' .env.proxy; then
  echo "::error::Kaggle CLI did not create complete Model Proxy credentials and model list."
  exit 1
fi

echo "Kaggle Model Proxy credentials and authorized model list refreshed for this run."
