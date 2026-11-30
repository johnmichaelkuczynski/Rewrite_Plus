# Coolify environment and deployment

## Variables read by the application

| Variable | Required to start? | Expected value |
|---|---|---|
| `DATABASE_URL` | Yes, unless the legacy alias below is supplied | PostgreSQL SQLAlchemy URL: `postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require`. Use the existing external database; do not copy credentials into Git. The database must exist and the user must be permitted to create tables. |
| `NEON_DATABASE_URL` | No | Backward-compatible alias for the existing external Neon database. Takes precedence when present to preserve the existing workspace's data source. On Coolify, set only DATABASE_URL. Neon is standard external PostgreSQL, not Replit DB. |
| `PUBLIC_BASE_URL` | No; recommended in production | Your public HTTPS origin, e.g. `https://rewrite.example.com`, without a path. Used for canonical, sitemap and robots URLs. Defaults to the proxy-forwarded request origin. |
| `PORT` | No | Integer listening port; default `5000`. Leave at 5000 for the supplied Coolify configuration. |
| `ANTHROPIC_API_KEY` | No | Anthropic API credential; enables Claude. |
| `OPENAI_API_KEY` | No | OpenAI API credential. |
| `DEEPSEEK_API_KEY` | No | DeepSeek API credential. |
| `XAI_API_KEY` | No | xAI API credential; enables Grok. |
| `VENICE_API_KEY` | No | Venice AI API credential. |
| `PERPLEXITY_API_KEY` | No | Perplexity credential for the web-scraping helper. |
| `GOOGLE_CLIENT_ID` | No | Google OAuth web client ID. With the next two variables, enables the optional "Sign in with Google" button. Login is never required to use the app. |
| `GOOGLE_CLIENT_SECRET` | No | Google OAuth web client secret. |
| `SESSION_SECRET` | No; required for Google sign-in | Long random string used to sign the login session cookie. Must be identical across restarts and workers. |
| `STRIPE_SECRET_KEY` | No | Stripe secret key. With STRIPE_PRICE_ID, enables subscriptions. |
| `STRIPE_PRICE_ID` | No | Recurring Stripe price for the subscription. |
| `STRIPE_WEBHOOK_SECRET` | No; recommended | Signing secret of the Stripe webhook endpoint `PUBLIC_BASE_URL/api/stripe/webhook`. |
| `STRIPE_PUBLISHABLE_KEY` | No | Not currently read (Checkout is server-redirected); harmless to set. |
| `GPTHUMAN_API_KEY` | No | GPTHuman API key; enables the Humanize Output button. |
| `GPTZERO_API_KEY` | No | GPTZero API key; enables the automatic AI-detection scores. |
| `SESSION_COOKIE_SECURE` | No | Default `true` (session cookie sent only over HTTPS). Set `false` only for plain-HTTP local testing. |

At least one supported AI provider key is needed for generation, but no AI key
is required to boot, view the page, use OCR, or download existing output.
Clients are created only when requested. PGHOST/PGUSER/PGPASSWORD,
and REPLIT_* variables are not used by this app. If the Google variables or
SESSION_SECRET are missing, the app still starts and the sign-in button is hidden.

Google sign-in: in Google Cloud Console, add `PUBLIC_BASE_URL` + `/auth/google/callback`
(e.g. `https://rewriteplus.xyz/auth/google/callback`) as an Authorized redirect URI.
The callback URL is built from PUBLIC_BASE_URL when set, otherwise from the
proxy-forwarded host. Failures are logged with the full error. The session and
visitor cookies are HttpOnly, SameSite=Lax, and Secure.

Partial output: the site is fully usable without signing in. Anyone who is not a
signed-in subscriber receives 75% of short outputs, sliding to 30% of outputs of
3,000+ words, followed by a note to sign in with Google and subscribe. Stripe
webhook events used: checkout.session.completed, customer.subscription.*, invoice.*.

The Docker image also sets standard Python/pip runtime flags
`PYTHONDONTWRITEBYTECODE`, `PYTHONUNBUFFERED`, and `PIP_DISABLE_PIP_VERSION_CHECK`;
these are interpreter/tool settings, not application credentials.

## Coolify setup

1. Select this repository's `main` branch, Dockerfile build pack, root build
   context `/`, and root `Dockerfile`. The Python base image supports linux/arm64
   and amd64; build on the ARM host or choose linux/arm64 in your build tooling.
2. Set DATABASE_URL and PUBLIC_BASE_URL as runtime variables, plus desired AI
   keys. Build-time secrets are not needed. Keep the current database if existing
   visitor counts and documents should remain available.
3. Set the internal destination port to 5000 and attach the HTTPS domain in
   Coolify. Traefik terminates TLS and forwards HTTP to the container.
4. Route traffic exclusively through Traefik. It must overwrite
   X-Forwarded-For, X-Forwarded-Proto, and X-Forwarded-Host; Flask trusts one proxy.
   Do not publish the container port directly to the Internet.
5. Use GET `/healthz` for readiness. It verifies database connectivity without
   adding visitors. Allow 60 seconds for startup. Avoid buffering middleware on
   streaming routes and allow long requests (Gunicorn timeout is 300 seconds).
6. Allow uploads up to 300 MB in any upstream proxy limit. `uploads/` contains
   temporary input files; processed document chunks persist in PostgreSQL.

The production command is `gunicorn --config gunicorn.conf.py main:app`.
Dependencies are pinned with hashes in requirements.txt, exported from uv.lock:
`uv export --frozen --no-dev --no-emit-project --output-file requirements.txt`.
The image installs dependencies once and compiles Python sources during build.
There is no package.json, npm lockfile, Node build, Puppeteer, or Express.
main.py and pyproject.toml are real application files, not unused placeholders.

To validate on the destination:

```sh
docker build --platform linux/arm64 -t rewrite-plus .
docker run --rm --env-file /secure/path/runtime.env -p 5000:5000 rewrite-plus
curl --fail http://127.0.0.1:5000/healthz
```

Do not commit runtime.env. The Docker context uses an allowlist and excludes
workspace settings, secrets, caches, uploaded documents, and unrelated assets.
