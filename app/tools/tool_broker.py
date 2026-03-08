"""
ToolBroker: Einzige Schicht, die externe Tools technisch kennt und ausführt.

Das LLM hat KEINEN direkten Zugriff auf Tools.
Ablauf:
1. LLM schlägt Tool vor (als strukturierten Output)
2. PolicyEngine entscheidet ob erlaubt
3. ToolBroker führt aus (nur wenn genehmigt)
4. Ergebnis wird als EXTERNAL_DATA zurückgegeben

Alle Tool-Aufrufe werden geloggt.
"""
from dataclasses import dataclass
from enum import Enum

from app.tools.web_search import search, format_results_for_llm
from app.tools.file_parser import parse_file, ParsedFile
from app.security.policy_engine import check_tool_call, check_tool_call_count, PolicyDecision


class ToolName(str, Enum):
    WEB_SEARCH = "web_search"
    FILE_PARSE = "file_parse"


@dataclass
class ToolResult:
    tool_name: str
    success: bool
    data: str          # Formatierter Text für LLM-Kontext
    error: str | None
    was_blocked: bool
    block_reason: str | None


async def execute_tool(
    intent: str,
    tool_name: str,
    params: dict,
    call_count: int = 0,
    file_bytes: bytes | None = None,
    file_name: str | None = None,
) -> ToolResult:
    """
    Führt einen Tool-Aufruf sicher aus.

    Prüft zuerst:
    1. Tool-Call-Count-Limit
    2. PolicyEngine (Whitelist)
    Dann erst: Ausführung

    Args:
        intent: Aktueller Task-Intent
        tool_name: Name des angeforderten Tools
        params: Tool-Parameter (vom LLM vorgeschlagen)
        call_count: Wieviele Tools wurden bereits in diesem Task aufgerufen
        file_bytes: Optional: Datei-Bytes für file_parse
        file_name: Optional: Dateiname für file_parse
    """
    # 1. Call-Count prüfen
    count_decision = check_tool_call_count(call_count)
    if not count_decision.allowed:
        return ToolResult(
            tool_name=tool_name,
            success=False,
            data="",
            error=count_decision.reason,
            was_blocked=True,
            block_reason=count_decision.reason,
        )

    # 2. PolicyEngine prüfen
    policy = check_tool_call(intent, tool_name, params)
    if not policy.allowed:
        return ToolResult(
            tool_name=tool_name,
            success=False,
            data="",
            error=policy.reason,
            was_blocked=True,
            block_reason=policy.reason,
        )

    # 3. Tool ausführen
    try:
        if tool_name == ToolName.WEB_SEARCH:
            return await _run_web_search(params)
        elif tool_name == ToolName.FILE_PARSE:
            return await _run_file_parse(file_bytes, file_name)
        else:
            return ToolResult(
                tool_name=tool_name,
                success=False,
                data="",
                error=f"Unbekanntes Tool: {tool_name}",
                was_blocked=False,
                block_reason=None,
            )
    except Exception as e:
        return ToolResult(
            tool_name=tool_name,
            success=False,
            data="",
            error=str(e),
            was_blocked=False,
            block_reason=None,
        )


async def _run_web_search(params: dict) -> ToolResult:
    query = params.get("query", "")
    max_results = int(params.get("max_results", 5))

    results = await search(query, max_results=max_results)
    formatted = format_results_for_llm(results)

    return ToolResult(
        tool_name=ToolName.WEB_SEARCH,
        success=True,
        data=formatted,
        error=None,
        was_blocked=False,
        block_reason=None,
    )


async def _run_file_parse(file_bytes: bytes | None, file_name: str | None) -> ToolResult:
    if not file_bytes or not file_name:
        return ToolResult(
            tool_name=ToolName.FILE_PARSE,
            success=False,
            data="",
            error="Keine Datei vorhanden",
            was_blocked=False,
            block_reason=None,
        )

    parsed = parse_file(file_bytes, file_name)

    truncation_note = "\n\n[Hinweis: Text wurde aufgrund der Länge gekürzt]" if parsed.was_truncated else ""
    page_info = f" ({parsed.page_count} Seiten)" if parsed.page_count else ""
    header = f"Datei: {file_name}{page_info}\n\n"

    return ToolResult(
        tool_name=ToolName.FILE_PARSE,
        success=True,
        data=header + parsed.text + truncation_note,
        error=None,
        was_blocked=False,
        block_reason=None,
    )
