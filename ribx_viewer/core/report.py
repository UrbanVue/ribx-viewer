"""Samenvatting en HTML-rapport van de controle, om mee te sturen met de levering."""

from __future__ import annotations

import html
from collections import Counter
from datetime import datetime
from pathlib import Path

from .checks import ERROR, NOTICE, WARNING, not_shown_counts, plural
from .model import Finding, RibxFile

_SEVERITY_LABEL = {ERROR: "Fout", WARNING: "Waarschuwing", NOTICE: "Melding"}
_ALWAYS_SHOWN = {"putinspectie", "reiniging"}
_PLUGIN_NAME = "RibX Viewer & Controle"
SCOPE_NOTE = (
    "Deze controle is een praktische leveringscheck en vervangt de "
    "GWSW-validator van Stichting RIONED niet."
)


def _version(rf: RibxFile) -> str:
    """'RIBX 1.3' wordt 'RibX 1.3'."""
    if not rf.version:
        return "RibX (versie onbekend)"
    version = rf.version.strip()
    if version.upper().startswith("RIBX"):
        version = "RibX" + version[4:]
    return version


def summary_line(rf: RibxFile) -> str:
    """Eén regel met versie, tekenset en aantallen."""
    observations = sum(len(insp.observations) for insp in rf.inspections)
    measurements = sum(insp.measurements for insp in rf.inspections)
    parts = [
        f"{_version(rf)} ({rf.encoding})",
        plural(len(rf.inspections), "leiding", "leidingen"),
        plural(observations, "waarneming", "waarnemingen"),
    ]
    if measurements:
        parts.append(f"{plural(measurements, 'meting', 'metingen')} niet getoond")
    return " · ".join(parts)


def not_shown_line(rf: RibxFile) -> str:
    """Wat niet op de kaart komt; putinspecties en reinigingen altijd, de rest als er
    iets is."""
    parts = [
        plural(n, one, many)
        for n, one, many in not_shown_counts(rf)
        if n or one in _ALWAYS_SHOWN
    ]
    return "Niet getoond: " + ", ".join(parts)


def report_path(ribx: Path) -> Path:
    """`<stam>_controle.html` naast de RibX."""
    ribx = Path(ribx)
    return ribx.with_name(f"{ribx.stem}_controle.html")


def _count_line(findings: list[Finding]) -> str:
    counts = Counter(f.severity for f in findings)
    return ", ".join(
        [
            plural(counts[ERROR], "fout", "fouten"),
            plural(counts[WARNING], "waarschuwing", "waarschuwingen"),
            plural(counts[NOTICE], "melding", "meldingen"),
        ]
    )


_STYLE = """
body { font-family: sans-serif; margin: 2em; color: #222; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid #ddd; padding: 4px 8px; text-align: left; }
th { background: #f2f2f2; }
.fout { color: #d62728; } .waarschuwing { color: #b9770e; }
footer { margin-top: 2em; color: #666; }
"""


def _made_line(plugin_version: str | None, now: datetime) -> str:
    """'Gemaakt met RibX Viewer & Controle versie 0.2.0 op 13-12-2026 om 14:05.'"""
    version = f" versie {plugin_version}" if plugin_version else ""
    return f"Gemaakt met {_PLUGIN_NAME}{version} op {now:%d-%m-%Y} om {now:%H:%M}."


def write_report(
    rf: RibxFile,
    findings: list[Finding],
    out: Path,
    plugin_version: str | None = None,
    now: datetime | None = None,
) -> None:
    """Schrijf het rapport als HTML (UTF-8).

    Args:
        rf: Het ingelezen bestand.
        findings: De bevindingen, in de volgorde waarin ze moeten staan.
        out: Pad van het rapport.
        plugin_version: Versie van de plugin, voor in de kop.
        now: Tijdstip voor in de kop; standaard nu, in de tijd van de computer.
    """
    esc = html.escape
    now = now or datetime.now().astimezone()
    title = f"Controle {rf.path.name}"
    rows = []
    for f in findings:
        pipe = f.pipe_ref or (
            "(bestand)" if f.inspection is None else f"#{f.inspection}"
        )
        rows.append(
            f'<tr class="{esc(f.severity)}">'
            f"<td>{esc(_SEVERITY_LABEL.get(f.severity, f.severity))}</td>"
            f"<td>{esc(pipe)}</td><td>{esc(f.check)}</td><td>{esc(f.message)}</td></tr>"
        )
    page = f"""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>
<style>{_STYLE}</style>
</head>
<body>
<h1>{esc(title)}</h1>
<p>Bestand: {esc(rf.path.name)}<br>{esc(_made_line(plugin_version, now))}</p>
<p>{esc(summary_line(rf))}<br>{esc(not_shown_line(rf))}</p>
<p><em>{esc(SCOPE_NOTE)}</em></p>
<p><strong>{esc(_count_line(findings))}</strong></p>
<table>
<tr><th>Ernst</th><th>Leiding</th><th>Controle</th><th>Uitleg</th></tr>
{chr(10).join(rows)}
</table>
</body>
</html>
"""
    Path(out).write_text(page, encoding="utf-8")
