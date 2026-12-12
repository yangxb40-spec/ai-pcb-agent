"""Zero-dependency bounded S-expression parser and KiCad schematic metadata extractor.

Security & electrical boundaries:
- Enforces file size (before loading full file), nesting depth, and node count limits
  on untrusted inputs.
- Extracts component properties, explicit annotations, and SHA-256 provenance only.
- NEVER infers electrical connectivity from wire geometry or visual proximity;
  authoritative connectivity must come from real KiCad CLI netlist exports.
"""
from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Union

SExprNode = Union[str, list["SExprNode"]]

CONNECTIVITY_STATUS = "not_inferred_requires_kicad_netlist"
CONNECTIVITY_NOTE = (
    "Complex electrical connectivity is not inferred from schematic wire/label geometry; "
    "use real KiCad CLI netlist export (kicad-cli sch export netlist) as primary evidence."
)


class KiCadParseError(ValueError):
    """Raised when a KiCad S-expression file is malformed or unsupported."""


class KiCadLimitError(KiCadParseError):
    """Raised when a KiCad input exceeds configured safety bounds."""


@dataclass(frozen=True)
class ParseLimits:
    max_file_bytes: int = 10 * 1024 * 1024  # 10 MiB
    max_depth: int = 64
    max_nodes: int = 200_000

    def __post_init__(self) -> None:
        if self.max_file_bytes <= 0 or self.max_depth <= 0 or self.max_nodes <= 0:
            raise ValueError("ParseLimits values must be positive integers")


@dataclass(frozen=True)
class SourceProvenance:
    file_path: str
    sha256: str
    size_bytes: int
    parser: str = "kicad_sexpr_v1"
    origin: str = "parsed_fact"

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "parser": self.parser,
            "origin": self.origin,
        }


@dataclass(frozen=True)
class KiCadSymbolInstance:
    lib_id: str
    uuid: str
    reference: str
    value: str
    footprint: str
    datasheet: str
    unit: str
    in_bom: bool | None
    on_board: bool | None
    dnp: bool | None
    pin_numbers: tuple[str, ...]
    properties: tuple[tuple[str, str], ...]

    def to_dict(self) -> dict:
        return {
            "lib_id": self.lib_id,
            "uuid": self.uuid,
            "reference": self.reference,
            "value": self.value,
            "footprint": self.footprint,
            "datasheet": self.datasheet,
            "unit": self.unit,
            "in_bom": self.in_bom,
            "on_board": self.on_board,
            "dnp": self.dnp,
            "pin_numbers": list(self.pin_numbers),
            "properties": dict(self.properties),
        }


@dataclass(frozen=True)
class KiCadSheetReference:
    uuid: str
    sheet_name: str
    sheet_file: str

    def to_dict(self) -> dict[str, str]:
        return {
            "uuid": self.uuid,
            "sheet_name": self.sheet_name,
            "sheet_file": self.sheet_file,
        }


@dataclass(frozen=True)
class KiCadSchematicMetadata:
    schema_version: int
    provenance: SourceProvenance
    kicad_version: str
    generator: str
    uuid: str
    paper: str
    symbols: tuple[KiCadSymbolInstance, ...]
    labels: tuple[str, ...]
    global_labels: tuple[str, ...]
    hierarchical_labels: tuple[str, ...]
    no_connect_count: int
    sheets: tuple[KiCadSheetReference, ...]
    connectivity_status: str = CONNECTIVITY_STATUS
    connectivity_note: str = CONNECTIVITY_NOTE

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "provenance": self.provenance.to_dict(),
            "kicad_version": self.kicad_version,
            "generator": self.generator,
            "uuid": self.uuid,
            "paper": self.paper,
            "symbols": [s.to_dict() for s in self.symbols],
            "labels": list(self.labels),
            "global_labels": list(self.global_labels),
            "hierarchical_labels": list(self.hierarchical_labels),
            "no_connect_count": self.no_connect_count,
            "sheets": [s.to_dict() for s in self.sheets],
            "connectivity_status": self.connectivity_status,
            "connectivity_note": self.connectivity_note,
        }


