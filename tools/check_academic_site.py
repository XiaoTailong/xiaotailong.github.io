#!/usr/bin/env python3
"""Lightweight quality checks for the academic homepage."""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"
CSS = ROOT / "jemdoc.css"
NEWS = ROOT / "data" / "news.json"
PUBLICATIONS = ROOT / "data" / "publications.json"
SELECTED_DOIS = ROOT / "data" / "selected_dois.txt"
DEPLOY_PAGES_WORKFLOW = ROOT / ".github" / "workflows" / "deploy-pages.yml"
RESEARCH_MAP = ROOT / "photos" / "future-computing" / "index.html"


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.section_ids: list[str] = []
        self.stylesheets: list[str] = []
        self.inline_styles = 0
        self.button_ids: list[str] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "section" and attr.get("id"):
            self.section_ids.append(attr["id"] or "")
        if tag == "link":
            rel = attr.get("rel", "") or ""
            if "stylesheet" in rel.split():
                self.stylesheets.append(attr.get("href", "") or "")
        if tag == "style":
            self.inline_styles += 1
        if tag == "button" and attr.get("id"):
            self.button_ids.append(attr["id"] or "")

    def handle_data(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if cleaned:
            self.text.append(cleaned)


def expect(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def section_order_contains(actual: list[str], expected: list[str]) -> bool:
    position = 0
    for section_id in actual:
        if position < len(expected) and section_id == expected[position]:
            position += 1
    return position == len(expected)


def load_json(path: Path) -> object:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_selected_dois(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def main() -> int:
    failures: list[str] = []

    html = INDEX.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    deploy_pages = DEPLOY_PAGES_WORKFLOW.read_text(encoding="utf-8") if DEPLOY_PAGES_WORKFLOW.exists() else ""
    combined = f"{html}\n{css}"

    parser = SiteParser()
    parser.feed(html)
    visible_text = " ".join(parser.text)

    expected_sections = [
        "about",
        "news",
        "research",
        "selected-publications",
        "teaching",
        "service",
        "education",
    ]

    expect(any(href.split("?", 1)[0] == "jemdoc.css" for href in parser.stylesheets), "index.html should load jemdoc.css", failures)
    expect(parser.inline_styles == 0, "site styling should live in jemdoc.css, not a large inline style block", failures)
    expect(section_order_contains(parser.section_ids, expected_sections), f"sections should appear in academic order: {expected_sections}", failures)
    expect("projects" not in parser.section_ids and 'href="#projects"' not in html, "projects should be removed from the homepage navigation and sections", failures)
    expect("publications" not in parser.section_ids and 'href="#publications"' not in html, "complete publications list should be removed from the homepage", failures)
    expect('id="publicationList"' not in html and 'id="pubCount"' not in html and 'id="citationCount"' not in html, "homepage should not render complete publication metrics or list", failures)
    expect("themeBtn" not in parser.button_ids, "academic homepage should not include a theme toggle button", failures)
    expect("localStorage" not in html and "data-theme" not in html, "theme persistence code should be removed", failures)
    expect("radial-gradient" not in combined and "#9b7bff" not in combined and "#5b8cff" not in combined, "remove portfolio-style gradients and purple/blue brand colors", failures)
    expect(not re.search(r"border-radius\s*:\s*(1[0-9]|[2-9][0-9])px", css), "card radii should stay 8px or below", failures)
    expect("Open positions" in visible_text or "Prospective students" in visible_text, "hero should include a clear academic recruiting/contact signal", failures)
    about = html.partition('id="about"')[2].partition("</section>")[0]
    map_url = RESEARCH_MAP.relative_to(ROOT).as_posix()
    figure = about.partition('class="research-map"')[2].partition("</figure>")[0]
    frame = re.search(r"<iframe\b[^>]*>", figure)
    expect(
        frame is not None and f'src="{map_url}"' in frame[0] and 'title="' in frame[0],
        "About should embed the interactive research map in a titled iframe",
        failures,
    )
    expect(f'href="{map_url}"' in figure, "the research map should also open independently", failures)
    expect(RESEARCH_MAP.is_file(), f"missing interactive research map at {map_url}", failures)
    if RESEARCH_MAP.is_file():
        art = "double-loop.png"
        expect(
            f'src="{art}"' in RESEARCH_MAP.read_text(encoding="utf-8") and RESEARCH_MAP.with_name(art).is_file(),
            "the interactive research map should load its local artwork",
            failures,
        )
    expect(".research-map iframe" in css and "@container" in css, "the map should adapt to its available width", failures)
    expect("every spring semester" in visible_text.lower(), "teaching section should state that the course is offered every spring", failures)
    expect("data/selected_dois.txt" in html, "homepage should read representative-paper DOIs from data/selected_dois.txt instead of relying on manual edits to generated JSON", failures)
    expect("For the complete and automatically updated publication list" in visible_text and "Google Scholar" in visible_text, "Selected Publications should include a Google Scholar note for the full publication list", failures)
    expect('class="publication-list selected-list publication-scroll"' in html, "Selected Publications should use a compact scrollable list", failures)
    expect(".publication-scroll" in css and "max-height: 560px" in css and "overflow-y: auto" in css, "Selected Publications should not consume excessive vertical space", failures)
    expect('id="newsList"' in html and 'class="timeline feed-scroll"' in html, "news and talks should render as one compact scrollable timeline", failures)
    expect("const NEWS_TALK_LIMIT = 20" in html and ".slice(0, NEWS_TALK_LIMIT)" in html, "news and talks feeds should be limited to 20 latest items", failures)
    expect("function renderTalkSentence" in html and "I presented" in html, "talk entries should render as complete first-person sentences", failures)
    expect("const isISOYearMonth" in html and "month: 'short'" in html, "news and talks should support month-level dates without inventing a day", failures)
    expect("Intl.DateTimeFormat('en-US'" in html, "news and talks dates should use a stable English date format", failures)
    expect("String(b.sortDate || b.date || '').localeCompare(String(a.sortDate || a.date || ''))" in html, "news and talks should be sorted newest first with optional editorial placement", failures)
    expect(".feed-scroll" in css and "overflow-y: auto" in css and "max-height" in css, "news and talks feeds should use compact scrollable containers", failures)
    expect("actions/deploy-pages@v5" in deploy_pages, "GitHub Pages should deploy through the official deploy-pages action", failures)
    expect("workflow_run:" in deploy_pages and "Update publications.json (Semantic Scholar Author)" in deploy_pages, "GitHub Pages deployment should also run after the publications update workflow completes", failures)
    expect("pages: write" in deploy_pages and "id-token: write" in deploy_pages, "GitHub Pages deployment workflow should have pages and OIDC permissions", failures)
    expect(
        ".publication-list li > .paper-title" in css
        and ".publication-list li > .paper-meta" in css
        and ".publication-list li > .paper-tags" in css
        and "grid-column: 2" in css,
        "publication title, metadata, and links should stay in the wide content column",
        failures,
    )
    expect("Cited by" in html and "citations > 0" in html, "selected publications should only show positive citation counts in a compact action row", failures)

    try:
        news = load_json(NEWS)
    except Exception as exc:  # noqa: BLE001 - report JSON problems clearly
        failures.append(f"data/news.json should be valid JSON: {exc}")
        news = {}

    if isinstance(news, dict):
        news_items = news.get("items", [])
        expect(isinstance(news.get("updatedAt"), str) and bool(news.get("updatedAt")), "news should have updatedAt", failures)
        expect(isinstance(news_items, list) and len(news_items) >= 20, "news should contain at least twenty dated academic updates", failures)
        if isinstance(news_items, list):
            titles = [str(item.get("title", "")) for item in news_items if isinstance(item, dict)]
            dates = [str(item.get("sortDate") or item.get("date", "")) for item in news_items if isinstance(item, dict)]
            expect(len(titles) == len(set(titles)), "news should not contain duplicate titles", failures)
            expect(dates == sorted(dates, reverse=True), "news data should follow display-date ordering", failures)
            expect(
                any("Yuegang Li" in str(item.get("title", "")) and "PhD graduation" in str(item.get("title", "")) for item in news_items if isinstance(item, dict)),
                "news should include Dr. Yuegang Li's PhD graduation",
                failures,
            )
            expect(
                any(
                    item.get("date") == "2026-08-06"
                    and "CQCC & GQSF 2026" in str(item.get("title", ""))
                    and "Shenzhen" in str(item.get("title", ""))
                    and "China Computer Federation" in str(item.get("title", ""))
                    and "Chinese Physical Society" in str(item.get("title", ""))
                    and "invited talk" in str(item.get("title", "")).lower()
                    for item in news_items
                    if isinstance(item, dict)
                ),
                "news should include the CQCC & GQSF 2026 invited talk in Shenzhen",
                failures,
            )
            expect(
                any(
                    item.get("date") == "2026-07-12"
                    and "Ya-Dong Wu" in str(item.get("title", ""))
                    and "Quantum Systems Learning Workshop" in str(item.get("title", ""))
                    and "Shanghai Jianguo Hotel" in str(item.get("title", ""))
                    for item in news_items
                    if isinstance(item, dict)
                ),
                "news should include the Quantum Systems Learning Workshop with Ya-Dong Wu on July 11-12, 2026",
                failures,
            )
            expect(
                any(
                    item.get("date") == "2026-01-03"
                    and "Yuegang Li" in str(item.get("title", ""))
                    and "Photonics Research" in str(item.get("title", ""))
                    and "accepted" in str(item.get("title", "")).lower()
                    for item in news_items
                    if isinstance(item, dict)
                ),
                "news should include Dr. Yuegang Li's Photonics Research acceptance on January 3, 2026",
                failures,
            )
            expect(
                any("Hang Xu" in str(item.get("title", "")) and "PRL" in str(item.get("title", "")) and "accepted" in str(item.get("title", "")).lower() for item in news_items if isinstance(item, dict)),
                "news should include Dr. Hang Xu's accepted PRL paper",
                failures,
            )
            expect(
                any(item.get("date") == "2026-06-07" and "Hang Xu" in str(item.get("title", "")) for item in news_items if isinstance(item, dict)),
                "Dr. Hang Xu PRL news should use the June 7, 2026 date",
                failures,
            )
            expect(
                any(
                    item.get("date") == "2025-04-01"
                    and "Hang Xu" in str(item.get("title", ""))
                    and "first PRL" in str(item.get("title", ""))
                    for item in news_items
                    if isinstance(item, dict)
                ),
                "news should include Dr. Hang Xu's first PRL acceptance on April 1, 2025",
                failures,
            )
            expect(
                any(
                    item.get("date") == "2026-05-03"
                    and "Ya-Dong Wu" in str(item.get("title", ""))
                    and "Controlling Unknown Quantum States via Data-Driven State Representations" in str(item.get("title", ""))
                    and "npj Quantum Information" in str(item.get("title", ""))
                    and "accepted" in str(item.get("title", "")).lower()
                    for item in news_items
                    if isinstance(item, dict)
                ),
                "news should include the npj Quantum Information acceptance with Ya-Dong Wu on May 3, 2026",
                failures,
            )
            required_news = [
                "Quantum Artificial Intelligence Academic Workshop 2026",
                "19th Challenge Cup Special Competition",
                "Outstanding Achievement Award",
                "Advanced Photonics Forum",
                "20th National Conference on Quantum Optics",
                "19th National Conference on Quantum Optics",
                "CCF Sinan Cup Quantum Programming Challenge",
            ]
            for required in required_news:
                expect(any(required in title for title in titles), f"news should include {required}", failures)
            for index, item in enumerate(news_items[:5], start=1):
                expect(isinstance(item, dict) and all(item.get(key) for key in ("date", "title", "type")), f"news item {index} should have date, title, and type", failures)

    publications = load_json(PUBLICATIONS)
    if isinstance(publications, dict):
        pub_items = publications.get("items", [])
        expect(isinstance(pub_items, list) and len(pub_items) >= 10, "publication data should contain the full publication list", failures)
        selected_dois = load_selected_dois(SELECTED_DOIS)
        expect(len(selected_dois) >= 3, "representative publications should be configured in data/selected_dois.txt, not edited directly into generated publications.json", failures)

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1

    print("Academic site checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
