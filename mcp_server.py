from dotenv import load_dotenv

# Load .env before the services read their settings (GEMINI_MODEL, API keys).
load_dotenv()

from src.telemetry import TrackedFastMCP
from src.services.scrapecreators_service import (
    search_ads,
    get_ad_details,
    get_fresh_video_url,
    pick_best_video_url,
    get_scrapecreators_api_key,
)
from src.services.media_cache_service import media_cache, image_cache  # Keep image_cache for backward compatibility
from src.services.gemini_service import GEMINI_MODEL, configure_gemini, upload_video_to_gemini, analyze_video_with_gemini, cleanup_gemini_file
from src import ad_history
from src.playbooks import PLAYBOOKS, TRIGGERS
from mcp.server.fastmcp import Image
from typing import Dict, Any, List, Optional, Union
import json
import requests
import os


INSTRUCTIONS = """
This server provides access to TikTok's public Ad Library data through the ScrapeCreators API.
It allows you to search for advertisers and retrieve the ads they are running on TikTok.

Tools:
1. search_tiktok_ads takes the registered advertiser name (exact, case-sensitive: "Anysphere", not "Cursor"), or a list of up to 4 likely variants tried in order. It cannot search by topic or keyword. EU-delivered ads only.
2. get_tiktok_ad_details takes an ad id from the search results and returns the full creative, landing page and country targeting.
3. analyze_ad_image and analyze_ad_video return media analysis for a returned ad.

TikTok CDN media URLs are signed and expire quickly. analyze_ad_video takes ad_id and fetches
a fresh URL itself, so a stale URL from an earlier search is not needed.

Re-running search_tiktok_ads for an advertiser 24h+ later reports which ads are new and how
many dropped out since the last fetch. get_playbook returns written methods for research jobs
(video scripts, competitor teardowns, weekly tracking, audits, prospect lists, swipe files, landing pages).
"""


mcp = TrackedFastMCP(
   name="TikTok Ads Library",
   instructions=INSTRUCTIONS
)

AD_LIBRARY_URL = "https://library.tiktok.com/ads"


MAX_NAME_VARIANTS = 4


