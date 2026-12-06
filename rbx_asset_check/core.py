"""Read Roblox XML exports and inspect stored asset references without network access.

This module checks reference syntax and inventories explicit properties. It cannot
determine whether an asset exists, is moderated, is permitted in a game, or loads
at runtime. Empty properties and object-backed Content values may be intentional.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class AssetReference:
    file: str
    instance_path: str
    class_name: str
    property_name: str
    raw_value: str
    kind: str
    asset_id: str | None


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    file: str
    instance_path: str
    class_name: str
    property_name: str
    value: str
    message: str


@dataclass
class ScanResult:
    path: str
    instance_count: int
    references: list[AssetReference]
    findings: list[Finding]


class ScanError(ValueError):
    """The supplied file could not be safely read as a Roblox XML export."""


# Content and ContentId are found generically. This list is only the fallback
# for known asset properties serialized as plain strings in older exports.
_STRING_ASSET_PROPERTIES: dict[str, frozenset[str]] = {
    "Animation": frozenset({"AnimationId"}),
    "Sound": frozenset({"SoundId"}),
    "AudioPlayer": frozenset({"Asset"}),
    "MeshPart": frozenset({"MeshId", "TextureID", "TextureId", "MeshContent", "TextureContent"}),
    "SpecialMesh": frozenset({"MeshId", "TextureId"}),
    "FileMesh": frozenset({"MeshId", "TextureId"}),
    "Decal": frozenset({"Texture", "ColorMapContent"}),
    "Texture": frozenset({"Texture", "ColorMapContent"}),
    "ImageLabel": frozenset({"Image", "ImageContent"}),
    "ImageButton": frozenset({"Image", "HoverImage", "PressedImage", "ImageContent"}),
    "ParticleEmitter": frozenset({"Texture"}),
    "Beam": frozenset({"Texture"}),
    "Trail": frozenset({"Texture"}),
    "VideoFrame": frozenset({"Video", "VideoContent"}),
    "SurfaceAppearance": frozenset({
        "ColorMap", "MetalnessMap", "NormalMap", "RoughnessMap", "EmissiveMaskContent",
        "ColorMapContent", "MetalnessMapContent", "NormalMapContent", "RoughnessMapContent",
    }),
    "MaterialVariant": frozenset({
        "ColorMap", "MetalnessMap", "NormalMap", "RoughnessMap",
        "ColorMapContent", "MetalnessMapContent", "NormalMapContent", "RoughnessMapContent",
    }),
    "Sky": frozenset({
        "SkyboxBk", "SkyboxDn", "SkyboxFt", "SkyboxLf", "SkyboxRt", "SkyboxUp",
        "SunTextureId", "MoonTextureId",
    }),
    "Shirt": frozenset({"ShirtTemplate"}),
    "Pants": frozenset({"PantsTemplate"}),
    "ShirtGraphic": frozenset({"Graphic"}),
}

_DIGITS = re.compile(r"[0-9]+\Z")
_ASSET_URI = re.compile(r"rbxassetid://([0-9]+)\Z", re.IGNORECASE)
_Issue = tuple[str, str, str]


class _SafeTreeBuilder(ET.TreeBuilder):
    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        # Parser callbacks, rather than byte matching, cover UTF-16 exports too.
        # Normal Studio exports do not need a DTD or custom entity declarations.
        raise ScanError("DTD and entity declarations are not supported. Use an unmodified Studio XML export.")


def _tag(element: ET.Element) -> str:
    """Get a tag name without an optional XML namespace."""
    return str(element.tag).rsplit("}", 1)[-1]


def _text_content(element: ET.Element) -> str:
    """Collect text iteratively, including unusual nested opaque content."""
    parts: list[str] = []
    pending: list[ET.Element | str] = [element]
    while pending:
        current = pending.pop()
        if isinstance(current, str):
            parts.append(current)
            continue
        if current.text:
            parts.append(current.text)
        for child in reversed(list(current)):
            if child.tail:
                pending.append(child.tail)
            pending.append(child)
    return "".join(parts)


def _property_value(element: ET.Element) -> tuple[str, bool]:
    """Return a stored string, or a readable representation of opaque content."""
    children = list(element)
    if not children:
        return element.text or "", False
    if len(children) == 1:
        child = children[0]
        child_tag = _tag(child).lower()
        if child_tag == "null" and not list(child) and not (child.text or "").strip():
            return "", False
        if child_tag in {"url", "uri", "string"} and not list(child):
            return child.text or "", False
    # Ref is an object-backed Content reference, not a numeric asset identifier.
    # Binary/hash and future variants are retained, but not guessed or decoded.
    labels = [f"{_tag(child)}: {_text_content(child)}" for child in children]
    if (element.text or "").strip():
        labels.insert(0, f"text: {element.text}")
    return " | ".join(labels), True


def _numeric_id(value: str) -> str | None:
    if not _DIGITS.fullmatch(value):
        return None
    # Never convert IDs to float or int: very large identifiers remain exact.
    return value.lstrip("0") or None


def _id_result(value: str, issues: list[_Issue]) -> tuple[str, str | None, list[_Issue]]:
    if not _DIGITS.fullmatch(value):
        issues.append(("invalid_asset_id", "error", "Expected a positive whole-number Roblox asset ID."))
        return "asset", None, issues
    asset_id = _numeric_id(value)
    if asset_id is None:
        issues.append(("placeholder_id", "warning", "Asset ID 0 is a placeholder. Assign an asset or confirm this is intentional."))
    return "asset", asset_id, issues


def _classify(raw: str) -> tuple[str, str | None, list[_Issue]]:
    issues: list[_Issue] = []
    value = raw.strip()
    if not value:
        issues.append(("empty_asset", "info", "This stored property is empty. It may be intentional or assigned at runtime."))
        return "empty", None, issues
    if value != raw:
        issues.append(("surrounding_whitespace", "warning", "The stored reference has leading or trailing whitespace; review the property in Studio."))

    asset_match = _ASSET_URI.fullmatch(value)
    if asset_match:
        return _id_result(asset_match.group(1), issues)
    if re.match(r"rbxassetid(?:[:/]|$)", value, re.IGNORECASE):
        issues.append(("invalid_asset_id", "error", "Malformed rbxassetid reference. Expected rbxassetid:// followed by a positive whole-number ID."))
        return "asset", None, issues
    if _DIGITS.fullmatch(value):
        issues.append(("bare_asset_id", "info", "This property stores a bare number. Prefer the explicit rbxassetid://ID form for a content URI."))
        return _id_result(value, issues)

    try:
        parsed = urlsplit(value)
    except ValueError:
        issues.append(("unknown_reference", "warning", "Could not interpret this reference as a supported URI. Check it in Studio."))
        return "unknown", None, issues
    scheme = parsed.scheme.lower()

    if scheme in {"rbxasset", "rbxgameasset", "rbxtemp", "rbxhttp", "rbxthumb"}:
        prefix = f"{scheme}://"
        if not value.lower().startswith(prefix) or not value[len(prefix):]:
            issues.append(("malformed_reference", "error", f"The {scheme} reference is missing its URI payload."))
            return "unknown", None, issues
        payload = value[len(prefix):]
        if scheme == "rbxasset":
            return "builtin", None, issues
        if scheme == "rbxgameasset":
            return "game_asset", None, issues
        if scheme == "rbxtemp":
            issues.append(("temporary_asset", "warning", "This temporary Studio reference may expire when its File object or Studio session ends. Review it before sharing or publishing."))
            return "temporary", None, issues
        if scheme == "rbxthumb":
            try:
                parameters = parse_qs(payload, keep_blank_values=True, max_num_fields=100)
                valid = (
                    all(len(parameters.get(key, [])) == 1 for key in ("type", "id", "w", "h"))
                    and bool(parameters["type"][0])
                    and all(_numeric_id(parameters[key][0]) is not None for key in ("id", "w", "h"))
                )
            except ValueError:
                valid = False
            if not valid:
                issues.append(("malformed_thumbnail", "warning", "Thumbnail URI needs a type and positive id, w, and h values. Supported types and sizes must be checked in Studio."))
            # A thumbnail ID may identify a user, group, place, badge or bundle.
            # Never mix these identifiers into the numeric asset inventory.
            return "thumbnail", None, issues
        if scheme == "rbxhttp":
            # Roblox's documented shorthand for a path on its content service.
            parsed = urlsplit("https://www.roblox.com/" + payload.lstrip("/"))
            scheme = "https"
            fallback_kind = "roblox_url"
        else:  # Kept explicit for type checkers if supported schemes expand.
            fallback_kind = "external"
    else:
        fallback_kind = "external"

    if scheme in {"http", "https"}:
        try:
            host = (parsed.hostname or "").lower()
            port = parsed.port
        except ValueError:
            host, port = "", None
        path = parsed.path.rstrip("/").lower()
        known_asset_endpoint = (
            (host in {"roblox.com", "www.roblox.com"} and path == "/asset")
            or (host == "assetdelivery.roblox.com" and path in {"/v1/asset", "/v2/asset", "/asset"})
        )
        if known_asset_endpoint and not parsed.username and not parsed.password and port in {None, 80, 443}:
            try:
                query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=100)
            except ValueError:
                query = {}
            ids = query.get("id", [])
            if len(ids) == 1:
                return _id_result(ids[0], issues)
            issues.append(("invalid_asset_id", "error", "This Roblox asset URL must contain one numeric id query parameter."))
            return "asset", None, issues
        if fallback_kind == "roblox_url":
            return fallback_kind, None, issues
        issues.append(("unverified_url", "info", "This HTTP URL was retained but not resolved to a numeric Roblox asset ID. Its domain and availability were not checked."))
        return "external", None, issues

    issues.append(("unknown_reference", "warning", "Unrecognized reference format. It may require runtime handling or a newer engine feature; check it in Studio."))
    return "unknown", None, issues


def _path_segment(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def scan_file(path: Path | str) -> ScanResult:
    """Inspect an XML place/model export, leaving the input file unchanged.

    Instance paths use slash-separated names. A literal ``/`` in a name is
    represented by ``~1`` and a literal ``~`` by ``~0``. Only explicitly stored
    properties are inspected; omitted defaults and values in Lua are not inferred.
    """
    source = Path(path)
    source_name = str(source)
    suffix = source.suffix.lower()
    if suffix in {".rbxl", ".rbxm"}:
        raise ScanError("Binary Roblox files are not supported. Export an XML .rbxlx place or .rbxmx model from Studio first.")
    if suffix not in {".rbxlx", ".rbxmx"}:
        raise ScanError("Expected a Roblox XML export with the .rbxlx or .rbxmx extension.")
    try:
        parser = ET.XMLParser(target=_SafeTreeBuilder())
        tree = ET.parse(source, parser=parser)
    except ScanError:
        raise
    except ET.ParseError as exc:
        raise ScanError(f"Invalid XML in {source_name}: {exc}") from exc
    except (OSError, ValueError) as exc:
        raise ScanError(f"Could not read {source_name}: {exc}") from exc

    root = tree.getroot()
    if _tag(root) != "roblox":
        raise ScanError("The XML root must be <roblox>. Export this file from Roblox Studio as .rbxlx or .rbxmx.")

    references: list[AssetReference] = []
    findings: list[Finding] = []
    instance_count = 0
    pending: list[tuple[ET.Element, str | None]] = [
        (item, None) for item in reversed(list(root)) if _tag(item) == "Item"
    ]
    while pending:
        item, parent_path = pending.pop()
        instance_count += 1
        class_name = item.get("class") or "Instance"
        properties: list[ET.Element] = []
        for child in item:
            if _tag(child) == "Properties":
                properties.extend(child)
        instance_name = class_name
        for prop in properties:
            if prop.get("name") == "Name":
                instance_name = _text_content(prop)
                break
        segment = _path_segment(instance_name)
        instance_path = f"{parent_path}/{segment}" if parent_path is not None else segment

        for prop in properties:
            property_name = prop.get("name") or "(unnamed)"
            property_type = _tag(prop).lower()
            is_content = property_type in {"content", "contentid"}
            is_known_string = (
                property_type == "string"
                and property_name in _STRING_ASSET_PROPERTIES.get(class_name, frozenset())
            )
            if not (is_content or is_known_string):
                continue
            raw_value, opaque = _property_value(prop)
            if opaque:
                kind, asset_id = "embedded", None
                issues: list[_Issue] = [(
                    "embedded_content", "info",
                    "Object-backed or unsupported serialized Content was retained. It cannot be reduced to an asset URI by this offline scan.",
                )]
            else:
                kind, asset_id, issues = _classify(raw_value)
            references.append(AssetReference(
                source_name, instance_path, class_name, property_name,
                raw_value, kind, asset_id,
            ))
            for code, severity, message in issues:
                findings.append(Finding(
                    code, severity, source_name, instance_path, class_name,
                    property_name, raw_value, message,
                ))

        for child in reversed(list(item)):
            if _tag(child) == "Item":
                pending.append((child, instance_path))

    return ScanResult(source_name, instance_count, references, findings)
