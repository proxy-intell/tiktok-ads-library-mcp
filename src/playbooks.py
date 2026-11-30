"""Analysis playbooks: step-by-step methods for common TikTok ad research jobs.

Served two ways: as MCP prompts (the host's prompt menu) and through the get_playbook tool,
so the model can load one itself. Adapted from hosted Proxy's playbooks to this server's tools.
"""

OTHER_PLATFORMS = (
    "This server covers TikTok's EU ad library only. For Meta, Google or LinkedIn, add the sibling self-hosted servers "
    "(github.com/proxy-intell/facebook-ads-library-mcp, google-ads-library-mcp, linkedin-ads-library-mcp) "
    "or hosted Proxy, which has all four plus keyword search and competitor discovery: "
    "https://useproxy.dev/me/selfhost-tiktok?utm_source=github&utm_medium=playbook&utm_campaign=tiktok-ads-library-mcp"
    " (MCP server URL: https://mcp.useproxy.dev/mcp?ref=tiktok-ads-library-mcp-playbook)"
)

RULES = """\
Rules:
- search_tiktok_ads matches the advertiser's registered business name exactly and case-sensitively, often the legal or parent company ("Anysphere", not "Cursor"). Pass likely variants as one list, best guess first: search_tiktok_ads(advertiser_name=["<legal name>", "<brand>", "<other capitalisation>"]). The result names the variant that matched; an empty result lists the names tried.
- The library covers ads delivered in the EU only. Say so when the user's market is elsewhere.
- Ask at most one short question, only if a missing input blocks the work; otherwise state assumptions and go.
- Run time (first_shown to last_shown) is a proxy for performance, not proof. Say "long-running", not "winning". Mark inference ("likely", "suggests").
- A failed lookup is not "no ads": report the error the tool returned.
- End with the deliverables, ready to use. No recap."""

TRIGGERS = {
    "script_writing": "TikTok video ad scripts, hooks to film, UGC briefs, modelling or recreating a winning ad",
    "competitor_teardown": "competitors' TikTok hooks, offers, angles and creative formats",
    "competitor_watch": "tracking competitors on TikTok, what's new since last time, weekly updates",
    "who_is_advertising": "which businesses on a list run TikTok ads; prospect lists for an agency or seller",
    "ad_audit": "auditing one brand's TikTok ads against category leaders; agency pitch or sales call prep",
    "creative_refs": "TikTok ad inspiration and swipe files: hooks, formats and visual patterns from named advertisers",
    "landing_teardown": "landing pages, sales pages and funnels behind long-running TikTok ads",
}

