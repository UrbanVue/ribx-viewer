"""Van het model naar een GeoPackage met leidingen, putten, waarnemingen en controle."""

from __future__ import annotations

import logging
from pathlib import Path

from qgis.core import (
    QgsCoordinateTransformContext,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsVectorFileWriter,
    QgsVectorLayer,
)

from ..core.checks import pipe_status
from ..core.geometry import line_length, measured_from_end, point_at
from ..core.model import Finding, Line, RibxFile

log = logging.getLogger(__name__)

LAYER_PIPES = "leidingen"
LAYER_MANHOLES = "putten"
LAYER_OBSERVATIONS = "waarnemingen"
TABLE_CHECKS = "controle"

CRS = "EPSG:28992"

_PIPE_FIELDS = [
    ("inspection", "integer"),
    ("pipe_ref", "string"),
    ("node1", "string"),
    ("node2", "string"),
    ("start_node", "string"),
    ("date", "string"),
    ("length_m", "double"),
    ("location_source", "string"),
    ("status", "string"),
]
_MANHOLE_FIELDS = [("name", "string"), ("location_source", "string")]
_OBSERVATION_FIELDS = [
    ("inspection", "integer"),
    ("pipe_ref", "string"),
    ("idx", "integer"),
    ("code", "string"),
    ("grp", "string"),
    ("char1", "string"),
    ("char2", "string"),
    ("char3", "string"),
    ("quant1", "string"),
    ("quant2", "string"),
    ("remark", "string"),
    ("clock1", "string"),
    ("clock2", "string"),
    ("distance", "double"),
    ("continuous", "string"),
    ("until", "double"),
    ("joint", "string"),
    ("photo", "string"),
    ("photo_path", "string"),
    ("video", "string"),
    ("video_path", "string"),
    ("video_time", "string"),
    ("source", "string"),
]
_CHECK_FIELDS = [
    ("severity", "string"),
    ("check_name", "string"),
    ("inspection", "integer"),
    ("pipe_ref", "string"),
    ("message", "string"),
]


def _memory_layer(geometry: str, name: str, fields: list[tuple[str, str]]):
    """Een geheugenlaag; velden via de URI, zodat er geen QVariant-typen nodig zijn.

    Tekst krijgt lengte 0 (onbeperkt): zonder lengte geldt 255 tekens en weigert de
    laag stil elk object met een langere opmerking of een lang pad.
    """
    uri = geometry + (f"?crs={CRS}" if geometry != "None" else "?")
    uri += "".join(
        f"&field={n}:{'string(0)' if t == 'string' else t}" for n, t in fields
    )
    return QgsVectorLayer(uri, name, "memory")


def _feature(layer, values: list, geometry: QgsGeometry | None = None) -> QgsFeature:
    feature = QgsFeature(layer.fields())
    feature.setAttributes(values)
    if geometry is not None:
        feature.setGeometry(geometry)
    return feature


def _polyline(line: Line) -> QgsGeometry:
    return QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in line])


def _point(xy: tuple[float, float]) -> QgsGeometry:
    return QgsGeometry.fromPointXY(QgsPointXY(*xy))


def _path(files: dict[str, Path], name: str | None) -> str | None:
    found = files.get(name.lower()) if name else None
    return str(found) if found else None


def _layers(
    rf: RibxFile,
    lines: dict[int, Line | None],
    line_sources: dict[int, str],
    files: dict[str, Path],
    findings: list[Finding],
) -> list:
    pipes = _memory_layer("LineString", LAYER_PIPES, _PIPE_FIELDS)
    manholes = _memory_layer("Point", LAYER_MANHOLES, _MANHOLE_FIELDS)
    observations = _memory_layer("Point", LAYER_OBSERVATIONS, _OBSERVATION_FIELDS)
    checks = _memory_layer("None", TABLE_CHECKS, _CHECK_FIELDS)
    pipe_features, manhole_features, observation_features = [], [], []
    seen_manholes: set[str] = set()
    for insp in rf.inspections:
        line = lines.get(insp.number)
        source = line_sources.get(insp.number, "ribx")
        if line:
            values = [
                insp.number,
                insp.pipe_ref,
                insp.node1,
                insp.node2,
                insp.start_node,
                insp.header.get("ABF"),
                round(line_length(line), 2),
                source,
                pipe_status(findings, insp.number),
            ]
            pipe_features.append(_feature(pipes, values, _polyline(line)))
            for name, xy in ((insp.node1, line[0]), (insp.node2, line[-1])):
                if name and name not in seen_manholes:
                    seen_manholes.add(name)
                    manhole_features.append(
                        _feature(manholes, [name, source], _point(xy))
                    )
        from_end = measured_from_end(insp)
        for obs in insp.observations:
            geometry = None
            if line:
                geometry = _point(point_at(line, obs.distance or 0.0, from_end))
            values = [
                insp.number,
                insp.pipe_ref,
                obs.index,
                obs.code,
                obs.code[:2],
                obs.char1,
                obs.char2,
                obs.char3,
                obs.quant1,
                obs.quant2,
                obs.remark,
                obs.clock1,
                obs.clock2,
                obs.distance,
                obs.continuous,
                obs.until,
                obs.joint,
                obs.photo,
                _path(files, obs.photo),
                obs.video,
                _path(files, obs.video),
                obs.video_time,
                obs.source,
            ]
            observation_features.append(_feature(observations, values, geometry))
    check_features = [
        _feature(checks, [f.severity, f.check, f.inspection, f.pipe_ref, f.message])
        for f in findings
    ]
    for layer, features in (
        (pipes, pipe_features),
        (manholes, manhole_features),
        (observations, observation_features),
        (checks, check_features),
    ):
        provider = layer.dataProvider()
        ok, _ = provider.addFeatures(features)
        if not ok:
            raise OSError(f"laag {layer.name()}: {provider.lastError()}")
    return [pipes, manholes, observations, checks]


def write_geopackage(
    rf: RibxFile,
    lines: dict[int, Line | None],
    line_sources: dict[int, str],
    files: dict[str, Path],
    findings: list[Finding],
    out: Path,
) -> None:
    """Schrijf de vier lagen naar één GeoPackage; een bestaand bestand wordt vervangen.

    Args:
        rf: Het ingelezen bestand.
        lines: Ligging per inspectienummer, None zonder ligging.
        line_sources: Herkomst per inspectienummer ("ribx" of "pdok"); ontbrekend is
            "ribx".
        files: Bestanden naast de RibX (zie `build_file_index`).
        findings: De bevindingen van de controle.
        out: Pad van het GeoPackage.

    Raises:
        OSError: Het GeoPackage kon niet geschreven worden.
    """
    context = QgsCoordinateTransformContext()
    for i, layer in enumerate(_layers(rf, lines, line_sources, files, findings)):
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.fileEncoding = "UTF-8"
        options.layerName = layer.name()
        options.actionOnExistingFile = (
            QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile
            if i == 0
            else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
        )
        error, message, *_ = QgsVectorFileWriter.writeAsVectorFormatV3(
            layer, str(out), context, options
        )
        if error != QgsVectorFileWriter.WriterError.NoError:
            raise OSError(f"{out.name}, laag {layer.name()}: {message}")
    log.debug("%s geschreven", out)
