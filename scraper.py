#!/usr/bin/env python3
"""
Scraper for USF Faculty Honors website.
- Search honorees by name
- Fetch faculty profile (department, background, awards)
- Fetch opportunities/awards list (for recommendation)
"""

import re
import sys
import asyncio
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import requests

HONOREES_URL = "https://awards.research.usf.edu/honorees/"
HONOREES_API_URL = "https://awards.research.usf.edu/honorees/honorees.php"
OPPORTUNITIES_URL = "https://awards.research.usf.edu/opportunities/"
BASE_URL = "https://awards.research.usf.edu/"


def _ensure_windows_proactor_event_loop() -> None:
    """
    Playwright launches browser processes via asyncio subprocess APIs.

    On Windows, some environments (or libraries) switch the asyncio event loop policy
    to a selector-based loop that doesn't support subprocesses, which can raise
    NotImplementedError when Playwright starts. Force the Proactor policy on Windows.
    """
    if not sys.platform.startswith("win"):
        return
    try:
        policy_cls = getattr(asyncio, "WindowsProactorEventLoopPolicy", None)
        if policy_cls is not None:
            asyncio.set_event_loop_policy(policy_cls())
    except Exception:
        # Best-effort: if this fails, Playwright may still work with the default policy.
        pass


def _normalize_name(name: str) -> str:
    """Normalize name for fuzzy matching."""
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def _launch_browser(playwright_obj):
    """
    Launch a browser, preferring system Edge/Chrome on Windows to avoid
    Access Denied with Playwright's bundled Chromium.
    """
    try:
        return playwright_obj.chromium.launch(headless=True)
    except Exception:
        pass
    if sys.platform.startswith("win"):
        for channel in ("msedge", "chrome"):
            try:
                return playwright_obj.chromium.launch(headless=True, channel=channel)
            except Exception:
                continue
    raise RuntimeError("Could not launch browser. Run: python -m playwright install chromium")


def _fetch_honorees_api() -> List[dict]:
    """Fetch all honorees from the API. Returns list of {name, indiv_link, award_link, college, award_year}."""
    try:
        r = requests.get(
            HONOREES_API_URL,
            timeout=30,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        )
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else []
    except Exception as e:
        print(f"Honorees API fetch error: {e}", file=sys.stderr)
        return []


def _extract_award_text(award_link: str) -> str:
    """Extract display text from award_link HTML."""
    if not award_link:
        return ""
    m = re.search(r">([^<]+)</a>", award_link)
    return m.group(1).strip() if m else ""


def search_honorees(name: str) -> List[Dict[str, str]]:
    """
    Search the honorees API for a professor by name.
    Returns list of matches with {name, award, college, year, profile_url, profile_id}.
    """
    name_norm = _normalize_name(name)
    name_parts = [p for p in name_norm.split() if len(p) > 1]
    results: List[Dict[str, str]] = []
    seen_ids: set = set()

    records = _fetch_honorees_api()
    for rec in records:
        rec_name = (rec.get("name") or "").strip()
        rec_norm = _normalize_name(rec_name)
        matches = (
            name_norm in rec_norm
            or (len(name_parts) >= 2 and all(p in rec_norm for p in name_parts))
            or (name_parts and all(p in rec_norm for p in name_parts))
        )
        if not matches:
            continue

        indiv_link = rec.get("indiv_link") or ""
        profile_id = ""
        profile_url = ""
        m = re.search(r"[?&]id=(\d+)", indiv_link)
        if m:
            profile_id = m.group(1)
            profile_url = urljoin(BASE_URL, f"/profiles/?id={profile_id}")

        key = (profile_id, rec_name, rec.get("award_year", ""))
        if key in seen_ids:
            continue
        seen_ids.add(key)

        award = _extract_award_text(rec.get("award_link") or "")
        college = (rec.get("college") or "").strip()
        year = (rec.get("award_year") or "").strip()

        results.append(
            {
                "name": rec_name,
                "award": award,
                "college": college,
                "year": year,
                "profile_url": profile_url,
                "profile_id": profile_id,
            }
        )

    return results