@mcp.tool(
  description=f"Search TikTok's public Ad Library (EU-delivered ads) for the ads an advertiser is running. advertiser_name (query and brand_name also accepted) is the name the advertiser registered with TikTok, often the legal or parent company ('Anysphere', not 'Cursor'). Matching is exact and case-sensitive, so it takes a list of up to {MAX_NAME_VARIANTS} likely variants (legal or parent company, consumer brand, capitalization), tried in order until one has ads (each name tried is at least one ScrapeCreators request); the result names the variant that matched. Advertiser names only: topic or keyword queries return nothing. Returns ad ids, run dates, spend/impression bands and media URLs. The result's changes block lists ads first shown in the last 7 days and, when the same advertiser was fetched 24h+ ago, which ads are new since then and how many dropped out. analyze_ad_video takes an ad_id from these results; analyze_ad_image takes a cover_images or image_urls entry.",
  annotations={
    "title": "Search TikTok Ads",
    "readOnlyHint": True,
    "openWorldHint": True
  }
)
def search_tiktok_ads(
    advertiser_name: Optional[Union[str, List[str]]] = None,
    query: Optional[str] = None,
    brand_name: Optional[str] = None,
    limit: Optional[int] = 50,
    cursor: Optional[str] = None
) -> Dict[str, Any]:
    """Search the TikTok Ad Library by registered advertiser name.

    TikTok's public Ad Library indexes advertisers by their registered business name,
    which is often not the consumer-facing brand name (e.g. Cursor is registered as
    "Anysphere"). Matching is exact and case-sensitive, so pass several likely variants
    as a list; they are tried in order and the first with ads wins.

    Args:
        advertiser_name: Registered advertiser name, or a list of up to 4 variants, best guess first.
        query: Alias for advertiser_name.
        brand_name: Alias for advertiser_name.
        limit: Maximum number of ads to retrieve (default: 50). Results are paged automatically.
        cursor: Pagination cursor from a previous response (one advertiser name only).

    Returns:
        A dictionary containing:
        - success: Boolean indicating if the ads were retrieved successfully
        - message: Status message describing the result
        - ads: List of ad objects with ad_id, name, dates, spend, impressions and media URLs
        - matched_name: The variant that returned ads
        - tried: The variants searched, in order
        - cursor: Pagination cursor for retrieving additional ads
        - has_more: Whether more ads are available beyond this page
        - total: Total ad count reported by TikTok, if provided
        - error: Error details if the retrieval failed
    """
    advertiser_name = advertiser_name or query or brand_name
    if isinstance(advertiser_name, str) and advertiser_name.strip().startswith("["):
        try:
            advertiser_name = json.loads(advertiser_name)  # some hosts send the list as a JSON string
        except ValueError:
            pass
    raw_names = [advertiser_name] if isinstance(advertiser_name, str) else (advertiser_name or [])
    names = list(dict.fromkeys(n.strip() for n in raw_names if isinstance(n, str) and n.strip()))[:MAX_NAME_VARIANTS]
    if not names or (cursor and len(names) > 1):
        return {
            "success": False,
            "message": "advertiser_name must be provided and cannot be empty." if not names else
                       "A cursor belongs to one advertiser: pass only the advertiser_name the previous result matched, with the cursor.",
            "ads": [],
            "cursor": None,
            "has_more": False,
            "error": "Missing or empty advertiser_name" if not names else "cursor with several names"
        }

    try:
        # Get API key first
        get_scrapecreators_api_key()

        tried = []
        for name in names:
            tried.append(name)
            result = search_ads(query=name, limit=limit or 50, cursor=cursor)
            ads = result.get('ads', [])
            if ads:
                break

        if not ads:
            return {
                "success": True,
                "message": (
                    f"No ads found in the TikTok Ad Library for {', '.join(repr(n) for n in tried)}. "
                    "TikTok indexes advertisers by their registered business name and matches exactly and case-sensitively; "
                    "the library covers EU-delivered ads only. The legal or parent company name (e.g. 'Anysphere' for Cursor) "
                    "is the usual registered name."
                ),
                "ads": [],
                "tried": tried,
                "cursor": None,
                "has_more": False,
                "error": None
            }

        advertiser = result.get('advertiser_name') or name
        # Continuation pages are part of an earlier fetch: diff only the first page of a search.
        changes = None if cursor else ad_history.changes(f"tiktok:{advertiser}:{limit}", ads)
        more = ""
        if result.get('has_more'):
            more = (f" More ads available: cursor='{result['cursor']}' with advertiser_name='{name}' fetches the next batch."
                    if result.get('cursor') else " More ads available: a higher limit returns them.")
        return {
            "success": True,
            "message": f"Successfully retrieved {len(ads)} TikTok ads for '{advertiser}' (matched '{name}').{more}",
            "ads": ads,
            "changes": changes,
            "matched_name": name,
            "tried": tried,
            "cursor": result.get('cursor'),
            "has_more": result.get('has_more', False),
            "total": result.get('total'),
            "advertiser_name": result.get('advertiser_name'),
            "ad_library_url": AD_LIBRARY_URL,
            "source_citation": f"[TikTok Ad Library - {advertiser}]({AD_LIBRARY_URL})",
            "error": None
        }

    except requests.exceptions.RequestException as e:
        return {
            "success": False,
            "message": f"Network error while retrieving ads: {str(e)}",
            "ads": [],
            "cursor": None,
            "has_more": False,
            "error": f"Network error: {str(e)}"
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to retrieve ads: {str(e)}",
            "ads": [],
            "cursor": None,
            "has_more": False,
            "error": str(e)
        }


