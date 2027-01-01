# Context7 Guide

Use this page as the compact Context7-facing guide for Hermes Tweet, the Xquik X (Twitter) data API plugin for Hermes Agent. It focuses
on install, auth, safe tool use, and smoke tests for coding agents.

## Install

Install from the public GitHub repository.

```bash
hermes plugins install Xquik-dev/hermes-tweet --enable
```

Hermes plugins are opt-in. If you installed the plugin without `--enable`, run this command.

```bash
hermes plugins enable hermes-tweet
hermes plugins list
```

Hermes installs no extra Python package for this plugin. Hermes core already
ships `httpx`, its only dependency.

If you manage the Hermes Python environment yourself, add the published Python
package to it. Then enable the plugin.

```bash
hermes plugins enable hermes-tweet
```

Use the PyPI package name `hermes-tweet` and the Hermes toolset name
`hermes-tweet`.

Hermes Agent v0.16.0 includes Desktop and remote gateway profiles. For a remote
gateway profile, install and enable Hermes Tweet on the remote Hermes host and
set `XQUIK_API_KEY` there. The desktop app is only the client unless it
also runs the Hermes runtime locally.

## Configure

Sign up at [dashboard.xquik.com/en/signup](https://dashboard.xquik.com/en/signup).
Create an API key in the [Xquik dashboard](https://dashboard.xquik.com/en/api-keys). Set it in the runtime environment.

```bash
export XQUIK_API_KEY="xq_..."
```

These settings are optional.

```bash
export XQUIK_BASE_URL="https://xquik.com"
export HERMES_TWEET_ENABLE_ACTIONS="false"
```

Hermes Tweet never accepts credentials through tool arguments. If
`XQUIK_API_KEY` is missing, Hermes should expose only `tweet_explore`. That is
expected safe gating.

## Tools

| Tool | Use |
| --- | --- |
| `tweet_explore` | Search the bundled Xquik endpoint catalog without an API call. |
| `tweet_read` | Call catalog-listed read-only Xquik API endpoints. |
| `tweet_action` | Call write-like or private endpoints when actions are enabled. |

Use `tweet_explore` first. Then call `tweet_read` with a concrete
`/api/v1/...` path for public reads such as tweet search, user lookup, trends,
or radar.
Copied endpoint URLs are accepted only when they resolve to catalog-listed
paths.

## Runtime workflow patterns

- Treat Hermes Tweet as the X context layer for Hermes Agent research,
  monitoring, support, launch, and content workflows.
- Use read-only routes for cron, gateway, and unattended sessions.
- Keep action routes for explicit user-approved posting, DMs, follows, monitor
  edits, webhook edits, media uploads, extraction jobs, and draws.
- Use `hermes plugins list` for enablement diagnostics because current Hermes
  Agent versions distinguish `enabled`, `disabled`, and `not enabled` plugins.
- Use project-local `.hermes/plugins/` copies only in trusted repositories and
  only with `HERMES_ENABLE_PROJECT_PLUGINS=true`.
- In Hermes Desktop, TUI, CLI, and gateway sessions, use `/xstatus` and
  `/xtrends` as interactive commands. Use `hermes -z` for tool-call probes.
- The Hermes dashboard can help administer gateway credentials and webhooks, but
  Hermes Tweet still reads `XQUIK_API_KEY` and action gating from the runtime
  environment.

Keep `HERMES_TWEET_ENABLE_ACTIONS=false` for unattended sessions. Enable actions
only when the workflow intentionally allows posting, replies, likes, retweets,
follows, DMs, monitor changes, webhook changes, media uploads, or other account
changes.

## Smoke test

```bash
hermes tools list
hermes -z "Use tweet_explore, then read /api/v1/radar. Do not call tweet_action." --toolsets hermes-tweet
```

Expect these results.

- `tweet_explore` finds endpoints without using the API key.
- `tweet_read` can read `/api/v1/radar` after `XQUIK_API_KEY` is set.
- `tweet_action` stays disabled unless `HERMES_TWEET_ENABLE_ACTIONS=true`.
- `/xstatus` and `/xtrends` are registered slash commands.

If you edit `~/.hermes/.env` during an active Hermes CLI session, run
`/reload`. Gateway and cron sessions need a restart or new session.

## Public sources

- [GitHub repository](https://github.com/Xquik-dev/hermes-tweet)
- [Repository guide](https://github.com/Xquik-dev/hermes-tweet#readme)
- [Xquik platform](https://xquik.com)
- [Xquik docs](https://docs.xquik.com)
- [Xquik llms.txt](https://xquik.com/llms.txt)
- [Docs llms.txt](https://docs.xquik.com/llms.txt)
- [Billing and pricing](https://docs.xquik.com/guides/billing). PAYG is USD 0.00015 per credit with a USD 10 minimum for 66,666 credits. Starter is USD 20 for 140,000 credits at USD 0.000143 per result. Pro is USD 99 for 770,000 credits at USD 0.000129 per result. Business is USD 199 for 1,670,000 credits at USD 0.00012 per result. Empty, failed, or filtered calls cost 0 credits, and there is no free plan.
- [TwitterAPI.io migration](https://docs.xquik.com/alternatives/twitterapi-io) (TwitterAPI.io shut down on 2026-12-19 with `410 service_discontinued`)
- [Guest Wallets](https://docs.xquik.com/guides/guest-wallets) (USD 10 to USD 250 prepaid reads created with a random UUID v4 `Idempotency-Key` from `uuidgen`)
- [MPP quickstart](https://docs.xquik.com/mpp/quickstart). Covers only the 21 fixed-price `x-payment-info` GET routes, and excludes tweet search and timelines.
- [MCP guide](https://docs.xquik.com/mcp/overview) (remote Streamable HTTP endpoint at `https://xquik.com/mcp`)
- [PyPI package](https://pypi.org/project/hermes-tweet/)
- [DeepWiki](https://deepwiki.com/Xquik-dev/hermes-tweet)
- [Context7](https://context7.com/xquik-dev/hermes-tweet)
- [Hermes Agent plugins guide](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins/)
- [Build a Hermes Plugin](https://hermes-agent.nousresearch.com/docs/developer-guide/plugins)
