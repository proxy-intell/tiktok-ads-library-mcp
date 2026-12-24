# Changelog

v1.2.1 · Dec 24 · TikTok

## `npx` install works on a stock Python

### fixed
- **`npx` install works on a stock Python:** the first launch installs the Python packages into its own virtual environment, so Homebrew, Debian and Ubuntu Pythons no longer block it. Set `PYTHON_PATH` to use your own.

v1.2.0 · Nov 30 · TikTok

## Name variants in one search, and four more playbooks

TikTok matches the exact name an advertiser registered, which is often not the brand you know. So this release is about finding them on the first try.

### new
- **Try several names at once:** `search_tiktok_ads` takes `advertiser_name` as one name or a list of up to 4 (legal company, brand, other capitalization). It tries them in order, stops at the first with ads, and says which one matched. `query` still works.
- **Four more playbooks:** `who_is_advertising` (which businesses on a list run TikTok ads), `ad_audit` (one brand against category leaders), `creative_refs` (a swipe file grouped by pattern) and `landing_teardown` (the pages behind long-running ads). Seven in all, in your client's prompt menu or via `get_playbook`.

### fixed
- **Searches use the advertiser lookup:** the server now asks TikTok's library by advertiser name, as hosted Proxy does, not its general search.
- **No skipped ads after a trimmed page:** when `limit` cuts a page short, the result no longer carries a cursor that jumps past the cut ads. Raise `limit` to get them.
- **No repeat pages:** if TikTok hands back the same cursor twice, paging stops instead of fetching the same ads again.
- **Plainer tool descriptions:** they say what each tool returns instead of telling your AI what it must do.

Upgrade: `git pull && ./venv/bin/pip install -r requirements.txt`, then restart your MCP client.

Also self-hosted: [Facebook](https://github.com/proxy-intell/facebook-ads-library-mcp), [Google](https://github.com/proxy-intell/google-ads-library-mcp), [LinkedIn](https://github.com/proxy-intell/linkedin-ads-library-mcp). Or all four in one connection, no keys: [Proxy](https://useproxy.dev/me/selfhost-tiktok?utm_source=github&utm_medium=release&utm_campaign=tiktok-ads-library-mcp).

v1.1.0 · Nov 20 · TikTok

## What's new since last week, and script playbooks

TikTok creatives turn over fast. So this release is about keeping up with them.

### new
- **See what's new since your last pull:** search an advertiser again a day or more later and the result lists its new ads and how many stopped. Ads first shown in the last 7 days show up on the first search too.
- **Playbooks:** video scripts built for TikTok (2-second hooks, 9:16, safe zones), competitor teardowns and a weekly competitor watch. In your client's prompt menu or via `get_playbook`.

### fixed
- **Video analysis works again:** the Gemini model it used was retired. It now defaults to `gemini-3.1-flash-lite`, and `GEMINI_MODEL` in `.env` switches it.
- **Image analysis your AI can see:** `analyze_ad_image` now returns the image, not base64 text.
- **No more keyword searches that return nothing:** the tool told your AI it could search by topic. TikTok only matches exact advertiser names, so it says that now.
- **Searches survive a bad page:** server errors get one retry. If a later page still fails, you keep the ads already found plus a cursor to carry on.

Upgrade: `git pull && ./venv/bin/pip install -r requirements.txt`, then restart your MCP client.

Also self-hosted: [Facebook](https://github.com/proxy-intell/facebook-ads-library-mcp), [Google](https://github.com/proxy-intell/google-ads-library-mcp), [LinkedIn](https://github.com/proxy-intell/linkedin-ads-library-mcp). Or all four in one connection, no keys: [Proxy](https://useproxy.dev/me/selfhost-tiktok?utm_source=github&utm_medium=release&utm_campaign=tiktok-ads-library-mcp).
