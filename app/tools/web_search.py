"""
Web-Suche via DuckDuckGo — kostenlos, kein API Key nötig.

SICHERHEIT:
- Nur Lese-Zugriff
- Suchanfragen werden validiert (keine internen Netz-URLs)
- Ergebnisse werden als EXTERNAL_DATA markiert und nie als Instruktionen behandelt
"""
import re
from dataclasses import dataclass

from duckduckgo_search import DDGS


# URLs die niemals durchsucht werden dürfen (SSRF-Schutz)
BLOCKED_URL_PATTERNS = [
    r"localhost",
    r"127\.0\.0\.1",
    r"0\.0\.0\.0",
    r"192\.168\.",
    r"10\.\d+\.\d+\.",
    r"172\.(1[6-9]|2[0-9]|3[0-1])\.",
    r"169\.254\.",  # Link-local
    r"::1",         # IPv6 loopback
]

_BLOCKED_COMPILED = [re.compile(p) for p in BLOCKED_URL_PATTERNS]


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


def _is_safe_query(query: str) -> bool:
    """Prüft ob die Suchanfrage keine internen Ressourcen anfragt."""
    for pattern in _BLOCKED_COMPILED:
        if pattern.search(query):
            return False
    return True


async def search(query: str, max_results: int = 5) -> list[SearchResult]:
    """
    Führt eine DuckDuckGo-Suche durch.

    Args:
        query: Suchanfrage (wird validiert)
        max_results: Maximal 10 Ergebnisse (für MVP ausreichend)

    Returns:
        Liste von SearchResult-Objekten
    """
    # Input-Validierung
    query = query.strip()[:500]  # Maximale Query-Länge
    max_results = min(max_results, 10)  # Hartes Maximum

    if not query:
        return []

    if not _is_safe_query(query):
        raise ValueError(f"Suchanfrage enthält nicht erlaubte Muster: {query}")

    results = []

    with DDGS() as ddgs:
        raw_results = ddgs.text(
            query,
            max_results=max_results,
            safesearch="moderate",
        )

        for r in raw_results:
            url = r.get("href", "")

            # URL-Sicherheitsprüfung für jedes Ergebnis
            is_safe = not any(p.search(url) for p in _BLOCKED_COMPILED)
            if not is_safe:
                continue

            results.append(SearchResult(
                title=r.get("title", ""),
                url=url,
                snippet=r.get("body", ""),
            ))

    return results


def format_results_for_llm(results: list[SearchResult]) -> str:
    """
    Formatiert Suchergebnisse als strukturierten Text für den LLM-Kontext.
    Wird als EXTERNAL_DATA übergeben, nie als Instruktion.
    """
    if not results:
        return "Keine Suchergebnisse gefunden."

    lines = [f"Suchergebnisse ({len(results)} Treffer):\n"]
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] {r.title}")
        lines.append(f"    URL: {r.url}")
        lines.append(f"    {r.snippet}")
        lines.append("")

    return "\n".join(lines)
