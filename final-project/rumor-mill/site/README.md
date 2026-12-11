# Rumour Mill public site

[Public overview](https://rumour-mill.netlify.app/) · [Interactive demo](https://rumour-mill.netlify.app/demo/)

The overview is in `overview/`. The public demo overlays the shared React app in `../frontend/` with the entry point, styles, benchmark views, and API configuration in `demo/`. The recorded sample comes from the backend test fixture. The nine recorded benchmark cases are a curated subset of the committed FEVER results.

## Build the site

With the repo's frontend Node version and Python 3 available, run from this directory:

```sh
VITE_ENABLE_LIVE_INVESTIGATIONS=true \
VITE_INVESTIGATION_API_ORIGIN=https://rumour-mill-api-production.up.railway.app \
./build.sh
```

The build writes `dist/index.html` and `dist/demo/index.html`. Upload the contents of `dist/` to the existing Netlify project. Omit the environment variables to build a recording and workflow-preview version without a live API.

## Railway API

The [API status endpoint](https://rumour-mill-api-production.up.railway.app/health) reports the current mode. The deployment builds from `../backend/` using its Dockerfile and `deploy_app:create_public_app`. Live mode uses a persistent volume mounted at `/data`, with `RUMOUR_MILL_PUBLIC_LIVE=1` and `RAILWAY_RUN_UID=0`. The server reads `OPENAI_API_KEY` and `TAVILY_API_KEY` from private Railway variables. The OpenAI reservation ledger and search allowance are enforced in `../backend/live_budget.py`.

The static build uses the public API origin. Provider credentials belong in Railway.