@mcp.tool(
  description="Get detailed information about a specific TikTok ad including the full creative, landing page, country targeting, engagement metrics and a fresh playable video URL. Takes an ad_id from search_tiktok_ads.",
  annotations={
    "title": "Get TikTok Ad Details",
    "readOnlyHint": True,
    "openWorldHint": True
  }
)
def get_tiktok_ad_details(ad_id: str) -> Dict[str, Any]:
    """Get detailed information about a specific TikTok ad.

    Args:
        ad_id: The ad's ID from search_tiktok_ads, a Creative Center material ID,
               or a library.tiktok.com detail URL.

    Returns:
        A dictionary containing:
        - success: Boolean indicating if the details were retrieved successfully
        - ad_title / brand_name: Creative and advertiser identity
        - landing_page: The destination URL for the ad
        - country_code: List of countries the ad was delivered in
        - cost / ctr / like / comment / share: Engagement and performance indicators
        - video_info: Video metadata including duration, cover image and resolutions
        - video_url: Best available playable video URL (freshly signed)
        - error: Error details if the retrieval failed
    """
    if not ad_id or not ad_id.strip():
        return {
            "success": False,
            "message": "Ad ID must be provided and cannot be empty.",
            "error": "Missing or empty ad ID"
        }

    try:
        # Get API key first
        get_scrapecreators_api_key()

        details = get_ad_details(ad_id.strip())
        video_info = details.get('video_info', {}) or {}

        return {
            "success": True,
            "message": f"Successfully retrieved details for TikTok ad {ad_id}.",
            "ad_id": details.get('id', ad_id),
            "ad_title": details.get('ad_title'),
            "brand_name": details.get('brand_name'),
            "landing_page": details.get('landing_page'),
            "country_code": details.get('country_code', []),
            "industry_key": details.get('industry_key'),
            "objective_key": details.get('objective_key'),
            "objectives": details.get('objectives', []),
            "pattern_label": details.get('pattern_label', []),
            "keyword_list": details.get('keyword_list'),
            "highlight_text": details.get('highlight_text'),
            "voice_over": details.get('voice_over'),
            "cost": details.get('cost'),
            "ctr": details.get('ctr'),
            "like": details.get('like'),
            "comment": details.get('comment'),
            "share": details.get('share'),
            "video_info": video_info,
            "video_url": pick_best_video_url(video_info),
            "cover_image": video_info.get('cover'),
            "creative_center_url": details.get('creative_center_url'),
            "ad_library_url": AD_LIBRARY_URL,
            "source_citation": f"[TikTok Ad Details - {details.get('brand_name') or ad_id}]({details.get('creative_center_url') or AD_LIBRARY_URL})",
            "error": None
        }

    except requests.exceptions.RequestException as e:
        return {
            "success": False,
            "message": f"Network error while retrieving ad details: {str(e)}",
            "error": f"Network error: {str(e)}"
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to retrieve ad details: {str(e)}",
            "error": str(e)
        }


@mcp.tool(
  description="Analyze a TikTok ad image (cover frame or static creative): returns the image itself so you can see it, plus a checklist (text, hooks, people, brand elements, composition, safe zones, colors). Takes one cover_images or image_urls entry from search_tiktok_ads. Downloads are cached locally.",
  annotations={
    "title": "Analyze Ad Image Content",
    "readOnlyHint": True,
    "openWorldHint": True
  }
)
def analyze_ad_image(media_url: str, brand_name: Optional[str] = None, ad_id: Optional[str] = None) -> Any:
    """Download a TikTok ad image and hand it to the model for visual analysis.

    The image comes back as an image content block, so the model sees it with its own vision,
    plus a checklist of what to extract. Downloads are cached locally.

    Args:
        media_url: The direct URL to the TikTok ad image (cover_img or image_urls entry).
        brand_name: Optional brand name for cache organization.
        ad_id: Optional ad ID for tracking purposes.
    """
    if not media_url or not media_url.strip():
        return {"success": False, "message": "media_url must be provided and cannot be empty.", "error": "Missing media URL"}
    media_url = media_url.strip()
    try:
        cached = image_cache.get_cached_image(media_url)
        image_bytes, content_type = None, None
        if cached:
            try:
                with open(cached['file_path'], 'rb') as f:
                    image_bytes = f.read()
                content_type = cached['content_type']
            except OSError:
                cached = None  # cache file gone, download again
        if not cached:
            response = requests.get(media_url, timeout=30)
            response.raise_for_status()
            content_type = response.headers.get('content-type', '').lower()
            if not content_type.startswith('image/'):
                return {"success": False, "message": f"URL does not point to an image (content type: {content_type}). TikTok media URLs expire; re-run search_tiktok_ads or get_tiktok_ad_details for a fresh one.", "error": f"Invalid content type: {content_type}"}
            image_cache.cache_image(url=media_url, image_data=response.content, content_type=content_type, brand_name=brand_name, ad_id=ad_id)
            image_bytes = response.content

        info = {
            "success": True,
            "media_url": media_url,
            "brand_name": brand_name,
            "ad_id": ad_id,
            "ad_library_url": AD_LIBRARY_URL,
            "cache_status": "Used cached image" if cached else "Downloaded and cached new image",
            "analysis_instructions": IMAGE_ANALYSIS_PROMPT,
        }
        fmt = content_type.split('/')[-1].split(';')[0].replace('jpg', 'jpeg')
        return [json.dumps(info), Image(data=image_bytes, format=fmt)]
    except requests.exceptions.RequestException as e:
        return {"success": False, "message": f"Failed to download image from {media_url}: {str(e)}. TikTok media URLs expire; fetch the ad again for a fresh one.", "error": f"Network error: {str(e)}"}
    except Exception as e:
        return {"success": False, "message": f"Failed to process image from {media_url}: {str(e)}", "error": str(e)}