_ESCAPE_MAP = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    '"': '"',
    "\\": "\\",
}


def _read_bounded_bytes(file_path: Path, max_file_bytes: int) -> bytes:
    """Read at most max_file_bytes + 1 bytes so oversized files never load fully."""
    stat_size = file_path.stat().st_size
    if stat_size > max_file_bytes:
        raise KiCadLimitError(
            f"File size {stat_size} exceeds max_file_bytes ({max_file_bytes})"
        )
    with file_path.open("rb") as fh:
        raw = fh.read(max_file_bytes + 1)
    if len(raw) > max_file_bytes:
        raise KiCadLimitError(
            f"File size exceeds max_file_bytes ({max_file_bytes})"
        )
    return raw


def parse_sexpr(text: str, limits: ParseLimits | None = None) -> list[SExprNode]:
    """Iteratively parse a single root S-expression with depth and node bounds."""
    cfg = limits or ParseLimits()
    length = len(text)
    idx = 0
    node_count = 0
    stack: list[list[SExprNode]] = []
    root: list[SExprNode] | None = None

    while idx < length:
        ch = text[idx]
        if ch.isspace():
            idx += 1
            continue

        if ch == "(":
            if root is not None and not stack:
                raise KiCadParseError("Unexpected tokens after root S-expression")
            node_count += 1
            if node_count > cfg.max_nodes:
                raise KiCadLimitError(f"S-expression exceeds max_nodes ({cfg.max_nodes})")
            new_list: list[SExprNode] = []
            if stack:
                stack[-1].append(new_list)
            stack.append(new_list)
            if len(stack) > cfg.max_depth:
                raise KiCadLimitError(f"S-expression exceeds max_depth ({cfg.max_depth})")
            idx += 1
            continue

        if ch == ")":
            if not stack:
                raise KiCadParseError(f"Unexpected ')' at index {idx}")
            finished = stack.pop()
            if not stack:
                root = finished
            idx += 1
            continue

        if not stack:
            raise KiCadParseError(f"Unexpected atom outside root S-expression at index {idx}")

        if ch == '"':
            idx += 1
            chars: list[str] = []
            terminated = False
            while idx < length:
                c = text[idx]
                if c == "\\":
                    idx += 1
                    if idx >= length:
                        raise KiCadParseError("Unterminated escape sequence in quoted string")
                    esc = text[idx]
                    chars.append(_ESCAPE_MAP.get(esc, esc))
                    idx += 1
                    continue
                if c == '"':
                    idx += 1
                    terminated = True
                    break
                chars.append(c)
                idx += 1
            if not terminated:
                raise KiCadParseError("Unterminated quoted string in S-expression")
            atom = "".join(chars)
        else:
            start = idx
            while idx < length and not text[idx].isspace() and text[idx] not in ("(", ")", '"'):
                idx += 1
            atom = text[start:idx]

        node_count += 1
        if node_count > cfg.max_nodes:
            raise KiCadLimitError(f"S-expression exceeds max_nodes ({cfg.max_nodes})")
        stack[-1].append(atom)

    if stack:
        raise KiCadParseError("Unclosed '(' in S-expression")
    if root is None:
        raise KiCadParseError("Empty S-expression input")
    return root


def _child_lists(node: list[SExprNode], head: str) -> list[list[SExprNode]]:
    return [
        item for item in node[1:]
        if isinstance(item, list) and item and item[0] == head
    ]


def _first_scalar(node: list[SExprNode], head: str, default: str = "") -> str:
    for item in node[1:]:
        if isinstance(item, list) and len(item) >= 2 and item[0] == head and isinstance(item[1], str):
            return item[1]
    return default


def _parse_yes_no(value: str) -> bool | None:
    if value == "yes":
        return True
    if value == "no":
        return False
    return None


