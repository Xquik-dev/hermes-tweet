# Changelog

Earlier releases are listed on the
[GitHub releases page](https://github.com/Xquik-dev/hermes-tweet/releases).

## 0.1.19

- Send an `Idempotency-Key` header on every non-GET request in `hermes_tweet.client.request` and `tweet_action`. Generate 1 UUID v4 key per write action when omitted, reuse the same key across transient retries, and accept a caller-supplied `idempotency_key` of 1 to 255 visible ASCII characters.
- Update the Hermes Agent compatibility lock to v1.1.3.
- Thanks to [byfor](https://x.com/byfor88) for reporting the missing `Idempotency-Key` header on writes.

## 0.1.18

- `tweet_read` and `tweet_action` now check path IDs more strictly. Standard IDs, handles, and encoded links work as before.

## 0.1.17

Version 0.1.17 was not published to PyPI. Its changes ship on PyPI in 0.1.18.

- The catalog lists 182 endpoints from the current API spec, up from 102.
- 31 endpoints that charge credits no longer show as free.
- The catalog drops the draw and extraction export downloads. Call them directly over REST.
- `tweet_action` no longer creates webhooks (`POST /api/v1/webhooks`). Xquik shows a webhook signing secret only once, so create webhooks in the dashboard or over REST instead of through an agent.
- An extraction results page holds up to 10,000 results.
- The compatibility check covers Hermes Agent v1.1.0.

## 0.1.16

- Verified on Hermes Agent v0.22.0. The plugin installs, enables and loads its
  3 tools, 2 commands and the bundled Skill there, as it does on v0.21.7.
- The README links the other Xquik tools by name. PyPI shows the new README
  with this release.
- No behavior changes from 0.1.15.

## 0.1.15

- The README, the docs and both copies of the bundled Hermes Skill read
  without colons or semicolons in their sentences. PyPI shows the new README
  with this release.
- No behavior changes from 0.1.14.

## 0.1.14

- Fix enabling on Hermes Agent v0.21.7. Hermes installed the plugin but left it
  disabled. Hermes resolved the plugin's development dependencies against its
  own pins and found a conflict. The plugin now declares
  `python_runtime: external`, so Hermes installs nothing for it. Enabling failed
  on Hermes Agent v0.21.7. The fix is verified on the same version.
- Remove the README step that installed the PyPI package into Hermes. Current
  Hermes installs have no such environment path.