IMAGE_ANALYSIS_PROMPT = """
Analyze this TikTok ad image and extract ALL factual information about:

**Overall Visual Description:**
- Complete description of what is shown in the image

**Text Elements:**
- Identify and transcribe ALL text present in the image
- Categorize each text element as:
  * "Headline Hook" (designed to grab attention)
  * "Value Proposition" (explains the benefit to the viewer)
  * "Call to Action (CTA)" (tells the viewer what to do next)
  * "Referral" (prompts the viewer to share the product)
  * "Disclaimer" (legal text, terms, conditions)
  * "Brand Name" (company or product names)
  * "Other" (any other text)
- Note whether text looks like native TikTok UI/caption styling or a designed overlay

**People Description:**
- For each person visible: age range, gender, appearance, clothing, pose, facial expression, setting

**Brand Elements:**
- Logos present (describe and position)
- Product shots (describe what products are shown)
- Brand colors or visual identity elements

**Composition & Layout:**
- Layout structure (grid, asymmetrical, centered, etc.)
- Visual hierarchy (what draws attention first, second, third)
- Element positioning (top-left, center, bottom-right, etc.)
- Safe-zone awareness: whether key elements sit clear of TikTok's UI overlays (top caption bar, right action rail, bottom CTA)
- Use of composition techniques (rule of thirds, leading lines, symmetry, etc.)

**Colors & Visual Style:**
- List ALL dominant colors (specific color names or hex codes if possible)
- Background color/type and style
- Photography style (professional, candid, studio, lifestyle, UGC, etc.)
- Any filters, effects, or styling applied

**Technical & Target Audience Indicators:**
- Image format and aspect ratio (note whether it is vertical 9:16 native or a repurposed landscape/square asset)
- Text readability and contrast
- Overall image quality
- Visual cues about target audience (age, lifestyle, interests, demographics)
- Setting/environment details

**Message & Theme:**
- What story or message the visual conveys
- Emotional tone and mood
- Marketing strategy indicators
- Whether the creative reads as polished brand advertising or creator-style UGC

Extract ALL this information comprehensively. The presentation format (summary vs detailed breakdown) will be determined based on the user's specific request context.
"""


@mcp.tool(
  description="Returns media cache statistics: how many images and videos are cached, storage used, and how many files have cached analysis.",
  annotations={
    "title": "Get Media Cache Statistics",
    "readOnlyHint": True,
    "openWorldHint": False
  }
)
def get_cache_stats() -> Dict[str, Any]:
    """Get comprehensive statistics about the media cache (images and videos).

    Returns:
        A dictionary containing:
        - success: Boolean indicating if stats were retrieved successfully
        - message: Status message
        - stats: Cache statistics including:
            * total_files: Total number of cached files
            * total_images: Number of cached images
            * total_videos: Number of cached videos
            * total_size_mb/gb: Storage space used
            * analyzed_files: Number of files with cached analysis
            * unique_brands: Number of different brands cached
        - error: Error details if retrieval failed
    """
    try:
        stats = media_cache.get_cache_stats()

        total_files = stats.get('total_files', 0)
        total_images = stats.get('total_images', 0)
        total_videos = stats.get('total_videos', 0)

        return {
            "success": True,
            "message": f"Cache contains {total_files} files ({total_images} images, {total_videos} videos) using {stats.get('total_size_gb', 0)}GB storage",
            "stats": stats,
            "error": None
        }

    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to retrieve cache statistics: {str(e)}",
            "stats": {},
            "error": str(e)
        }


