"""Conservative parsing for the public search and detail pages.

Never load linked scripts, images, trackers, alternate domains or redirects.
"""

import re
import unicodedata
from urllib.parse import urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup

from .config import Problem, public_name

UNEXPECTED = "AudioBookBay returned an unfamiliar page. Search stopped. Check the domain and page in your browser."
CHALLENGE = re.compile(
    r"captcha|cf-chl-|challenge-platform|just a moment\b|checking your browser|verify (?:you are|that you are) human|access denied|too many requests|you have been blocked|enable javascript and cookies",
    re.I,
)
HASH = re.compile(r"^[0-9a-fA-F]{40}$")


def clean(text):
    return " ".join(str(text).split())


def soup_for(html):
    if CHALLENGE.search(html):
        raise Problem(
            "AudioBookBay displayed a block or challenge. Search stopped without retries. Check the site manually later.",
            code="source_challenge",
        )
    return BeautifulSoup(html, "html.parser")


def tokens(text):
    simple = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(r"[^\W_]+", "".join(c for c in simple if not unicodedata.combining(c)))


def assess(book, result):
    title = " ".join(tokens(book["title"]))
    author = tokens(book["author"])
    found = tokens(result)
    has_title = bool(title) and f" {title} " in f" {' '.join(found)} "
    has_author = bool(author) and set(author).issubset(set(found))
    if not has_title:
        return False, "Title differs. Check the work and edition."
    if not has_author:
        return False, "Title only. Verify the author and edition."
    return True, "Title and author match"


def query_url(base, book):
    query = clean(book["title"]).lower()
    if not query:
        raise Problem("A search title was empty. Search stopped.")
    return base + "/?" + urlencode({"s": query})


def metadata(text):
    patterns = {
        "narrator": r"(?:narrat(?:ed by|or)|read by)\s*:?\s*([^\n|]{2,90})",
        "language": r"language\s*:\s*([^\n|]{2,45})",
        "format": r"(?:format|file type)\s*:\s*([a-z0-9+.]{2,12})\b",
        "size": r"(?:file |total )?size\s*:\s*([\d.,]+\s*[kmgt]i?b)s?",
        "year": r"(?:release date|year|published|released)\s*:?\s*[^\n]{0,27}?\b((?:19|20)\d\d)\b",
        "duration": r"(?:length|duration|running time)\s*:\s*(\d{1,3}:\d\d(?::\d\d)?|[0-9]{1,4}(?:[.,]\d+)? *(?:h(?:ours?|rs?)?|minutes?|mins?|m|seconds?|sec|s)\b(?: *(?:and *)?\d{1,3} *(?:minutes?|mins?|m|seconds?|secs?|s)\b){0,2})",
    }
    values = {}
    for field, pat in patterns.items():
        hit = re.search(pat, text, re.I)
        if hit:
            val = re.split(
                r"\s*(?:Keywords|Format|Category|Bitrate|Written by|Language|Narrated by|Length|Duration|File Size)\s*:",
                hit[1],
                flags=re.I,
            )[0]
            values[field] = clean(val)[:90]
    return values


def page_text(node):
    for br in node.select("br"):
        br.replace_with("\n")
    for p in node.select("p, tr, .postInfo, .postContent"):
        p.insert_after("\n")
    return node.get_text(" ", strip=False)


