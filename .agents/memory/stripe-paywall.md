---
name: Stripe partial-output paywall
description: How free vs paid output works and constraints of the shared Stripe account
---
Site is never walled; non-subscribers get a share of each output (75% short → 30% at 3000+ words), subscribers (signed in + Stripe active/trialing) get full output.
**Why:** the user said Google/Stripe only separate partial-product from full-product users; never hide the site.
**How to apply:** enforce truncation server-side on every output route (stream, non-stream, saved chunks, chat). Saved chunks are stored in full and truncated on read.

The Stripe account is LIVE and shared with other apps (ezgrader.ai, neurotext.uk, meanreversion.xyz webhooks). Never modify or delete webhook endpoints. This app's endpoint is https://rewriteplus.xyz/api/stripe/webhook (path pre-existed in Stripe).
