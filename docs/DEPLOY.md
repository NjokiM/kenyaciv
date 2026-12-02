# Deploying kenyaciv

The site is a static bundle in `web/`. It is published to Cloudflare Pages as
the project **kenyaciv** and served at <https://kenyaciv.pages.dev>.

## How a deploy happens

Every push to `main` runs `.github/workflows/deploy.yml`, which calls
`wrangler pages deploy web`. The workflow also has a manual
`workflow_dispatch` trigger for redeploying without a commit.

Each deployment carries `--commit-hash ${{ github.sha }}`, so a deployment in
the Cloudflare dashboard maps back to the commit that produced it.

There is no build step. `web/` is committed as-is: plain HTML, CSS, ES modules
and pre-generated JSON under `web/data/`. The browser fetches the data files
directly, so a deploy is a file upload.

## Why not Pages' own git integration

The `kenyaciv` project was created as a **direct upload** project. Cloudflare
does not let a direct upload project be converted to a git-backed one:

```
PATCH /accounts/{account_id}/pages/projects/kenyaciv
  {"source":{"type":"github",...}}
-> HTTP 400, code 8000069
```

`wrangler pages project` only exposes `list`, `create` and `delete` — there is
no non-interactive way to attach a repository either. Converting the project
would mean deleting and recreating it, which changes the project ID and breaks
the custom domain and any deployment history.

GitHub Actions reaches the same end result without touching the project: CI
uploads the tree with wrangler, on push, exactly as a git integration would.

## Required repository secrets

Set both under **Settings → Secrets and variables → Actions**:

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | An API token with `Account` → `Cloudflare Pages` → **Edit** |
| `CLOUDFLARE_ACCOUNT_ID` | `6f2cb839aa7a1636348aa90e06da1713` |

Create the token at <https://dash.cloudflare.com/profile/api-tokens> → **Create
Token** → **Custom token**, and add **two** permission rows:

1. `Account` · `Cloudflare Pages` · **Edit**
2. `Account` · `Account Settings` · **Read**

Scope it to the single account. No other permissions are needed.

### Pages *Read* is not enough, and the error does not say so

With a token that holds `Cloudflare Pages: Read`, the deploy gets as far as
requesting an upload token and then fails:

```
Authentication error [code: 10000]
```

That message suggests a bad or expired token. It is not. The failing call is
`POST /accounts/{account_id}/pages/projects/kenyaciv/upload-token`, which needs
Pages **Edit** — read access is enough to list projects but not to upload to
them. Check the permission row before rotating the token.

A quick way to tell the two failures apart: with the same token,
`GET /accounts/{account_id}/pages/projects/kenyaciv` returns `200` while the
`upload-token` POST returns `403`. That pairing means scope, not validity.

## Deploying by hand

If CI is unavailable, the same command works locally:

```bash
CLOUDFLARE_API_TOKEN=... npx wrangler@4.170.0 pages deploy web \
  --project-name kenyaciv \
  --branch main \
  --commit-hash "$(git rev-parse HEAD)"
```

`wrangler` needs Node ≥ 22.12.0. A local Node 20 install will fail the deploy
before it reaches the network — the CI job pins Node 24, and that is why a
deploy can pass locally and fail in CI, or the reverse.

## Verifying a deploy

1. **The run:** `gh run list --repo NjokiM/kenyaciv --limit 3` should show the
   push's sha as `success`.
2. **The deployment:** `gh run view --repo NjokiM/kenyaciv <run-id> --log`
   prints the deployment URL. The `Deploy to Cloudflare Pages` step's output
   includes it.
3. **The site:** load <https://kenyaciv.pages.dev> and confirm the toolbar
   renders and the map hexes paint. Pages caches aggressively at the edge; a
   hard reload bypasses it.

## Rolling back

Pages keeps every deployment. Roll back in the dashboard under
**Workers & Pages → kenyaciv → Deployments → …  → Rollback**, which repoints
production at an earlier deployment without a rebuild. Rolling back in git and
pushing also works, but that records the rollback as a new deployment rather
than restoring the old one.
