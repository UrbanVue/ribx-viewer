"""Tests voor de samenvatting en het HTML-rapport."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ribx_viewer.core.model import Finding, Inspection, Observation, RibxFile
from ribx_viewer.core.report import (
    SCOPE_NOTE,
    not_shown_line,
    report_path,
    summary_line,
    write_report,
)


def _cairo() -> RibxFile:
    inspections = [Inspection(number=i + 1) for i in range(246)]
    inspections[0].observations = [
        Observation(index=i, code="BAB") for i in range(4739)
    ]
    inspections[0].measurements = 92512
    return RibxFile(
        path=Path("/a/c.ribx"),
        version="RIBX 1.3",
        encoding="iso-8859-1",
        inspections=inspections,
    )


def test_summary_line():
    assert summary_line(_cairo()) == (
        "RibX 1.3 (iso-8859-1) · 246 leidingen · 4.739 waarnemingen · "
        "92.512 metingen niet getoond"
    )


def test_not_shown_line():
    rf = RibxFile(path=Path("/a/x.ribx"))
    assert not_shown_line(rf) == "Niet getoond: 0 putinspecties, 0 reinigingen"
    rf.other_activities = {"ZB_E": 2}
    assert not_shown_line(rf) == (
        "Niet getoond: 0 putinspecties, 0 reinigingen, 2 kolken"
    )


def test_report_path():
    assert report_path(Path("/a/rio~G.ribx")) == Path("/a/rio~G_controle.html")


def test_report_escapes_and_counts(tmp_path):
    rf = RibxFile(path=tmp_path / "x.ribx", version="RIBX 1.5.1")
    findings = [
        Finding("fout", "Foto ontbreekt", 1, "L1", "<script>alert(1)</script>"),
        Finding("fout", "Foto ontbreekt", 1, "L1", "b.jpg niet gevonden"),
        Finding("fout", "Film ontbreekt", 1, "L1", "x.ipf niet gevonden"),
        Finding("waarschuwing", "Lengte niet gehaald", 1, "L1", "41,2 van 47,9 m"),
        Finding("melding", "Niet getoond", None, None, "158 metingen niet getoond"),
        Finding("melding", "Leeg veld", 1, "L1", "lege velden: AAJ"),
    ]
    out = tmp_path / "x_controle.html"
    write_report(rf, findings, out)
    text = out.read_bytes().decode("utf-8")
    assert "<script>alert" not in text
    assert "&lt;script&gt;" in text
    assert "3 fouten, 1 waarschuwing, 2 meldingen" in text
    assert '<meta charset="utf-8">' in text
    assert "Controle x.ribx" in text
    assert "gwsw.nl" not in text
    assert "<a " not in text
    assert "\u2014" not in text


def test_scope_note_text():
    assert SCOPE_NOTE == (
        "Deze controle is een praktische leveringscheck en vervangt de "
        "GWSW-validator van Stichting RIONED niet."
    )


def test_report_header_and_scope(tmp_path):
    rf = RibxFile(path=tmp_path / "a<b>&c.ribx", version="RIBX 1.5.1")
    out = tmp_path / "r.html"
    now = datetime(2026, 12, 13, 14, 5)
    write_report(rf, [], out, plugin_version="0.2.0", now=now)
    text = out.read_text(encoding="utf-8")
    assert SCOPE_NOTE in text
    assert "Bestand: a&lt;b&gt;&amp;c.ribx" in text
    assert "versie 0.2.0 op 13-12-2026 om 14:05" in text
    assert "gwsw.nl" not in text
    assert "<a " not in text


def test_report_without_version(tmp_path):
    rf = RibxFile(path=tmp_path / "x.ribx")
    out = tmp_path / "r.html"
    write_report(rf, [], out, now=datetime(2026, 1, 2, 3, 4))
    text = out.read_text(encoding="utf-8")
    assert "Gemaakt met RibX Viewer &amp; Controle op 02-01-2026 om 03:04" in text
