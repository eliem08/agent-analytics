"""Access-log parsing and AI-agent classification."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field

__all__ = ["AGENTS", "Hit", "parse_line", "classify", "analyze"]

# (substring in UA, display name, operator, intent)
AGENTS = [
    ("GPTBot", "GPTBot", "OpenAI", "training"),
    ("OAI-SearchBot", "OAI-SearchBot", "OpenAI", "search"),
    ("ChatGPT-User", "ChatGPT-User", "OpenAI", "user"),
    ("ClaudeBot", "ClaudeBot", "Anthropic", "training"),
    ("Claude-SearchBot", "Claude-SearchBot", "Anthropic", "search"),
    ("Claude-User", "Claude-User", "Anthropic", "user"),
    ("anthropic-ai", "anthropic-ai", "Anthropic", "training"),
    ("PerplexityBot", "PerplexityBot", "Perplexity", "search"),
    ("Perplexity-User", "Perplexity-User", "Perplexity", "user"),
    ("Google-Extended", "Google-Extended", "Google", "training"),
    ("GoogleOther", "GoogleOther", "Google", "training"),
    ("Gemini", "Gemini", "Google", "user"),
    ("Applebot-Extended", "Applebot-Extended", "Apple", "training"),
    ("Meta-ExternalAgent", "Meta-ExternalAgent", "Meta", "training"),
    ("Meta-ExternalFetcher", "Meta-ExternalFetcher", "Meta", "user"),
    ("Amazonbot", "Amazonbot", "Amazon", "search"),
    ("Bytespider", "Bytespider", "ByteDance", "training"),
    ("CCBot", "CCBot", "Common Crawl", "training"),
    ("cohere-ai", "cohere-ai", "Cohere", "training"),
    ("MistralAI-User", "MistralAI-User", "Mistral", "user"),
    ("YouBot", "YouBot", "You.com", "search"),
    ("DuckAssistBot", "DuckAssistBot", "DuckDuckGo", "search"),
    ("Diffbot", "Diffbot", "Diffbot", "training"),
    ("FirecrawlAgent", "FirecrawlAgent", "Firecrawl", "user"),
    ("bingbot", "bingbot", "Microsoft", "search"),
    # first match wins: these come after the longer names they are prefixes of (Applebot-Extended, cohere-ai)
    ("Applebot", "Applebot", "Apple", "search"),
    ("cohere-training-data-crawler", "cohere-training-data-crawler", "Cohere", "training"),
    ("Ai2Bot-Dolma", "Ai2Bot-Dolma", "Allen AI", "training"),
    ("AI2Bot", "AI2Bot", "Allen AI", "training"),
    ("Google-CloudVertexBot", "Google-CloudVertexBot", "Google", "user"),
    ("YandexAdditional", "YandexAdditional", "Yandex", "training"),
    ("PetalBot", "PetalBot", "Huawei", "search"),
    ("PanguBot", "PanguBot", "Huawei", "training"),
    ("Timpibot", "Timpibot", "Timpi", "training"),
    ("ImagesiftBot", "ImagesiftBot", "ImageSift", "training"),
    ("omgili", "omgili", "Webz.io", "training"),
    ("Kangaroo Bot", "Kangaroo Bot", "Kangaroo LLM", "training"),
    ("iaskspider", "iaskspider", "iAsk.ai", "search"),
]

GENERIC_AUTOMATION = re.compile(
    r"bot|crawl|spider|agent|headless|python-requests|httpx|curl|wget|playwright|puppeteer", re.I
)

LOG_RE = re.compile(
    r'(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] "(?P<method>\S+) (?P<path>\S+)[^"]*" '
    r'(?P<status>\d{3}) (?P<bytes>\d+|-)(?: "(?P<ref>[^"]*)" "(?P<ua>[^"]*)")?'
)

SPECIAL_PATHS = {
    "/robots.txt": "robots.txt",
    "/llms.txt": "llms.txt",
    "/llms-full.txt": "llms.txt",
    "/sitemap.xml": "sitemap",
}


@dataclass
class Hit:
    ip: str
    time: str
    method: str
    path: str
    status: int
    bytes: int
    ua: str


def _first(d: dict, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None


def _from_json(d: dict) -> Hit | None:
    """One JSON log record: Cloudflare Logpush (http_requests), a Vercel log drain, or generic field names."""
    proxy = d.get("proxy") if isinstance(d.get("proxy"), dict) else None
    if proxy is not None:  # Vercel: the request is under "proxy"; userAgent is a list of strings
        ua = proxy.get("userAgent")
        ua = " ".join(ua) if isinstance(ua, list) else ua
        src = {
            "ip": proxy.get("clientIp"),
            "ua": ua,
            "path": proxy.get("path"),
            "method": proxy.get("method"),
            "status": proxy.get("statusCode") or d.get("statusCode"),
            "bytes": None,
            "time": proxy.get("timestamp") or d.get("timestamp"),
        }
    else:
        src = {
            "ip": _first(d, "ClientIP", "ip", "client_ip", "remote_addr", "clientIp"),
            "ua": _first(d, "ClientRequestUserAgent", "user_agent", "http_user_agent", "userAgent", "ua"),
            "path": _first(d, "ClientRequestPath", "ClientRequestURI", "path", "request_uri", "uri", "url"),
            "method": _first(d, "ClientRequestMethod", "method", "request_method"),
            "status": _first(d, "EdgeResponseStatus", "status", "status_code", "statusCode"),
            "bytes": _first(d, "EdgeResponseBytes", "bytes", "body_bytes_sent", "size", "response_bytes"),
            "time": _first(d, "EdgeStartTimestamp", "time", "timestamp", "@timestamp", "time_local"),
        }
    if not src["path"] or src["status"] in (None, ""):
        return None
    try:
        status = int(src["status"])
        size = int(src["bytes"] or 0)
    except (TypeError, ValueError):
        return None
    path = str(src["path"])
    if path.startswith(("http://", "https://")):  # a full URL: keep the path part
        path = "/" + path.split("://", 1)[1].partition("/")[2]
    return Hit(
        str(src["ip"] or "?"),
        str(src["time"] or ""),
        str(src["method"] or "GET"),
        path,
        status,
        size,
        str(src["ua"] or ""),
    )


def parse_line(line: str) -> Hit | None:
    if line.lstrip().startswith("{"):
        try:
            d = json.loads(line)
        except ValueError:
            return None
        return _from_json(d) if isinstance(d, dict) else None
    m = LOG_RE.match(line)
    if not m:
        return None
    b = m.group("bytes")
    return Hit(m["ip"], m["time"], m["method"], m["path"], int(m["status"]), 0 if b == "-" else int(b), m["ua"] or "")


def classify(ua: str) -> tuple[str, str, str] | None:
    """Return (name, operator, intent) for an AI agent UA, ('unknown-automation', '?', '?') for generic bots, else None."""
    low = ua.lower()
    for needle, name, op, intent in AGENTS:
        if needle.lower() in low:
            return name, op, intent
    if GENERIC_AUTOMATION.search(ua):
        return "unknown-automation", "?", "?"
    return None


@dataclass
class AgentStats:
    name: str
    operator: str
    intent: str
    hits: int = 0
    bytes: int = 0
    paths: Counter = field(default_factory=Counter)
    statuses: Counter = field(default_factory=Counter)
    errors: Counter = field(default_factory=Counter)
    special: Counter = field(default_factory=Counter)
    first_seen: str = ""
    last_seen: str = ""

    def to_dict(self, top=10):
        return {
            "name": self.name,
            "operator": self.operator,
            "intent": self.intent,
            "hits": self.hits,
            "bytes": self.bytes,
            "top_paths": self.paths.most_common(top),
            "statuses": dict(self.statuses),
            "error_paths": self.errors.most_common(top),
            "special_files": dict(self.special),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


def analyze(lines) -> dict:
    total = human = unparsed = 0
    agents: dict[str, AgentStats] = {}
    by_intent: Counter = Counter()
    claims: dict[str, set] = {}  # ip -> named agents it claimed to be
    for line in lines:
        hit = parse_line(line.rstrip("\n"))
        if not hit:
            unparsed += 1
            continue
        total += 1
        c = classify(hit.ua)
        if not c:
            human += 1
            continue
        name, op, intent = c
        if name != "unknown-automation":
            claims.setdefault(hit.ip, set()).add(name)
        st = agents.get(name) or agents.setdefault(name, AgentStats(name, op, intent, first_seen=hit.time))
        st.hits += 1
        st.bytes += hit.bytes
        path = hit.path.split("?")[0]
        st.paths[path] += 1
        st.statuses[hit.status] += 1
        if hit.status >= 400:
            st.errors[path] += 1
        if path in SPECIAL_PATHS:
            st.special[SPECIAL_PATHS[path]] += 1
        st.last_seen = hit.time
        by_intent[intent] += 1
    agent_hits = sum(a.hits for a in agents.values())
    return {
        "total_hits": total,
        "human_hits": human,
        "agent_hits": agent_hits,
        "agent_share": agent_hits / total if total else 0.0,
        "unparsed_lines": unparsed,
        "by_intent": dict(by_intent),
        "agents": sorted((a.to_dict() for a in agents.values()), key=lambda d: -d["hits"]),
        # user agents are self-declared; one IP wearing several vendors' bot names is almost certainly spoofing
        "spoof_suspects": {ip: sorted(names) for ip, names in sorted(claims.items()) if len(names) > 1},
    }