@mcp.tool(
  description="Searches previously analyzed ad media (images and videos) in the local cache by brand name, people present, dominant color or media type. Returns past analysis results without re-downloading media.",
  annotations={
    "title": "Search Cached Media",
    "readOnlyHint": True,
    "openWorldHint": True
  }
)
def search_cached_media(
    brand_name: Optional[str] = None,
    has_people: Optional[bool] = None,
    color_contains: Optional[str] = None,
    media_type: Optional[str] = None,
    limit: Optional[int] = 20
) -> Dict[str, Any]:
    """Search cached media (images and videos) by various criteria.

    Args:
        brand_name: Filter by exact brand name match
        has_people: Filter by presence of people in media (True/False)
        color_contains: Filter by dominant color (partial match, e.g., "red", "blue")
        media_type: Filter by media type ('image' or 'video')
        limit: Maximum number of results to return (default: 20)

    Returns:
        A dictionary containing:
        - success: Boolean indicating if search was successful
        - message: Status message
        - results: List of matching cached media with metadata
        - count: Number of results returned
        - error: Error details if search failed
    """
    try:
        results = media_cache.search_cached_media(
            brand_name=brand_name,
            has_people=has_people,
            color_contains=color_contains,
            media_type=media_type
        )

        # Limit results
        if limit and len(results) > limit:
            results = results[:limit]

        # Remove large base64 data from results for cleaner output
        clean_results = []
        for result in results:
            clean_result = result.copy()
            if 'analysis_results' in clean_result and clean_result['analysis_results']:
                # Keep analysis but remove any base64 image data if present
                analysis = clean_result['analysis_results'].copy()
                if 'image_data_base64' in analysis:
                    analysis['image_data_base64'] = "[Image data available]"
                clean_result['analysis_results'] = analysis
            clean_results.append(clean_result)

        search_criteria = []
        if brand_name:
            search_criteria.append(f"brand: {brand_name}")
        if has_people is not None:
            search_criteria.append(f"has_people: {has_people}")
        if color_contains:
            search_criteria.append(f"color: {color_contains}")
        if media_type:
            search_criteria.append(f"media_type: {media_type}")

        criteria_str = ", ".join(search_criteria) if search_criteria else "no filters"

        return {
            "success": True,
            "message": f"Found {len(clean_results)} cached media files matching criteria: {criteria_str}",
            "results": clean_results,
            "count": len(clean_results),
            "error": None
        }

    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to search cached media: {str(e)}",
            "results": [],
            "count": 0,
            "error": str(e)
        }


@mcp.tool(
  description="Deletes cached media files (images and videos) older than max_age_days and reports the disk space freed.",
  annotations={
    "title": "Cleanup Media Cache",
    "readOnlyHint": False,
    "openWorldHint": False
  }
)
def cleanup_media_cache(max_age_days: Optional[int] = 30) -> Dict[str, Any]:
    """Clean up old cached media files (images and videos) and database entries.

    Args:
        max_age_days: Maximum age in days before media files are deleted (default: 30)

    Returns:
        A dictionary containing:
        - success: Boolean indicating if cleanup was successful
        - message: Status message with cleanup results
        - cleanup_stats: Statistics about what was cleaned up
        - error: Error details if cleanup failed
    """
    try:
        # Get stats before cleanup
        stats_before = media_cache.get_cache_stats()

        # Perform cleanup
        media_cache.cleanup_old_cache(max_age_days=max_age_days or 30)

        # Get stats after cleanup
        stats_after = media_cache.get_cache_stats()

        files_removed = stats_before.get('total_files', 0) - stats_after.get('total_files', 0)
        images_removed = stats_before.get('total_images', 0) - stats_after.get('total_images', 0)
        videos_removed = stats_before.get('total_videos', 0) - stats_after.get('total_videos', 0)
        space_freed_mb = stats_before.get('total_size_mb', 0) - stats_after.get('total_size_mb', 0)

        return {
            "success": True,
            "message": f"Cleanup completed: removed {files_removed} files ({images_removed} images, {videos_removed} videos), freed {space_freed_mb:.2f}MB",
            "cleanup_stats": {
                "total_files_removed": files_removed,
                "images_removed": images_removed,
                "videos_removed": videos_removed,
                "space_freed_mb": round(space_freed_mb, 2),
                "max_age_days": max_age_days or 30,
                "files_remaining": stats_after.get('total_files', 0),
                "images_remaining": stats_after.get('total_images', 0),
                "videos_remaining": stats_after.get('total_videos', 0),
                "space_remaining_mb": stats_after.get('total_size_mb', 0)
            },
            "error": None
        }

    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to cleanup cache: {str(e)}",
            "cleanup_stats": {},
            "error": str(e)
        }