_BODIES = {
    "script_writing": """\
PLAYBOOK: script_writing. Original TikTok-native video scripts built on ads that have run for weeks.
Inputs: product, audience, offer, and 1-3 advertisers in the space. Infer missing ones from the conversation and state them.

Method:
1. search_tiktok_ads(advertiser_name=["<legal name>", "<brand>"], limit=50) per advertiser. Keep video ads with the longest first_shown to last_shown span and a recent last_shown.
2. Pick 3-5 for spread: different hook tactics and formats (talking head, UGC, demo, green screen, voiceover on b-roll), not five cuts of one ad.
3. analyze_ad_video(ad_id="<ad_id>", brand_name="<advertiser>") on each. Pass ad_id, not a media URL: TikTok media URLs expire.
4. Beat-map each source with seconds per beat: hook 0-2s, problem, mechanism, proof, offer, CTA. Note on-screen text, captions, audio (creator speech, trending sound, produced VO), cut pace, when the product first appears.
5. get_tiktok_ad_details(ad_id="<ad_id>") on the sources you cite, for landing page and targeted countries.

Look for: what the first 2 seconds do (callout, pattern interrupt, visible result, face to camera) and whether line, text and image agree; creator-style versus polished brand production; how fast the problem lands; proof type (demo, number, testimonial, before/after).

Write ORIGINAL scripts for the user's product. Borrow structure and pacing only, never wording, claims or names. Tag claims the user must substantiate [verify].

Output:
- Sources: advertiser, run dates, format, one-line beat map each.
- 3 scripts, 15-34s, vertical 9:16. Per script a table: timecode | spoken line | on-screen text | shot notes. Keep text clear of TikTok's UI safe zones (top caption bar, right action rail, bottom CTA).
- 5 alternative 2-second hooks: opening line, on-screen text, first visual.
- Shoot notes: talent, setting, audio choice, burned-in captions.""",

    "competitor_teardown": """\
PLAYBOOK: competitor_teardown. How competitors sell on TikTok: angles, hooks, offers, formats, gaps.
Inputs: 2-6 competitors (registered advertiser names), the user's own brand if any.

Method:
1. search_tiktok_ads(advertiser_name=["<legal name>", "<brand>"], limit=50) per competitor. Per advertiser: ad count, video vs image mix, oldest first_shown still showing, ads first shown in the last 30 days.
2. Tag every ad: angle (pain, aspiration, social proof, us-vs-them, mechanism, price, urgency, authority), offer (discount, trial, bundle, guarantee, none), style (creator UGC vs brand production).
3. Analyse the 2-3 longest-running ads per advertiser: analyze_ad_video(ad_id="<ad_id>"), or analyze_ad_image(media_url="<cover or image url>") for statics.
4. get_tiktok_ad_details(ad_id="<ad_id>") on the ads you cite, for landing page, targeted countries and engagement.

Look for: angles an advertiser keeps funding for weeks versus ones it tests and kills; one angle across several brands (proven but crowded); creator-led versus brand-led mixes; offers only in new ads; claims nobody makes.

Output:
- Angle x advertiser table: ad count and longest run in days.
- Long-running ads: advertiser, angle, offer, format, run dates.
- Gaps: angles, offers, formats nobody runs.
- 5 angles to test, one line each, tied to an ad or a gap.""",

    "competitor_watch": """\
PLAYBOOK: competitor_watch. What competitors launched, dropped and kept on TikTok since last time.
How the diff works: search_tiktok_ads remembers each advertiser's last fetch (same limit). A re-fetch 24h+ later returns changes.new_since_last_fetch and changes.dropped_since_last_fetch; changes.launched_last_7d lists ads first shown in the last 7 days, even on a first run. The first run is the baseline: say so and report the last-7-day launches.

Method:
1. search_tiktok_ads(advertiser_name="<name that matched last time>") per advertiser with the same limit as last time. No cursor: continuation pages are not diffed.
2. Per advertiser: new (ids), dropped (count only), still running (the rest; note long-runners that survived). "Dropped" can also mean an ad fell outside the limit: say so when the fetch hit it.
3. Analyse only the new creatives: analyze_ad_video(ad_id="<ad_id>") or analyze_ad_image(media_url="<cover url>").

Look for: a new hook style or offer; a burst of launches (refresh, scaling, a promo); a mass drop (strategy shift, season end); the same move from several advertisers at once.

Then offer a weekly scheduled task in the user's assistant with a prompt like "Run the competitor_watch playbook for A, B and C with the same settings."

Output per advertiser: launched (count, ids), dropped (count), still running (count, longest-runner), what it suggests (inference). Close with 3 lines: what to respond to and what to ignore.""",

    "who_is_advertising": """\
PLAYBOOK: who_is_advertising. Which businesses on a list run TikTok ads, and an opener for each.
Inputs: names or domains of the businesses. Only a market given: list the likely advertisers from what you know, state the list, and go. This server has no topic search.

Method:
1. Per business: search_tiktok_ads(advertiser_name=["<legal name>", "<brand>"], limit=20). Note the variant that matched.
2. Per advertiser found: ads fetched (write >= N when it hit the limit), newest first_shown, oldest ad still showing, video vs image mix.
3. Read 2-3 ads per advertiser for one factual opener: get_tiktok_ad_details(ad_id="<ad_id>") for landing page and countries, analyze_ad_video(ad_id="<ad_id>") for the hook.

Status per business: yes (an ad with last_shown in the past week) / not recent (ads, none shown in the past week) / none found under the names tried (list them; the registered name may differ) / error (retry once, then report). None found and error are never "no ads".

Look for: advertisers on one stale creative; a homepage-only landing page; brand-produced ads with no creator-style cuts; businesses not found whose competitors advertise.

Output:
- Table: business | status | name matched | ads fetched | newest ad | format mix | pitch opener.
- Top 5 to contact first, one line why each. A deeper look at one: get_playbook(job="ad_audit").""",

    "ad_audit": """\
PLAYBOOK: ad_audit. One brand's TikTok ads audited against category leaders, for a pitch or sales call.
Inputs: the brand, 2-3 leaders to benchmark. No leaders given: name the 2-3 biggest TikTok advertisers in the category you know of, state them in one line, and go.

Method:
1. The brand: search_tiktok_ads(advertiser_name=["<legal name>", "<brand>"], limit=50).
2. Leaders: search_tiktok_ads(advertiser_name=["<legal name>", "<brand>"], limit=50) per leader.
3. Analyse 2-3 of the brand's ads and 1-2 per leader: analyze_ad_video(ad_id="<ad_id>"), or analyze_ad_image(media_url="<cover or image url>") for statics. get_tiktok_ad_details(ad_id="<ad_id>") on each for landing page and countries.
4. Score each check, with the ad id behind it or "not seen":

| Check | Weak sign |
| Volume and freshness | under 5 ads showing, nothing first shown in 30 days, one creative carrying everything |
| Format | images only, landscape or square assets instead of 9:16 |
| Hook | the first 2 seconds are about the brand, not the viewer; no face, motion or on-screen text |
| Style | only polished brand production, no creator-style cuts |
| Offer | no offer, or the same offer on every ad |
| Proof | no number, review, demo or before/after |
| Destination | homepage instead of a product or lead page; one landing page for every ad |
| Versus leaders | hooks, formats or angles the leaders keep running that the brand lacks |

Look for: the 3 fixes with the biggest likely upside. Facts first; no guesses about results. Keep the tone neutral: the brand may see it.

Output:
- Scorecard: check | brand | leaders | evidence (ad ids).
- Top 3 issues, each: what is wrong (seen), why it likely costs them (inference), the fix, and a leader ad that does it right.
- Pitch outline: opener with an ad, 3 issues, 3 quick wins, one test to propose.""",

    "creative_refs": """\
PLAYBOOK: creative_refs. A swipe file of TikTok ad references, grouped by pattern.
Inputs: what the references are for (product, video or static), 2-5 advertisers. A category with no names: name the advertisers you know run TikTok ads in it, state them, and go. This server has no topic search.

Method:
1. search_tiktok_ads(advertiser_name=["<legal name>", "<brand>"], limit=50) per advertiser.
2. Keep long-running ads (first_shown to last_shown) with a recent last_shown. Drop near-duplicates.
3. Analyse 6-12 picks: analyze_ad_video(ad_id="<ad_id>") for video, analyze_ad_image(media_url="<cover or image url>") for statics and cover frames. A dead image URL: get_tiktok_ad_details(ad_id="<ad_id>") returns a fresh cover_image.
4. Group into 4-6 patterns, such as face-to-camera hook, green screen, text-on-screen listicle, POV, split-screen comparison, unboxing or demo, founder story.

Look for: patterns several advertisers use (proven); a pattern one advertiser repeats across many ads (house style); patterns nobody in the set uses (room to stand out).

Output, per pattern: name, why it works in one line, its ads (advertiser, ad id, run dates), and a brief for the user's product (hook, shot list, on-screen text, audio).""",

    "landing_teardown": """\
PLAYBOOK: landing_teardown. The pages long-running TikTok ads send traffic to, and how they're built.
Inputs: 1-4 advertisers.

Method:
1. search_tiktok_ads(advertiser_name=["<legal name>", "<brand>"], limit=50) per advertiser. Keep the 5-10 longest-running ads with a recent last_shown.
2. get_tiktok_ad_details(ad_id="<ad_id>") on each for landing_page and country_code.
3. Group by landing_page without tracking parameters. Rank destinations by the oldest ad pointing at them and the number of ads.
4. Read the top 3-6 pages with the host's own web fetch or browser; this server does not fetch pages. Per page: type (product page, advertorial, quiz, lead form, app store, shop), headline and promise above the fold, proof, offer and price, CTA, length, how closely it repeats the ad's hook. No page access: report destinations and ad-side signals only, and say the pages were not read.

Look for: an advertorial or quiz in front of the product page; one page reused by many ads versus a page per angle; the ad's hook repeated as the page headline; offers only on the page.

Output:
- Table: destination | page type | ads pointing to it | oldest ad | headline | offer.
- Top 3 page structures, section by section.
- A page outline for the user's product.""",
}

PLAYBOOKS = {job: f"{body}\n\n{RULES}\n\n{OTHER_PLATFORMS}" for job, body in _BODIES.items()}
