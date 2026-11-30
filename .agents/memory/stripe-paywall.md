---
name: Stripe partial-output paywall
description: How free vs paid output works and constraints of the shared Stripe account
---
Site is never walled; non-subscribers get a share of each output (75% short → 30% at 3000+ words), subscribers (signed in + Stripe active/trialing) get full output.
**Why:** the user said Google/Stripe only separate partial-product from full-product users; never hide the site.
**How to apply:** enforce truncation server-side on every output route (stream, non-stream, saved chunks, chat). Saved chunks are stored in full and truncated on read.

The Stripe account is LIVE and shared with other apps (ezgrader.ai, neurotext.uk, meanreversion.xyz webhooks). Never modify or delete webhook endpoints. This app's endpoint is https://rewriteplus.xyz/api/stripe/webhook (path pre-existed in Stripe).

## Development workspace bypass
In the Replit development preview the owner gets full output and a one-click sign-in (no Google) as a "Developer" user. Development is detected positively: REPLIT_DEV_DOMAIN set and REPLIT_DEPLOYMENT != "1".
**Why:** the user asked for full access in development; Google refuses to render inside the preview iframe (403). Production runs on Coolify/Docker where REPLIT_DEPLOYMENT is absent, so checking only REPLIT_DEPLOYMENT would have disabled the paywall in production.
**How to apply:** never gate anything on "REPLIT_DEPLOYMENT unset" alone. The dev session cookie must be SameSite=None because the preview is a cross-site iframe. New Python modules must be added to both the Dockerfile COPY line and the .dockerignore allowlist.