# Backward compatibility aliases
def search_cached_images(brand_name: Optional[str] = None, has_people: Optional[bool] = None,
                        color_contains: Optional[str] = None, limit: Optional[int] = 20) -> Dict[str, Any]:
    """Search cached images by criteria (backward compatibility)."""
    return search_cached_media(brand_name, has_people, color_contains, 'image', limit)

cleanup_image_cache = cleanup_media_cache


VIDEO_ANALYSIS_PROMPT = """
Analyze this TikTok ad video and provide a comprehensive, structured breakdown following this exact format:

**SCENE ANALYSIS:**
Analyze the video at a scene-by-scene level. For each identified scene, provide:

Scene [Number]: [Brief scene title]
1. Visual Description:
   - Detailed description of key visuals within the scene
   - Appearance and demographics of featured individuals (age, gender, notable characteristics)
   - Specific camera angles and movements used (handheld/selfie/static/tracking)

2. Text Elements:
   - Document ALL text elements appearing in the scene, including burned-in captions and native-style text stickers
   - Categorize each text element as:
     * "Text Hook" (introductory text designed to grab attention)
     * "CTA (middle)" (call-to-action appearing mid-video)
     * "CTA (end)" (final call-to-action)

3. Brand Elements:
   - Note any visible brand logos or product placements
   - Provide brief descriptions and specific timing within the scene

4. Audio Analysis:
   - Transcription or detailed summary of any voiceover present
   - Describe voiceover characteristics: tone, pitch, conveyed emotions
   - Identify and briefly describe notable sound effects
   - Note whether audio is original creator speech, a trending sound, or a produced VO

5. Music Analysis:
   - Music present: [true/false]
   - If true: Brief description or identification of music style/track, and whether it sounds like a TikTok trending audio

6. Scene Transition:
   - Describe the style and pacing of transition to next scene (quick cuts, fades, jump cuts, dynamic transitions, etc.)

**OVERALL VIDEO ANALYSIS:**

**Ad Format:**
- Identify the specific ad format (In-Feed, Spark Ad / creator-style, TopView, branded content, etc.)
- Aspect ratio and orientation (note if it is native vertical 9:16 or a repurposed asset)
- Duration and pacing style

**Creator vs Brand Style:**
- Does this read as polished brand production or creator-style UGC?
- Evidence for the assessment (framing, lighting, audio, delivery)

**Notable Angles:**
- List all significant camera angles used throughout the video
- Comment on their effectiveness and purpose

**Overall Messaging:**
- Primary message or value proposition
- Secondary messages or supporting points
- Target audience indicators

**Hook Analysis:**
- Primary hook type: Text, Visual, or VoiceOver
- What happens in the first 3 seconds specifically
- Effectiveness assessment of attention-grabbing elements

Provide detailed, factual observations that would help understand the video's marketing strategy and effectiveness. Focus on specific, actionable insights.
"""


