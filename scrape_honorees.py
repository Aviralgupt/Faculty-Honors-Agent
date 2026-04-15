"""
Scrape honorees page: intercept network requests, wait for table, report API URLs and row data.
Run: python scrape_honorees.py
"""
import asyncio
import re
from pathlib import Path

from playwright.async_api import async_playwright


def url_looks_like_honorees(url: str) -> bool:
    """Check if URL might return honorees/data (honor, api, data, search)."""
    lower = url.lower()
    if any(skip in lower for skip in ("google-analytics", "doubleclick", "analytics", "gtm")):
        return False
    return any(kw in lower for kw in ("honor", "api", "data", "search"))


async def main():
    captured_requests = []  # (url, method, resource_type)
    output_lines = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()

        page = await context.new_page()

        def on_request(request):
            rt = request.resource_type
            if rt in ("xhr", "fetch"):
                captured_requests.append((request.url, request.method, rt))

        page.on("request", on_request)

        print("Navigating to https://awards.research.usf.edu/honorees/ ...")
        await page.goto("https://awards.research.usf.edu/honorees/", wait_until="networkidle")

        print("Waiting 15 seconds for table to load...")
        await asyncio.sleep(15)

        # Count table rows and capture first 3
        rows = await page.query_selector_all("table tbody tr")
        row_count = len(rows)

        sample_rows = []
        for i, row in enumerate(rows[:3]):
            try:
                text = await row.inner_text()
                sample_rows.append(text.strip())
            except Exception as e:
                sample_rows.append(f"[Error: {e}]")

        # Build report
        output_lines.append("=" * 60)
        output_lines.append("HONOREES PAGE SCRAPE REPORT")
        output_lines.append("=" * 60)
        output_lines.append("")
        output_lines.append("--- CAPTURED XHR/FETCH REQUESTS ---")
        for url, method, rt in captured_requests:
            output_lines.append(f"  [{method}] {url} ({rt})")

        output_lines.append("")
        output_lines.append("--- API URLs LIKELY RETURNING HONOREES DATA ---")
        honoree_urls = [
            u for u, _, _ in captured_requests
            if url_looks_like_honorees(u)
        ]
        if honoree_urls:
            for u in honoree_urls:
                output_lines.append(f"  {u}")
        else:
            output_lines.append("  (none found matching honor/api/data/search)")

        output_lines.append("")
        output_lines.append("--- TABLE DATA ---")
        output_lines.append(f"  Row count: {row_count}")
        output_lines.append("  Sample rows (first 3):")
        for i, t in enumerate(sample_rows, 1):
            output_lines.append(f"    Row {i}: {repr(t[:200])}{'...' if len(t) > 200 else ''}")

        report = "\n".join(output_lines)
        print(report)

        # Save to temp file
        out_path = Path(__file__).parent / "temp_honorees_report.txt"
        out_path.write_text(report, encoding="utf-8")
        print(f"\nReport saved to: {out_path}")

        if honoree_urls:
            urls_path = Path(__file__).parent / "temp_honorees_api_urls.txt"
            urls_path.write_text("\n".join(honoree_urls), encoding="utf-8")
            print(f"API URLs saved to: {urls_path}")

        await browser.close()

    return report


if __name__ == "__main__":
    asyncio.run(main())
