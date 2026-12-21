# Hermes Tweet X (Twitter) Plugin for Hermes Agent

[![Framer builds a tweet ticker with Xquik](https://img.youtube.com/vi/4UOSpoOoC3Y/maxresdefault.jpg)](https://youtu.be/4UOSpoOoC3Y?t=367)

[Watch Framer build a tweet ticker with Xquik, from 6:07](https://youtu.be/4UOSpoOoC3Y?t=367).
Hermes Tweet brings the Xquik X (Twitter) data API to Hermes agents.

Use this Hermes Agent Twitter plugin by Xquik for Twitter search & monitoring.
Search tweets, scrape tweets, read Twitter profiles, read X (Twitter) trends & monitor accounts.
Explore 182 OpenAPI-generated endpoints, including 96 prepaid reads and 21 direct MPP routes.

Xquik is the world's fastest and cheapest X (Twitter) scraper service with the most complete X (Twitter) data.
Most other Apify Actors charge before filtering or deduplication.
Xquik charges only for delivered, unique, filter-matching results and never pads rows.
Xquik is independent and not affiliated with X Corp.

<!-- trust:win:start -->

The Xquik REST API read 45 tweets per second on 2026-10-15. That cost $0.15 per 1,000. The fastest of 4 rival Actors read 12.5 per second. The cheapest cost $0.173 per 1,000. [Compare each run](https://xquik.com/en/benchmarks#benchmark-x-tweet-scraper). Most rival Actors charge before they filter or drop repeats. Xquik charges only for delivered, unique, filter-matching results.

<!-- trust:win:end -->

## Install the Hermes Twitter plugin

Install and enable the plugin in [Hermes Agent](https://github.com/NousResearch/hermes-agent).

```bash
hermes plugins install Xquik-dev/hermes-tweet --enable
```

Sign up at [dashboard.xquik.com/en/signup](https://dashboard.xquik.com/en/signup).
Create an API key in [your Xquik dashboard](https://dashboard.xquik.com/en/api-keys).
Set your X (Twitter) API key in your environment, then restart Hermes.

```bash
export XQUIK_API_KEY="xq_..."
```

## Common X (Twitter) API tasks

Ask Hermes for advanced Twitter search, Twitter search by date, or tweet search.
It calls `tweet_explore`, then the tool the catalog names.

```text
Search tweets about "AI agents" from the last day.
```

| Task | Catalog query | Tool |
| --- | --- | --- |
| Search X (Twitter) posts & public tweets | `search tweets by query` | `tweet_read` |
| Run tweet lookup & read Twitter replies | `get tweet` | `tweet_read` |
| Read profile timelines from any Twitter timeline | `list recent tweets posted by a user` | `tweet_read` |
| Export Twitter followers & follower list | `run extraction` | `tweet_action` |
| Export following accounts | `run extraction` | `tweet_action` |
| Monitor an account | `create monitor` | `tweet_action` |
| Post a tweet or reply | `create tweet` | `tweet_action` |

Set `include_actions` for extraction, Twitter monitoring, and writing searches.
`tweet_action` always follows the approval rules below.

Next, read the [Hermes Tweet guide](https://docs.xquik.com/guides/hermes-tweet) or the [integration patterns](docs/INTEGRATION_PATTERNS.md).

<!-- trust:start -->

## Benchmarks & usage

[![hermes-tweet downloads on PyPI](https://img.shields.io/endpoint?url=https%3A%2F%2Fxquik.com%2Fbadges%2Fpypi-hermes-tweet.json)](https://pypistats.org/packages/hermes-tweet)
[![hermes-tweet downloads on ClawHub](https://img.shields.io/endpoint?url=https%3A%2F%2Fxquik.com%2Fbadges%2Fclawhub-hermes-tweet.json)](https://clawhub.ai/xquik/skills/hermes-tweet)
[![hermes-tweet Skill installs on skills.sh](https://img.shields.io/endpoint?url=https%3A%2F%2Fxquik.com%2Fbadges%2Fskills-hermes-tweet.json)](https://skills.sh/xquik-dev/hermes-tweet)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/13725/badge)](https://www.bestpractices.dev/projects/13725)

- 1,900+ downloads of hermes-tweet on PyPI ([source](https://pypistats.org/packages/hermes-tweet)) <!-- trust:pypi-hermes-tweet 1971 -->
- 1,400+ downloads of hermes-tweet on ClawHub ([source](https://clawhub.ai/xquik/skills/hermes-tweet)) <!-- trust:clawhub-hermes-tweet 1421 -->
- 7 installs of this repo's Skills on skills.sh ([source](https://skills.sh/xquik-dev/hermes-tweet)) <!-- trust:skills-hermes-tweet 7 -->
- This repo meets the OpenSSF Best Practices passing criteria ([source](https://www.bestpractices.dev/projects/13725)) <!-- trust:openssf-hermes-tweet 1 -->

Checked on 2026-12-21. See each number with its date & source on [xquik.com/en/benchmarks](https://xquik.com/en/benchmarks) or as [JSON](https://xquik.com/trust.json).

<!-- trust:end -->

## Monitor an X (Twitter) account from Hermes

Turn on actions, then restart Hermes.
Ask for a Twitter monitor, monitor Twitter accounts, or run a Twitter follower tracker.
Hermes calls `tweet_explore` for `create monitor`, then `tweet_action` after your approval.

```bash
export HERMES_TWEET_ENABLE_ACTIONS="true"
```

```text
Monitor @NASA for new posts and show me each one.
```

## Run a Twitter bot & X (Twitter) automation with approval

Twitter bots, posts, replies and follower exports run through `tweet_action`.
Use Twitter automation tools safely since the bundled skill asks approval before each action.
Actions stay off until you enable them, including every post on X.

```text
Post "Launch day" from my connected X account.
Export the followers of @NASA.
```

## Tools

Reads and actions use separate tools.
The plugin bundles a Hermes Skill and 2 slash commands.

| Tool | Purpose |
| --- | --- |
| `tweet_explore` | Search the bundled catalog. Makes no API call. |
| `tweet_read` | Call catalog-listed read endpoints. |
| `tweet_action` | Call private or mutating endpoints. Off by default. |

Use `tweet_explore` first.
Then pass a listed `/api/v1/...` path to the matching tool.
Copied Xquik URLs work when their paths match the catalog.
Pass Twitter search operators through `query` parameters to filter search results.

## Slash commands

| Command | Purpose |
| --- | --- |
| `/xstatus` | Show Xquik account and usage status. |
| `/xtrends` | Show current X (Twitter) trends & Twitter topic trends. |

Run `/xtrends` in chat to see what is trending on Twitter now.

## Other install paths

Hermes scans plugins during install and update.
Review any warning before you continue.
A dangerous verdict blocks installation or disables an update.

Hermes installs no extra Python package for this plugin.
Hermes core already ships `httpx`, its only dependency.

Do you manage the Hermes Python environment yourself?
Add the `hermes-tweet` PyPI package to it, then enable the plugin.

```bash
hermes plugins enable hermes-tweet
```

Install a local checkout with this command.

```bash
hermes plugins install file:///absolute/path/to/hermes-tweet --force --enable
```

## Configure

These settings are optional.

```bash
export XQUIK_BASE_URL="https://xquik.com"
export HERMES_TWEET_ENABLE_ACTIONS="false"
```

Keys starting with `xq_` send `x-api-key`, and other tokens send `Authorization: Bearer`.
Restart Hermes after you change environment variables.

## Safety

- Tools never accept credentials as arguments.
- The plugin injects `XQUIK_API_KEY` at request time.
- Admin, billing, credit, support, guest-wallet, and API-key routes stay hidden.
- Account re-authentication routes stay hidden.
- Binary downloads stay outside the agent catalog. Use REST for those files.
- Private reads and mutations use `tweet_action`.
- `tweet_action` requires `HERMES_TWEET_ENABLE_ACTIONS=true`.

Without an API key, Hermes exposes only `tweet_explore`.

## X (Twitter) API pricing and rate limits

Pay-as-you-go X (Twitter) API pricing costs $0.00015 per delivered tweet or profile.
Empty filtered searches cost nothing.
Monthly plans start at $20 a month, down to $0.00012 per credit on Business.
Publishing 1 text post costs 30 credits, or $0.0045 pay-as-you-go.
Active monitors cost 30 credits per hour, or $0.108 a day pay-as-you-go.
Compare live [X (Twitter) API pricing](https://docs.xquik.com/guides/billing) or check [billing](https://dashboard.xquik.com/en/billing).

Accounts allow 500 reads per second and 6,000 changes per minute.
Connected accounts allow 120 X (Twitter) actions per minute.
Requests over a bucket return HTTP `429` with code `rate_limit_exceeded` and a `Retry-After` header.
See the [rate limits guide](https://docs.xquik.com/guides/rate-limits) to avoid Twitter rate limit exceeded errors.

## Accountless access & remote MCP

Prepaid [Guest Wallets](https://docs.xquik.com/guides/guest-wallets) start at $10 with no signup.
Eligible public reads cost $0.00015 per result through the Bearer flow.
For per-call HTTP 402 reads with Tempo USDC, follow the [MPP quickstart](https://docs.xquik.com/mpp/quickstart).
For MCP clients outside Hermes, connect `https://xquik.com/mcp` per the [MCP guide](https://docs.xquik.com/mcp/overview).

## Development

Regenerate the catalog from the canonical OpenAPI schema.

```bash
python scripts/build_catalog.py ../xquik/openapi.yaml
```

Run every check before you open a pull request.

```bash
bin/check-local
```

## Questions

### Do I need an X (Twitter) developer account?

No. Run Twitter search without account credentials using 1 Xquik API key.
Public reads need only an Xquik API key.
Private reads & X (Twitter) account actions need a connected account.

### Is this the official X (Twitter) API?

No. Xquik runs an independent [X (Twitter) API alternative](https://docs.xquik.com/alternatives/x-api) with its own REST API.
Hermes Tweet calls that API, not the official X API.

## Links

- [Xquik docs](https://docs.xquik.com)
- [Xquik llms.txt](https://xquik.com/llms.txt)
- [Docs llms.txt](https://docs.xquik.com/llms.txt)
- [Xquik API reference](https://docs.xquik.com/api-reference/overview)
- [Guest Wallets guide](https://docs.xquik.com/guides/guest-wallets)
- [MPP quickstart](https://docs.xquik.com/mpp/quickstart)
- [MCP guide](https://docs.xquik.com/mcp/overview)
- [Xquik authentication](https://xquik.com/auth.md)
- [Context7 guide](https://context7.com/xquik-dev/hermes-tweet)
- [Hermes runtime hosts](docs/HERMES_SURFACES.md)
- [Organization support policy](https://github.com/Xquik-dev/.github/blob/main/SUPPORT.md)
- [Security policy](SECURITY.md)
- [Contribution guide](https://github.com/Xquik-dev/.github/blob/main/CONTRIBUTING.md)

## More Xquik tools

- [X (Twitter) scraper API & X (Twitter) MCP server](https://github.com/Xquik-dev/x-twitter-scraper) with REST, MCP & Skill.
- X (Twitter) API SDKs for [TypeScript](https://github.com/Xquik-dev/x-twitter-scraper-typescript), [Python](https://github.com/Xquik-dev/x-twitter-scraper-python), [Go](https://github.com/Xquik-dev/x-twitter-scraper-go) & [Ruby](https://github.com/Xquik-dev/x-twitter-scraper-ruby).
- X (Twitter) API SDKs for [Java](https://github.com/Xquik-dev/x-twitter-scraper-java), [Kotlin](https://github.com/Xquik-dev/x-twitter-scraper-kotlin), [C#](https://github.com/Xquik-dev/x-twitter-scraper-csharp) & [PHP](https://github.com/Xquik-dev/x-twitter-scraper-php).
- [X (Twitter) CLI](https://github.com/Xquik-dev/x-twitter-scraper-cli).
- [X (Twitter) advanced search operators](https://github.com/Xquik-dev/x-twitter-advanced-search) & the [X (Twitter) API alternative skill](https://github.com/Xquik-dev/x-api).
- X (Twitter) agent plugin for [OpenClaw](https://github.com/Xquik-dev/tweetclaw) and the [X (Twitter) API documentation source](https://github.com/Xquik-dev/xquik-docs).
- X (Twitter) integrations for [n8n](https://github.com/Xquik-dev/n8n-nodes-xquik), [Prefect](https://github.com/Xquik-dev/prefect-xquik), [Haystack](https://github.com/Xquik-dev/xquik-haystack), [Paperclip](https://github.com/Xquik-dev/paperclip-plugin-xquik), [Terraform](https://github.com/Xquik-dev/terraform-provider-x-twitter-scraper), [Convex](https://github.com/Xquik-dev/xquik-convex), [Supabase](https://github.com/Xquik-dev/xquik-supabase) & [Strapi](https://github.com/Xquik-dev/strapi-plugin-xquik).
- X (Twitter) MCP for [AI agents](https://github.com/Xquik-dev/xquik-mcp), [VS Code](https://github.com/Xquik-dev/xquik-vscode) & [Raycast](https://github.com/Xquik-dev/xquik-raycast).
- [Xquik X API & Twitter scraper](https://xquik.com) and the [X (Twitter) API documentation](https://docs.xquik.com/api-reference/overview).

## License

[MIT](LICENSE)

Xquik is an independent third-party service. Not affiliated with X Corp. "Twitter" and "X" are trademarks of X Corp.
