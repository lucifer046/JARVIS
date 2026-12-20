"""Search addresses Jarvis has learned for websites (D331, F498): no site list written by hand.

    host_of("https://www.x.com/home")             -> "x.com"
    learn("x.com", "https://x.com/search?q=claude&src=typed_query", "claude")   -> saved "…?q={q}&src=typed_query"
    search_address("x.com", "anthropic news")     -> "https://x.com/search?q=anthropic+news&src=typed_query"

How a site's search address is learned: the brain may give one it knows (a template with {q}), or Jarvis searches
the site through its own search box once and reads the address the site shows afterwards. When the words are in
that address, the address with {q} in their place is saved, so the next search there is one step. Saved in
~/.jarvis/data/search_patterns.json ({host: template}); a newer one for the same site replaces the old one.
Nothing here decides WHAT to search or where: that is the brain's choice (browser.md, D331).
"""

import json
import re
from urllib.parse import quote, quote_plus, urlsplit

from jarvis.core import paths

QUERY = "{q}"  # where the words go in a template


def _file():
    """~/.jarvis/data/search_patterns.json."""
    return paths.folder("data") / "search_patterns.json"


def _saved() -> dict:
    """Every learned template by host ({} when none are saved or the file is damaged)."""
    try:
        data = json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in data.items() if QUERY in str(v)} if isinstance(data, dict) else {}


def host_of(site: str) -> str:
    """The site's host from an address or a domain ("https://www.X.com/home" -> "x.com"); '' for a bare name
    ("twitter"): a name is the brain's to turn into an address, never Jarvis's guess."""
    site = str(site or "").strip().lower()
    if not site:
        return ""
    host = urlsplit(site if "://" in site else "https://" + site).hostname or ""
    host = host.removeprefix("www.").removeprefix("m.")
    return host if "." in host else ""


def pattern(host: str) -> str:
    """The learned template for this site ('' when none is saved)."""
    return _saved().get(host_of(host), "")


def search_address(host: str, query: str) -> str:
    """The learned search address of this site for these words ('' when none is learned)."""
    template = pattern(host)
    return template.replace(QUERY, quote_plus(query.strip())) if template else ""


def remember(host: str, template: str) -> bool:
    """Save a template (with {q}) for this site. Refused (False) when it has no {q}, isn't a web address, or points
    at another site: a template from the brain can only teach the site it is for."""
    host = host_of(host)
    template = str(template or "").strip()
    if not host or QUERY not in template or not template.lower().startswith(("https://", "http://")):
        return False
    if host_of(template) != host and not host_of(template).endswith("." + host):
        return False
    saved = _saved()
    saved[host] = template
    paths.write_text_atomic(_file(), json.dumps(saved, indent=2, sort_keys=True) + "\n")
    return True


def learn(host: str, url: str, query: str) -> bool:
    """After a search through the site's own box: the address the site shows, with the words replaced by {q}, is
    saved for next time. False when the words aren't in the address (the site keeps its search out of it), or when
    the address isn't a search page: an exact match can jump straight to a page named like the words
    (Wikipedia's /wiki/Hyprland), which would be a wrong address for every other search."""
    query = query.strip()
    if not query:
        return False
    for form in (quote_plus(query), quote(query), query.replace(" ", "%20"), query):
        # the first time the words appear, matched case-blind (sites lower-case them now and then)
        found = re.search(re.escape(form), url, re.IGNORECASE)
        if found and _search_part(url, found.start()):
            return remember(host, url[:found.start()] + QUERY + url[found.end():])
    return False


def _search_part(url: str, at: int) -> bool:
    """Are the words at `at` in the address's query or fragment (?q=…, #search/…), or after a path that says it is a
    search (/search/…, /results/…, /s/…)?"""
    before = url[:at].lower()
    return "?" in before or "#" in before or bool(re.search(r"/(?:search|results?|find|s)/", before))