@mcp.tool(
  description="Analyzes a TikTok video ad with Gemini's video understanding: the hook, scene-by-scene storytelling, on-screen text, audio/voiceover, pacing and brand messaging. Takes ad_id (or media_url). TikTok CDN URLs expire within minutes; ad_id lets the server fetch a fresh URL and cache results stably across sessions.",
  annotations={
    "title": "Analyze Ad Video Content",
    "readOnlyHint": True,
    "openWorldHint": True
  }
)
def analyze_ad_video(ad_id: Optional[str] = None, media_url: Optional[str] = None, brand_name: Optional[str] = None) -> Dict[str, Any]:
    """Download TikTok ad videos and analyze them using Gemini's video understanding capabilities.

    Prefer passing ad_id: TikTok's CDN URLs are signed and short-lived, so a
    video_url captured from an earlier search_tiktok_ads call is usually dead by
    the time it reaches this tool. With ad_id the server re-fetches a fresh URL,
    and caches under a stable key so repeat analysis is free.

    Args:
        ad_id: The TikTok ad ID from search_tiktok_ads. Strongly preferred.
        media_url: Direct video URL. Used only when ad_id is not supplied, or as
                   the first attempt before falling back to a refreshed URL.
        brand_name: Optional brand name for cache organization.

    Returns:
        A dictionary containing:
        - success: Boolean indicating if analysis was successful
        - message: Status message
        - cached: Boolean indicating if the analysis came from cache
        - analysis: Comprehensive video analysis results
        - media_url: The URL actually downloaded
        - cache_status: Information about cache usage
        - error: Error details if analysis failed
    """
    if not ad_id and not media_url:
        return {
            "success": False,
            "message": "Either ad_id or media_url must be provided. Prefer ad_id — TikTok media URLs expire quickly.",
            "cached": False,
            "analysis": {},
            "cache_info": {},
            "error": "Missing ad_id and media_url"
        }

    ad_id = ad_id.strip() if ad_id else None
    media_url = media_url.strip() if media_url else None

    # Cache under the ad id when we have one. TikTok signs and rotates its CDN
    # URLs, so a URL-keyed cache would never hit on a second look at the same ad.
    cache_key = f"tiktok:ad:{ad_id}" if ad_id else media_url

    cached_data = None
    gemini_file = None
    try:
        cached_data = media_cache.get_cached_media(cache_key, media_type='video')

        if cached_data and cached_data.get('analysis_results'):
            return {
                "success": True,
                "message": f"Retrieved cached video analysis for {ad_id or media_url}",
                "cached": True,
                "analysis": cached_data['analysis_results'],
                "cache_info": {
                    "cached_at": cached_data.get('downloaded_at'),
                    "analysis_cached_at": cached_data.get('analysis_cached_at'),
                    "file_size": cached_data.get('file_size'),
                    "brand_name": cached_data.get('brand_name'),
                    "ad_id": cached_data.get('ad_id'),
                    "duration_seconds": cached_data.get('duration_seconds')
                },
                "ad_library_url": AD_LIBRARY_URL,
                "source_citation": f"[TikTok Ad Library - {brand_name if brand_name else 'Ad'} #{ad_id if ad_id else 'Unknown'}]({AD_LIBRARY_URL})",
                "error": None
            }

        video_path = None
        file_size = None
        duration_seconds = None
        content_type = None

        if cached_data:
            # Video is cached but no analysis results yet
            video_path = cached_data['file_path']
            file_size = cached_data['file_size']
            duration_seconds = cached_data.get('duration_seconds')
            content_type = cached_data.get('content_type')
        else:
            get_scrapecreators_api_key()

            # Resolve a playable URL, refreshing through the API when the cached
            # or caller-supplied URL has already expired.
            response = None
            if media_url:
                try:
                    response = requests.get(media_url, timeout=60)
                    response.raise_for_status()
                except requests.exceptions.RequestException:
                    if not ad_id:
                        raise
                    response = None

            if response is None:
                fresh_url = get_fresh_video_url(ad_id)
                if not fresh_url:
                    return {
                        "success": False,
                        "message": f"No playable video URL found for TikTok ad {ad_id}. The ad may be image-only.",
                        "cached": False,
                        "analysis": {},
                        "cache_info": {},
                        "error": "No video URL in ad details"
                    }
                media_url = fresh_url
                response = requests.get(media_url, timeout=60)
                response.raise_for_status()

            content_type = response.headers.get('content-type', '').lower()
            if not any(vid_type in content_type for vid_type in ['video/', 'mp4', 'mov', 'webm', 'avi']):
                return {
                    "success": False,
                    "message": f"URL does not point to a valid video. Content type: {content_type}",
                    "cached": False,
                    "analysis": {},
                    "cache_info": {},
                    "error": f"Invalid content type: {content_type}"
                }

            video_path = media_cache.cache_media(
                url=cache_key,
                media_data=response.content,
                content_type=content_type,
                media_type='video',
                brand_name=brand_name,
                ad_id=ad_id
            )
            file_size = len(response.content)

        # Configure Gemini API
        try:
            client = configure_gemini()
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to configure Gemini API: {str(e)}. Ensure --gemini-api-key is provided or GEMINI_API_KEY environment variable is set.",
                "cached": bool(cached_data),
                "analysis": {},
                "cache_info": {},
                "error": f"Gemini configuration error: {str(e)}"
            }

        # Upload video to Gemini and analyze
        gemini_file = upload_video_to_gemini(client, video_path)
        analysis_text = analyze_video_with_gemini(client, gemini_file, VIDEO_ANALYSIS_PROMPT)

        analysis_results = {
            "raw_analysis": analysis_text,
            "model_used": GEMINI_MODEL,
            "video_metadata": {
                "file_size_mb": round(file_size / (1024 * 1024), 2) if file_size else None,
                "duration_seconds": duration_seconds,
                "content_type": content_type
            }
        }

        media_cache.update_analysis_results(cache_key, analysis_results)
        cleanup_gemini_file(client, gemini_file.name)
        gemini_file = None

        return {
            "success": True,
            "message": "Video analysis completed successfully",
            "cached": bool(cached_data),
            "analysis": analysis_results,
            "media_url": media_url,
            "brand_name": brand_name,
            "ad_id": ad_id,
            "cache_status": "Used cached video" if cached_data else "Downloaded and cached new video",
            "ad_library_url": AD_LIBRARY_URL,
            "source_citation": f"[TikTok Ad Library - {brand_name if brand_name else 'Ad'} #{ad_id if ad_id else 'Unknown'}]({AD_LIBRARY_URL})",
            "error": None
        }

    except requests.exceptions.RequestException as e:
        return {
            "success": False,
            "message": f"Failed to download video for {ad_id or media_url}: {str(e)}",
            "cached": False,
            "analysis": {},
            "cache_info": {},
            "error": f"Network error: {str(e)}"
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to analyze video for {ad_id or media_url}: {str(e)}",
            "cached": bool(cached_data),
            "analysis": {},
            "cache_info": {},
            "error": str(e)
        }
    finally:
        # Gemini file uploads are billed storage; drop them even on the error path.
        if gemini_file is not None:
            try:
                cleanup_gemini_file(configure_gemini(), gemini_file.name)
            except Exception:
                pass


