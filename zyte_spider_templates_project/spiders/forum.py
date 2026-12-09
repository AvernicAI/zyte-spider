"""Forum spider: archives boards, threads and every post of the aoGamers.net forum."""

from __future__ import annotations

import re
from datetime import datetime, timezone

import scrapy

WHITESPACE_RE = re.compile(r"\s+")


def clean_text(parts: list[str]) -> str:
    """Join text fragments from a node tree into readable prose."""
    return WHITESPACE_RE.sub(" ", " ".join(p.strip() for p in parts if p.strip())).strip()


class ForumSpider(scrapy.Spider):
    name = "forum"
    allowed_domains = ["aogamers.net"]
    start_urls = ["https://aogamers.net/forum"]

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
        yield from self.follow_listing(response)

    def follow_listing(self, response):
        """Forum index and board pages share the row markup; the URL says what a row is."""
        seen: set[str] = set()
        for href in response.css(
            "a.forum-row-title::attr(href), a.forum-last-title::attr(href)"
        ).getall():
            if href in seen:
                continue
            seen.add(href)
            if "/forum/board/" in href:
                yield response.follow(href, callback=self.parse_board)
            elif "/forum/threads/" in href:
                yield response.follow(href, callback=self.parse_thread)

    def parse_board(self, response):
        yield from self.follow_listing(response)

    def parse_thread(self, response):
        title = clean_text(response.css("h1 ::text").getall()) or (
            response.css("title::text").get("").split(" - ")[0].strip()
        )
        board = clean_text(response.css('a[href*="/forum/board/"]::text').getall()) or None
        thread_id = response.url.rstrip("/").rsplit("/", 1)[-1]

        posts = []
        for index, post in enumerate(response.css("div.forum-post"), start=1):
            content = post.css(".forum-post-content")
            meta_text = clean_text(post.css(".forum-post-meta > span:first-child ::text").getall())
            posts.append(
                {
                    "post_id": post.attrib.get("id"),
                    "number": index,
                    "author": clean_text(post.css(".forum-post-username::text").getall()) or None,
                    "author_url": post.css(".forum-post-username::attr(href)").get() or None,
                    "posted_at": meta_text or None,
                    "content_text": clean_text(content.css("::text").getall()),
                    "content_html": content.get(),
                }
            )

        yield {
            "spider": self.name,
            "url": response.url,
            "thread_id": thread_id,
            "title": title,
            "board": board,
            "post_count": len(posts),
            "posts": posts,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

        # Later pages of the same thread, when the forum paginates it.
        for href in response.css(f'a[href*="/forum/threads/{thread_id}?page="]::attr(href)').getall():
            yield response.follow(href, callback=self.parse_thread)
