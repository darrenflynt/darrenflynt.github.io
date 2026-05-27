#!/usr/bin/env python3
"""
Fetches the three most recent FinOps Insider editions and subscriber count,
then writes newsletter.json to the repo root for the website to consume.

Data sources:
  - Editions: https://linkedinrss.cns.me/7360380550928371712 (public RSS scraper)
  - Subscriber count: scraped from the public LinkedIn newsletter page

Run locally:  python scripts/fetch_newsletter.py
Run via CI:   GitHub Actions (.github/workflows/update-newsletter.yml)
"""

import json
import os
import re
import sys
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

NEWSLETTER_ID  = "7360380550928371712"
NEWSLETTER_URL = f"https://www.linkedin.com/newsletters/the-finops-insider-{NEWSLETTER_ID}/"
RSS_URL        = f"https://linkedinrss.cns.me/{NEWSLETTER_ID}"

# Resolve output path relative to this script's location
SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "..", "newsletter.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

# Hard-coded fallback — always shown if both fetches fail
FALLBACK = {
    "subscriber_count": "452",
    "editions": [
        {
            "number": "29",
            "title": "The Recovery Delta",
            "description": "Why backups are a technical metric, but downtime is a financial one. What your board actually needs to understand about recovery.",
            "url": NEWSLETTER_URL,
        },
        {
            "number": "28",
            "title": "Stop Buying Security and Start Demanding a Risk Framework",
            "description": "If your IT leader's cybersecurity plan can be summarized as we do security, your balance sheet is exposed.",
            "url": NEWSLETTER_URL,
        },
        {
            "number": "27",
            "title": "The IT Integration Gap: Where Roll-Ups Quietly Lose Turns",
            "description": "You can close an acquisition in 60 days. You cannot stabilize the operating environment in 60 days. That gap is where portfolio value leaks.",
            "url": NEWSLETTER_URL,
        },
    ],
}


def fetch_editions():
    """Pull the three most recent editions from the RSS feed."""
    print(f"Fetching RSS from {RSS_URL} ...")
    try:
        resp = requests.get(RSS_URL, headers=HEADERS, timeout=20)
        resp.raise_for_status()
    except Exception as e:
        print(f"  RSS fetch failed: {e}")
        return None

    # Try xml parser first, fall back to html.parser if lxml-xml unavailable
    try:
        soup = BeautifulSoup(resp.text, "xml")
    except Exception:
        try:
            soup = BeautifulSoup(resp.text, "lxml-xml")
        except Exception:
            soup = BeautifulSoup(resp.text, "html.parser")

    items = soup.find_all("item")[:3]

    if not items:
        print("  No RSS items found.")
        return None

    editions = []
    for item in items:
        title_tag = item.find("title")
        link_tag  = item.find("link")
        desc_tag  = item.find("description")

        title = title_tag.get_text(strip=True) if title_tag else ""
        url   = link_tag.get_text(strip=True)  if link_tag  else NEWSLETTER_URL
        desc  = ""
        if desc_tag:
            raw  = BeautifulSoup(desc_tag.get_text(strip=True), "html.parser").get_text()
            desc = raw[:160].rstrip() + ("..." if len(raw) > 160 else "")

        # Extract edition number from title e.g. "Edition 23: ..."
        number = ""
        m = re.match(r"Edition\s+(\d+)[:\.\s]", title, re.IGNORECASE)
        if m:
            number = m.group(1)
            title  = re.sub(r"^Edition\s+\d+[:\.\s]+\s*", "", title, flags=re.IGNORECASE).strip()

        editions.append({"number": number, "title": title, "description": desc, "url": url})

    print(f"  Got {len(editions)} editions from RSS.")
    return editions


def fetch_subscriber_count():
    """Scrape subscriber count from the public LinkedIn newsletter page."""
    print(f"Fetching subscriber count from {NEWSLETTER_URL} ...")
    try:
        resp = requests.get(NEWSLETTER_URL, headers=HEADERS, timeout=20)
        resp.raise_for_status()
    except Exception as e:
        print(f"  LinkedIn page fetch failed: {e}")
        return None

    soup = BeautifulSoup(resp.text, "html.parser")
    text = soup.get_text(" ", strip=True)

    for pat in [r"([\d,]+)\s+subscriber", r"([\d,]+)\s+follower"]:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            count = m.group(1).replace(",", "")
            try:
                formatted = f"{int(count):,}"
            except ValueError:
                formatted = count
            print(f"  Found subscriber count: {formatted}")
            return formatted

    print("  Could not find subscriber count in page text.")
    return None


def main():
    try:
        editions    = fetch_editions()
        subscribers = fetch_subscriber_count()

        output = {
            "subscriber_count": subscribers or FALLBACK["subscriber_count"],
            "editions":         editions    or FALLBACK["editions"],
            "updated_at":       datetime.now(timezone.utc).isoformat(),
            "newsletter_url":   NEWSLETTER_URL,
        }

        out_path = os.path.abspath(OUTPUT_FILE)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)

        print(f"\nWrote {out_path}")
        print(json.dumps(output, indent=2))

    except Exception as e:
        # Never exit with code 1 — write fallback and succeed
        print(f"Unexpected error: {e}. Writing fallback data.")
        output = {
            **FALLBACK,
            "updated_at":     datetime.now(timezone.utc).isoformat(),
            "newsletter_url": NEWSLETTER_URL,
        }
        out_path = os.path.abspath(OUTPUT_FILE)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        print(f"Wrote fallback to {out_path}")
        sys.exit(0)  # Exit cleanly so the workflow does not fail


if __name__ == "__main__":
    main()
