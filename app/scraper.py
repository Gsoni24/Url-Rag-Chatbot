"""Scrape the urls.txt pages and store them in ChromaDB.

Run from the project folder:  uv run python app/scraper.py            (uses the cache if it exists)
                               uv run python app/scraper.py --force    (downloads every page again)
"""
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import chromadb
import requests
from bs4 import BeautifulSoup

DATA_DIR = Path("data")
CACHE_FILE = DATA_DIR / "pages.json"
HEADINGS = ("h1", "h2", "h3", "h4")


def page_to_chunks(html, url):
    """Split one page into chunks. Each chunk is one section: a heading plus the text under it."""
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one(".td-content")     # the article; everything around it is nav, banner, footer
    for el in content.select(".text-muted, .section-index, header, script"):
        el.decompose()

    chunks, heading, parts = [], soup.title.get_text(strip=True), []

    def save_chunk():
        if parts:
            chunks.append({"text": heading + "\n" + "\n".join(parts), "heading": heading})

    for el in content.find_all(recursive=False):
        if el.get_text(strip=True) == "Feedback":     # the page footer starts here
            break
        if el.name in HEADINGS:
            save_chunk()                             # a new heading starts a new chunk
            heading, parts = el.get_text(strip=True), []
        elif el.name == "pre" or el.find("pre"):
            parts.append(el.get_text())              # code block: kept exactly as it is on the page
        else:
            parts.append(el.get_text(" ", strip=True))   # paragraphs, lists, tables, notes -> plain text

    save_chunk()                                     # the last section of the page
    return chunks


def scrape_all(force=False):
    """Download every page once and cache the result, so pages we already have are not fetched again."""
    if CACHE_FILE.exists() and not force:
        print("Using cached pages:", CACHE_FILE)
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))

    with open("urls.txt", encoding="utf-8") as f:
        # split("#")[0] drops the #fragment and rstrip("/") the trailing slash, so duplicates collapse
        urls = list(dict.fromkeys(line.strip().split("#")[0].rstrip("/") for line in f if line.strip()))

    robots = RobotFileParser()
    robots_url = f"https://{urlsplit(urls[0]).netloc}/robots.txt"
    robots.parse(requests.get(robots_url, timeout=10).text.splitlines())

    pages = {}
    for url in urls:
        if not robots.can_fetch("*", url):
            print(f"skipped (not allowed by robots.txt): {url}")
            continue
        time.sleep(1)                                 # be polite: one request per second
        response = requests.get(url, headers={"User-Agent": "k8s-docs-rag/1.0"}, timeout=15)
        if response.status_code != 200:
            print(f"failed (HTTP {response.status_code}): {url}")    # the broken URL ends here
            continue
        pages[url] = page_to_chunks(response.text, url)
        print(f"scraped {len(pages[url])} chunks from {url}")

    DATA_DIR.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(pages), encoding="utf-8")
    return pages


def index(pages):
    """Store the chunks in ChromaDB. Old chunks of each page are deleted first, so nothing is duplicated."""
    client = chromadb.PersistentClient(path=str(DATA_DIR / "chroma"))
    collection = client.get_or_create_collection("k8s_docs", metadata={"hnsw:space": "cosine"})
    for url, chunks in pages.items():
        collection.delete(where={"url": url})
        collection.upsert(
            ids=[f"{url}#{i}" for i in range(len(chunks))],
            documents=[chunk["text"] for chunk in chunks],
            metadatas=[{"url": url, "heading": chunk["heading"]} for chunk in chunks],
        )
    print(f"Indexed {collection.count()} chunks in ChromaDB")


if __name__ == "__main__":
    index(scrape_all(force="--force" in sys.argv))