def results(html, base, book):
    soup = soup_for(html)
    found = {}
    for post in soup.select(".post, article"):
        anchor = post.select_one(
            ".postTitle a[href], h2.entry-title a[href], h2 a[rel=bookmark][href]"
        )
        if not anchor:
            continue
        title = clean(anchor.get_text(" ", strip=True))[:500]
        try:
            url = urljoin(base + "/", anchor["href"])
            parts = urlsplit(url)
        except ValueError:
            raise Problem(UNEXPECTED, code="source_format") from None
        if (
            parts.scheme != "https"
            or parts.netloc.lower() != urlsplit(base).netloc
            or not re.fullmatch(
                r"/(?:abss|asbs|audio-books|audiobooks|abs|books|ab|audiobook)/[^/\\?#\s]+/?",
                parts.path,
                re.I,
            )
            or parts.query
            or parts.fragment
            or not title
        ):
            raise Problem(
                "AudioBookBay returned an unfamiliar detail link. Search stopped without opening it. Verify the domain.",
                code="source_format",
            )
        found[url] = {"name": title, "url": url, **metadata(page_text(post))}
    if not found:
        message = clean(soup.get_text(" ", strip=True))
        if not soup.select_one(".postTitle a, article h2 a") and re.search(
            r"\b(?:no (?:search )?results (?:were )?found|no posts found|nothing found|sorry,? (?:but )?(?:you are looking|nothing matched)|no (?:audiobooks|books) found)\b",
            message,
            re.I,
        ):
            return []
        raise Problem(UNEXPECTED, code="source_format")
    wanted = set(tokens(book["title"]))

    def ranking(hit):
        words = set(tokens(hit["name"]))
        return (
            assess(book, hit["name"])[0],
            len(wanted & words),
            hit.get("format", "").upper() == "M4B",
        )

    relevant = [item for item in found.values() if wanted & set(tokens(item["name"]))]
    if not relevant:
        raise Problem(
            "No result shared a word with the requested title. Search stopped in case the site returned its home page.",
            code="unexpected_result",
        )
    return sorted(relevant, key=ranking, reverse=True)


def safe_tracker(value):
    try:
        u = urlsplit(value)
        return (
            len(value) < 300
            and u.scheme in ("http", "https", "udp")
            and public_name(u.hostname)
            and u.username is None
            and not u.query
            and not u.fragment
            and u.port != 0
            and u.path in ("", "/", "/announce", "/announce/")
            and not re.search(r"[\s\\]", value)
        )
    except (ValueError, TypeError):
        return False


def detail(html):
    soup = soup_for(html)
    heading = soup.select_one(
        ".postTitle h1, h1[itemprop=name], h1.entry-title, .postTitle h2, .postTitle, h1"
    )
    values = set()
    trackers = []
    has_label = False
    for td in soup.select("td, th"):
        label = clean(td.get_text(" ")).rstrip(":").lower().replace(" ", "")
        if label not in ("infohash", "tracker", "trackers"):
            continue
        cell = td.find_next_sibling("td")
        if label == "infohash":
            has_label = True
            values.add(clean(cell.get_text("")) if cell else "")
        elif cell:
            for tr in cell.get_text(" ", strip=True).split():
                if safe_tracker(tr) and tr not in trackers and len(trackers) < 12:
                    trackers.append(tr)
    if not has_label:
        match = re.search(r"\binfo\s*hash\s*:\s*([^\s]+)", soup.get_text(" ", strip=True), re.I)
        if match:
            values.add(match[1])
            has_label = True
    if not has_label or not heading:
        raise Problem(UNEXPECTED, code="source_format")
    digest = next(iter(values)).lower() if len(values) == 1 else ""
    if not HASH.fullmatch(digest) or digest == "0" * 40:
        digest = ""
    name = clean(heading.get_text(" ", strip=True))[:500]
    if not name:
        raise Problem(UNEXPECTED, code="source_format")
    return {
        "name": name,
        "hash": digest,
        "trackers": trackers,
        **metadata(page_text(soup.select_one(".post") or soup)),
    }


def magnet(item):
    digest = item["hash"]
    if not HASH.fullmatch(digest) or digest == "0" * 40:
        raise Problem("A valid info hash is required.", code="invalid_hash")
    fields = [("dn", item["name"])] + [("tr", tr) for tr in item["trackers"] if safe_tracker(tr)]
    return "magnet:?xt=urn:btih:" + digest + "&" + urlencode(fields)
