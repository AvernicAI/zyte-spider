"""Profile spider: archives every public player profile of the aoGamers.net DevHub."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import scrapy

WHITESPACE_RE = re.compile(r"\s+")
PROFILE_PATH_RE = re.compile(r"^/players/[^/]+/?$")

JOINED_RE = re.compile(r"Joined\s+([A-Za-z]+\s+\d{1,2},\s*\d{4})")
VIEWS_RE = re.compile(r"([\d,]+)\s+views")
FOLLOWERS_RE = re.compile(r"Followers\s+([\d,]+)")
FOLLOWING_RE = re.compile(r"following\s+([\d,]+)")
DOWNLOADS_RE = re.compile(r"Downloads\s+([\d,]+)")


def clean_text(parts: list[str]) -> str:
    return WHITESPACE_RE.sub(" ", " ".join(p.strip() for p in parts if p.strip())).strip()


def first_match(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None


class ProfileSpider(scrapy.Spider):
    name = "profile"
    allowed_domains = ["aogamers.net"]
    start_urls = ["https://aogamers.net/players"]

    custom_settings = {
        "USER_AGENT": "NativeArchive/0.1 (+https://aogamers.net) Scrapy",
        # Plain HTTP spider: do not route requests through Zyte API, which
        # needs a key that is not available for every Scrapy Cloud project.
        "ZYTE_API_ENABLED": False,
        "ROBOTSTXT_OBEY": True,
        "DOWNLOAD_DELAY": 0.5,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 2,
        "AUTOTHROTTLE_ENABLED": True,
    }

    def parse(self, response):
        seen: set[str] = set()
        for href in response.css('a[href*="/players/"]::attr(href)').getall():
            path = urlparse(href).path
            if href in seen or not PROFILE_PATH_RE.match(path):
                continue
            seen.add(href)
            yield response.follow(href, callback=self.parse_profile)

    def parse_profile(self, response):
        hero_text = clean_text(response.css(".profile-hero ::text").getall())
        page_text = clean_text(response.css("main ::text").getall())
        # Badges are unclassed spans that follow the h1 in the profile header.
        badges = [
            clean_text([badge])
            for badge in response.css(".profile-hero h1 ~ span ::text").getall()
        ]
        yield {
            "spider": self.name,
            "url": response.url,
            "username": clean_text(response.css("h1 ::text").getall()) or None,
            "avatar": response.css(".profile-hero img::attr(src)").get()
            or response.css(".profile-hero-avatar img::attr(src)").get(),
            "badges": [b for b in badges if b],
            "joined": first_match(JOINED_RE, page_text),
            "views": first_match(VIEWS_RE, page_text),
            "followers": first_match(FOLLOWERS_RE, page_text),
            "following": first_match(FOLLOWING_RE, page_text),
            "downloads": first_match(DOWNLOADS_RE, page_text),
            "hero_text": hero_text,
            "page_text": page_text,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