def _extract_symbol_instance(node: list[SExprNode]) -> KiCadSymbolInstance:
    props: list[tuple[str, str]] = []
    prop_map: dict[str, str] = {}
    for prop in _child_lists(node, "property"):
        if len(prop) >= 3 and isinstance(prop[1], str) and isinstance(prop[2], str):
            props.append((prop[1], prop[2]))
            if prop[1] not in prop_map:
                prop_map[prop[1]] = prop[2]

    pins: list[str] = []
    for pin in _child_lists(node, "pin"):
        if len(pin) >= 2 and isinstance(pin[1], str):
            pins.append(pin[1])

    return KiCadSymbolInstance(
        lib_id=_first_scalar(node, "lib_id"),
        uuid=_first_scalar(node, "uuid"),
        reference=prop_map.get("Reference", ""),
        value=prop_map.get("Value", ""),
        footprint=prop_map.get("Footprint", ""),
        datasheet=prop_map.get("Datasheet", ""),
        unit=_first_scalar(node, "unit"),
        in_bom=_parse_yes_no(_first_scalar(node, "in_bom")),
        on_board=_parse_yes_no(_first_scalar(node, "on_board")),
        dnp=_parse_yes_no(_first_scalar(node, "dnp")),
        pin_numbers=tuple(pins),
        properties=tuple(props),
    )


def _extract_sheet_ref(node: list[SExprNode]) -> KiCadSheetReference:
    prop_map: dict[str, str] = {}
    for prop in _child_lists(node, "property"):
        if len(prop) >= 3 and isinstance(prop[1], str) and isinstance(prop[2], str):
            prop_map[prop[1]] = prop[2]
    return KiCadSheetReference(
        uuid=_first_scalar(node, "uuid"),
        sheet_name=prop_map.get("Sheetname", ""),
        sheet_file=prop_map.get("Sheetfile", ""),
    )


def parse_kicad_schematic_metadata(
    path: Path | str,
    limits: ParseLimits | None = None,
) -> KiCadSchematicMetadata:
    """Parse a KiCad .kicad_sch file for bounded metadata and SHA-256 provenance."""
    cfg = limits or ParseLimits()
    file_path = Path(path)
    raw = _read_bounded_bytes(file_path, cfg.max_file_bytes)

    digest = hashlib.sha256(raw).hexdigest()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise KiCadParseError(f"KiCad file is not valid UTF-8: {exc}") from exc

    ast = parse_sexpr(text, limits=cfg)
    if not ast or ast[0] != "kicad_sch":
        raise KiCadParseError(f"Expected root 'kicad_sch', got {ast[0] if ast else None!r}")

    symbols = tuple(_extract_symbol_instance(n) for n in _child_lists(ast, "symbol"))
    labels = tuple(
        n[1] for n in _child_lists(ast, "label") if len(n) >= 2 and isinstance(n[1], str)
    )
    global_labels = tuple(
        n[1] for n in _child_lists(ast, "global_label") if len(n) >= 2 and isinstance(n[1], str)
    )
    hierarchical_labels = tuple(
        n[1]
        for n in _child_lists(ast, "hierarchical_label")
        if len(n) >= 2 and isinstance(n[1], str)
    )
    no_connect_count = len(_child_lists(ast, "no_connect"))
    sheets = tuple(_extract_sheet_ref(n) for n in _child_lists(ast, "sheet"))

    provenance = SourceProvenance(
        file_path=file_path.as_posix(),
        sha256=digest,
        size_bytes=len(raw),
    )

    return KiCadSchematicMetadata(
        schema_version=1,
        provenance=provenance,
        kicad_version=_first_scalar(ast, "version"),
        generator=_first_scalar(ast, "generator"),
        uuid=_first_scalar(ast, "uuid"),
        paper=_first_scalar(ast, "paper"),
        symbols=symbols,
        labels=labels,
        global_labels=global_labels,
        hierarchical_labels=hierarchical_labels,
        no_connect_count=no_connect_count,
        sheets=sheets,
    )