def fetch_profile(profile_id: str) -> Optional[Dict[str, str]]:
    """
    Fetch a single faculty profile page.
    Returns {name, title, department, college, bio, awards, profile_url} or None.
    """
    _ensure_windows_proactor_event_loop()
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        print(
            f"Playwright import error: {e}. "
            f"Ensure dependencies are installed (pip install -r requirements.txt).",
            file=sys.stderr,
        )
        return None

    url = f"https://awards.research.usf.edu/profiles/?id={profile_id}"

    data: Dict[str, str] = {
        "name": "",
        "title": "",
        "department": "",
        "college": "",
        "bio": "",
        "awards": "",
        "profile_url": url,
    }

    try:
        with sync_playwright() as p:
            browser = None
            context = None
            try:
                browser = _launch_browser(p)
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                )
                page = context.new_page()

                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(2000)

                h1 = page.query_selector("h1")
                if h1:
                    data["name"] = (h1.inner_text() or "").strip()

                for p_el in page.query_selector_all("p"):
                    text = (p_el.inner_text() or "").strip()
                    if not text or len(text) < 20:
                        continue
                    if "Professor" in text or "Associate" in text or "Assistant" in text:
                        data["title"] = text[:200]
                    if "College of" in text or "Department of" in text or "School of" in text:
                        if not data["department"] and "Department" in text:
                            data["department"] = text[:150]
                        if not data["college"] and ("College" in text or "School" in text):
                            data["college"] = text[:150]
                    if len(text) > 100 and not data["bio"]:
                        data["bio"] = text[:800]

                awards_el = page.query_selector("[class*='award'], [class*='honor']")
                if awards_el:
                    data["awards"] = (awards_el.inner_text() or "").strip()[:500]

                body = page.inner_text("body") or ""
                if not data["bio"] and len(body) > 100:
                    data["bio"] = body[:800]
            except Exception as e:
                print(
                    "Playwright scraping error (profile fetch): "
                    f"{e}. If this is your first run, install browsers with: "
                    "`python -m playwright install chromium`",
                    file=sys.stderr,
                )
            finally:
                try:
                    if context is not None:
                        context.close()
                except Exception:
                    pass
                try:
                    if browser is not None:
                        browser.close()
                except Exception:
                    pass
    except Exception as e:
        print(
            "Playwright startup error (profile fetch): "
            f"{e}. If this is your first run, install browsers with: "
            "`python -m playwright install chromium`",
            file=sys.stderr,
        )

    return data if data.get("name") or data.get("bio") else None


def get_opportunities_sample(max_items: int = 200) -> List[Dict[str, str]]:
    """
    Fetch a sample of opportunities (awards) for matching.
    Returns list of {title, deadline, url, ...}.
    """
    _ensure_windows_proactor_event_loop()
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        print(
            f"Playwright import error: {e}. "
            f"Ensure dependencies are installed (pip install -r requirements.txt).",
            file=sys.stderr,
        )
        return []

    results: List[Dict[str, str]] = []
    seen: set = set()

    try:
        with sync_playwright() as p:
            browser = None
            context = None
            try:
                browser = _launch_browser(p)
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                )
                page = context.new_page()

                page.goto(OPPORTUNITIES_URL, wait_until="networkidle", timeout=60000)
                page.wait_for_selector("table tbody tr", timeout=20000)

                for sel in ["select[name='opportunities-table_length']", "select[name*='_length']", "select"]:
                    try:
                        page.select_option(sel, value="100")
                        page.wait_for_timeout(2000)
                        break
                    except Exception:
                        continue

                headers = [(h.inner_text() or "").strip().lower() for h in page.query_selector_all("table thead th")]
                title_col = next(
                    (i for i, t in enumerate(headers) if any(k in t for k in ["award", "opportunity", "title"])),
                    0,
                )
                deadline_col = next((i for i, t in enumerate(headers) if any(k in t for k in ["deadline", "due"])), -1)

                for row in page.query_selector_all("table tbody tr"):
                    if len(results) >= max_items:
                        break
                    cells = row.query_selector_all("td")
                    if not cells:
                        continue
                    link = row.query_selector("a[href]")
                    url = link.get_attribute("href") if link else ""
                    if not url or url.startswith("#"):
                        continue
                    full_url = urljoin(OPPORTUNITIES_URL, url)
                    if full_url in seen:
                        continue
                    seen.add(full_url)

                    title = (cells[title_col].inner_text() or "").strip() if title_col < len(cells) else ""
                    deadline = (cells[deadline_col].inner_text() or "").strip() if 0 <= deadline_col < len(cells) else ""
                    if not title:
                        title = (link.inner_text() or "").strip()[:80] if link else full_url

                    results.append({"title": title, "deadline": deadline, "url": full_url})
            except Exception as e:
                print(
                    "Playwright scraping error (opportunities): "
                    f"{e}. If this is your first run, install browsers with: "
                    "`python -m playwright install chromium`",
                    file=sys.stderr,
                )
            finally:
                try:
                    if context is not None:
                        context.close()
                except Exception:
                    pass
                try:
                    if browser is not None:
                        browser.close()
                except Exception:
                    pass
    except Exception as e:
        print(
            "Playwright startup error (opportunities): "
            f"{e}. If this is your first run, install browsers with: "
            "`python -m playwright install chromium`",
            file=sys.stderr,
        )

    return results


if __name__ == "__main__":
    import json
    name = sys.argv[1] if len(sys.argv) > 1 else "Giacomo"
    matches = search_honorees(name)
    print(json.dumps(matches, indent=2))
    if matches and matches[0].get("profile_id"):
        profile = fetch_profile(matches[0]["profile_id"])
        print("\n--- Profile ---\n", json.dumps(profile, indent=2) if profile else "None")