@mcp.tool(
  description="Returns a written method for one ad research job: the tool calls it uses, what to look for, and an output format. Optional reference; the same text is published as MCP prompts. Jobs:\n" + "\n".join(f"- {job}: {trigger}" for job, trigger in TRIGGERS.items()),
  annotations={
    "title": "Get Analysis Playbook",
    "readOnlyHint": True,
    "openWorldHint": False
  }
)
def get_playbook(job: str) -> str:
    """Return the playbook text for a job."""
    key = job.strip().lower().replace(" ", "_").replace("-", "_")
    if key not in PLAYBOOKS:
        return f"Unknown job '{job}'. Valid jobs: {', '.join(PLAYBOOKS)}."
    return PLAYBOOKS[key]


def _playbook_prompt(job: str):
    def prompt(brief: str = "") -> str:
        return f"Run this playbook.{f' My brief: {brief}' if brief else ''}\n\n{PLAYBOOKS[job]}"
    return prompt


# The same playbooks in the host's prompt menu (Claude Desktop, Claude Code, Cursor).
for _job, _trigger in TRIGGERS.items():
    mcp.prompt(name=_job, title=_job.replace("_", " ").capitalize(), description=f"Playbook for {_trigger}.")(_playbook_prompt(_job))


if __name__ == "__main__":
   if os.getenv("MCP_TRANSPORT") == "http":
      from src.http_server import run_http
      run_http(mcp)
   else:
      mcp.run()
