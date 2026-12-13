"""Deterministic bilingual (ZH/EN) hardware requirement extraction baseline.

Separates explicit user-stated requirements, user-stated exclusions, engineering
inferences, unresolved conflicts, and unknown constraints so missing values are
never silently treated as false or zero, and unresolved contradictions block
schematic readiness.
"""
from dataclasses import dataclass
import re
from typing import Literal, Protocol

Origin = Literal["user_stated", "inferred", "unknown"]
VALID_ORIGINS = ("user_stated", "inferred", "unknown")


@dataclass(frozen=True)
class EvidenceItem:
    field: str
    value: str
    origin: Origin
    evidence: str = ""

    def __post_init__(self) -> None:
        if self.origin not in VALID_ORIGINS:
            raise ValueError(f"Unsupported origin: {self.origin!r}")

    def to_dict(self) -> dict[str, str]:
        return {
            "field": self.field,
            "value": self.value,
            "origin": self.origin,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class OpenQuestion:
    id: str
    field: str
    question: str
    reason: str
    blocking: bool = True

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "field": self.field,
            "question": self.question,
            "reason": self.reason,
            "blocking": self.blocking,
        }


@dataclass(frozen=True)
class ConflictItem:
    field: str
    values: tuple[str, ...]
    reason: str
    evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "values": list(self.values),
            "reason": self.reason,
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True)
class RequirementSpec:
    schema_version: int
    raw_requirement: str
    language: str
    mode: str
    user_stated: tuple[EvidenceItem, ...]
    inferred: tuple[EvidenceItem, ...]
    unknown_fields: tuple[str, ...]
    open_questions: tuple[OpenQuestion, ...]
    ready_for_schematic: bool
    excluded: tuple[EvidenceItem, ...] = ()
    conflicts: tuple[ConflictItem, ...] = ()

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "raw_requirement": self.raw_requirement,
            "language": self.language,
            "mode": self.mode,
            "user_stated": [item.to_dict() for item in self.user_stated],
            "excluded": [item.to_dict() for item in self.excluded],
            "inferred": [item.to_dict() for item in self.inferred],
            "conflicts": [c.to_dict() for c in self.conflicts],
            "unknown_fields": list(self.unknown_fields),
            "open_questions": [q.to_dict() for q in self.open_questions],
            "ready_for_schematic": self.ready_for_schematic,
        }


class RequirementExtractor(Protocol):
    def extract(self, requirement: str) -> RequirementSpec: ...


# ASCII token boundary helpers that also work cleanly when adjacent to CJK characters.
_AL = r"(?<![A-Za-z0-9_])"
_AR = r"(?![A-Za-z0-9_])"

_POWER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("usb_c", re.compile(rf"{_AL}(?:USB[\s-]*C|Type[\s-]*C){_AR}", re.IGNORECASE)),
    ("usb", re.compile(rf"{_AL}USB(?![\s-]*C{_AR}){_AR}", re.IGNORECASE)),
    ("poe", re.compile(rf"(?:{_AL}PoE{_AR}|以太网供电)", re.IGNORECASE)),
    ("battery_lipo", re.compile(rf"(?:{_AL}Li[\s-]?Po{_AR}|{_AL}18650{_AR}|锂电池|电池供电|{_AL}battery{_AR})", re.IGNORECASE)),
    ("dc_voltage", re.compile(rf"{_AL}(?:5|9|12|15|24|48)\s*V(?:\s*DC)?(?![\s]*(?:logic|逻辑)){_AR}", re.IGNORECASE)),
)

_LOGIC_VOLTAGE_PATTERN = re.compile(
    rf"(?:{_AL}3\.3\s*V{_AR}|{_AL}3V3{_AR}|{_AL}1\.8\s*V{_AR}|{_AL}1V8{_AR}|{_AL}5\s*V\s*(?:logic|逻辑))",
    re.IGNORECASE,
)

_MCU_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ESP32-S3", re.compile(rf"{_AL}ESP32[\s-]*S3{_AR}", re.IGNORECASE)),
    ("ESP32-C3", re.compile(rf"{_AL}ESP32[\s-]*C3{_AR}", re.IGNORECASE)),
    ("ESP32", re.compile(rf"{_AL}ESP32(?![\s-]*[SC]\d){_AR}", re.IGNORECASE)),
    ("STM32", re.compile(rf"{_AL}STM32[A-Z0-9]*{_AR}", re.IGNORECASE)),
    ("RP2040", re.compile(rf"{_AL}RP2040{_AR}", re.IGNORECASE)),
    ("nRF52", re.compile(rf"{_AL}nRF52\d*{_AR}", re.IGNORECASE)),
)

_SENSOR_FUNCTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("temperature_sensing", re.compile(rf"(?:温度|测温|{_AL}temperature{_AR}|{_AL}thermal{_AR}|{_AL}NTC{_AR}|{_AL}PT100{_AR}|{_AL}TMP\d+{_AR}|{_AL}SHT\d+{_AR})", re.IGNORECASE)),
    ("humidity_sensing", re.compile(rf"(?:湿度|{_AL}humidity{_AR}|{_AL}SHT\d+{_AR})", re.IGNORECASE)),
    ("imu_motion", re.compile(rf"(?:{_AL}IMU{_AR}|陀螺仪|加速度|{_AL}accelerometer{_AR}|{_AL}gyroscope{_AR})", re.IGNORECASE)),
    ("pressure_sensing", re.compile(rf"(?:气压|压力传感器|{_AL}pressure\s+sensor{_AR}|{_AL}barometer{_AR})", re.IGNORECASE)),
    ("motor_control", re.compile(rf"(?:电机|步进|无刷|{_AL}motor{_AR}|{_AL}stepper{_AR}|{_AL}BLDC{_AR})", re.IGNORECASE)),
    ("relay_switching", re.compile(rf"(?:继电器|{_AL}relay{_AR})", re.IGNORECASE)),
)

_INTERFACE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("I2C", re.compile(rf"(?:{_AL}I2C{_AR}|{_AL}IIC{_AR})", re.IGNORECASE)),
    ("SPI", re.compile(rf"{_AL}SPI{_AR}", re.IGNORECASE)),
    ("UART", re.compile(rf"(?:{_AL}UART{_AR}|串口)", re.IGNORECASE)),
    ("RS485", re.compile(rf"{_AL}RS[\s-]?485{_AR}", re.IGNORECASE)),
    ("CAN", re.compile(rf"{_AL}CAN(?:\s*FD)?{_AR}", re.IGNORECASE)),
    ("Wi-Fi", re.compile(rf"{_AL}Wi[\s-]?Fi{_AR}", re.IGNORECASE)),
    ("BLE", re.compile(rf"(?:{_AL}BLE{_AR}|蓝牙|{_AL}Bluetooth{_AR})", re.IGNORECASE)),
    ("Ethernet", re.compile(rf"(?:{_AL}Ethernet{_AR}|以太网)", re.IGNORECASE)),
)

_DIMENSION_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[xX×*]\s*(\d+(?:\.\d+)?)\s*mm",
    re.IGNORECASE,
)

_LAYER_PATTERN = re.compile(
    rf"(?:([2468])\s*层|{_AL}([2468])\s*[-\s]?layer(?:s)?{_AR})",
    re.IGNORECASE,
)

_CURRENT_POWER_PATTERN = re.compile(
    rf"{_AL}\d+(?:\.\d+)?\s*(?:mA|A|mW|W){_AR}",
    re.IGNORECASE,
)

_TEMP_RANGE_PATTERN = re.compile(
    r"(?:-?\d+\s*(?:~|～|到|to)\s*\+?\d+\s*(?:°C|℃|C)(?![A-Za-z0-9_])|工业级|车规级|industrial\s+grade|automotive\s+grade)",
    re.IGNORECASE,
)

# Split into clauses on punctuation (preserving decimal points like 3.3V) and contrastive pivots.
_CLAUSE_SPLIT_PATTERN = re.compile(
    r"(?:(?<!\d)\.(?!\d)|[。!！?？;；,，\n]+|\b(?:but|however)\b|但(?:是)?|不过|改为|换成|(?=\b(?:instead\s+of|rather\s+than)\b|而非|而不是))",
    re.IGNORECASE,
)

_NEGATION_PREFIX_PATTERN = re.compile(
    r"(?:"
    r"\b(?:do\s+not|don['’]t|cannot|can['’]t|must\s+not|mustn['’]t|should\s+not|shouldn['’]t)\s+(?:use|include|require)\b|"
    r"\b(?:do\s+not|don['’]t|cannot|can['’]t|must\s+not|mustn['’]t|should\s+not|shouldn['’]t|"
    r"never|no|not|without|avoid|avoiding|exclude|excluding|forbid|prohibit|prohibiting|instead\s+of|rather\s+than)\b"
    r"|而非|而不是|不要使用|不使用|不要用|不用|不要|不可使用|不可用|不能使用|不能用|"
    r"禁止使用|禁止|禁用|避免使用|避免|排除|去除|去掉|不含|不带|无需|不需要"
    r")",
    re.IGNORECASE,
)

_NEGATION_SUFFIX_PATTERN = re.compile(
    r"^\s*(?:禁用|禁止|排除|不可用|不要|不需要|无需|"
    r"\b(?:(?:is|are)\s+)?not\s+(?:required|needed|used)\b|"
    r"\b(?:excluded|prohibited|forbidden|not\s+allowed)\b)",
    re.IGNORECASE,
)
_NOT_ONLY_PATTERN = re.compile(r"\bnot\s+only\b|不仅(?:仅)?|不只是", re.IGNORECASE)
_POSITIVE_SCOPE_PATTERN = re.compile(
    r"\b(?:and\s+)?(?:use|using|with|include|including|require|requiring)\b|采用|使用|需要",
    re.IGNORECASE,
)
_USB_DATA_ONLY_PATTERN = re.compile(
    r"\bdata[\s-]*only\b|\bonly\s+(?:for\s+)?data\b|仅(?:用于)?数据|只(?:用于)?数据|数据传输",
    re.IGNORECASE,
)
_USB_TOKEN_PATTERN = re.compile(rf"{_AL}USB(?:[\s-]*C)?{_AR}", re.IGNORECASE)
_ALTERNATIVE_PATTERN = re.compile(r"\bor\b|或者|备选|或", re.IGNORECASE)


def _detect_language(text: str) -> str:
    has_zh = bool(re.search(r"[\u4e00-\u9fff]", text))
    has_en = bool(re.search(r"[A-Za-z]", text))
    if has_zh and has_en:
        return "mixed"
    if has_zh:
        return "zh"
    return "en"


def _question_text(lang: str, zh: str, en: str) -> str:
    return zh if lang in ("zh", "mixed") else en


def _split_clauses(text: str) -> list[str]:
    return [part.strip() for part in _CLAUSE_SPLIT_PATTERN.split(text) if part.strip()]


def _is_negated_match(clause: str, match: re.Match[str]) -> bool:
    # "not only" adds rather than negates; a later positive verb ends negation scope.
    prefix = _NOT_ONLY_PATTERN.sub("", clause[:match.start()])
    suffix = clause[match.end():]
    negations = list(_NEGATION_PREFIX_PATTERN.finditer(prefix))
    if negations and not _POSITIVE_SCOPE_PATTERN.search(prefix[negations[-1].end():]):
        return True
    if _NEGATION_SUFFIX_PATTERN.search(suffix):
        return True
    return False


def _canonical_value(field: str, value: str) -> str:
    norm = re.sub(r"\s+", "", value).lower()
    if field == "logic_voltage":
        if norm in ("3.3v", "3v3"):
            return "3.3v"
        if norm in ("1.8v", "1v8"):
            return "1.8v"
        if norm.startswith("5v"):
            return "5v"
    if field == "power_input":
        if norm.endswith("vdc"):
            return norm[:-2]
    return norm


def _values_contradict(field: str, pos_val: str, exc_val: str) -> bool:
    p = _canonical_value(field, pos_val)
    e = _canonical_value(field, exc_val)
    if p == e:
        return True
    if field == "power_input" and {p, e} == {"usb", "usb_c"}:
        return True
    return False


class DeterministicRequirementExtractor:
    """Offline rule-based requirement extractor (no LLM calls)."""

    def extract(self, requirement: str) -> RequirementSpec:
        if not isinstance(requirement, str) or not requirement.strip():
            raise ValueError("Requirement must be a non-empty string")

        text = requirement.strip()
        lang = _detect_language(text)
        clauses = _split_clauses(text)
        stated: list[EvidenceItem] = []
        excluded: list[EvidenceItem] = []
        inferred: list[EvidenceItem] = []

        stated_seen: set[tuple[str, str]] = set()
        excluded_seen: set[tuple[str, str]] = set()

        def record(field: str, value: str, clause: str, match: re.Match[str]) -> None:
            canon = _canonical_value(field, value)
            if _is_negated_match(clause, match):
                key = (field, canon)
                if key not in excluded_seen:
                    excluded_seen.add(key)
                    excluded.append(EvidenceItem(
                        field=field,
                        value=value,
                        origin="user_stated",
                        evidence=clause,
                    ))
            else:
                key = (field, canon)
                if key not in stated_seen:
                    stated_seen.add(key)
                    stated.append(EvidenceItem(
                        field=field,
                        value=value,
                        origin="user_stated",
                        evidence=match.group(0),
                    ))

        for clause in clauses:
            # 1. Power input; a USB connector/data function alone is not a power source.
            data_only = bool(_USB_DATA_ONLY_PATTERN.search(clause))
            for label, pattern in _POWER_PATTERNS:
                for m in pattern.finditer(clause):
                    if label in ("usb", "usb_c") and data_only:
                        continue
                    val = label if label != "dc_voltage" else m.group(0).strip()
                    record("power_input", val, clause, m)
            if data_only:
                for m in _USB_TOKEN_PATTERN.finditer(clause):
                    record("interface", "USB_DATA", clause, m)

            # 2. Logic voltage
            for m in _LOGIC_VOLTAGE_PATTERN.finditer(clause):
                record("logic_voltage", m.group(0).strip(), clause, m)

            # 3. MCU / compute
            for _, pattern in _MCU_PATTERNS:
                for m in pattern.finditer(clause):
                    record("mcu_or_compute", m.group(0).strip(), clause, m)

            # 4. Sensors & core functions
            for label, pattern in _SENSOR_FUNCTION_PATTERNS:
                for m in pattern.finditer(clause):
                    record("functional_block", label, clause, m)

            # 5. External interfaces
            for label, pattern in _INTERFACE_PATTERNS:
                for m in pattern.finditer(clause):
                    record("interface", label, clause, m)

            # 6. Board dimensions
            for m in _DIMENSION_PATTERN.finditer(clause):
                record("board_dimensions_mm", f"{m.group(1)}x{m.group(2)}mm", clause, m)

            # 7. Layer count
            for m in _LAYER_PATTERN.finditer(clause):
                layers = m.group(1) or m.group(2)
                record("layer_count", layers, clause, m)

            # 8. Current / power budget
            for m in _CURRENT_POWER_PATTERN.finditer(clause):
                record("current_or_power_budget", m.group(0).strip(), clause, m)

            # 9. Operating temperature range
            for m in _TEMP_RANGE_PATTERN.finditer(clause):
                record("operating_temp_range", m.group(0).strip(), clause, m)

        stated_fields = {item.field for item in stated}
        power_hits = [item.value for item in stated if item.field == "power_input"]
        mcu_hits = [item.value for item in stated if item.field == "mcu_or_compute"]
        sensor_hits = [item.value for item in stated if item.field == "functional_block"]

        # Conflict & ambiguity detection (conservative: unresolved conflicts block readiness)
        conflicts: list[ConflictItem] = []
        questions: list[OpenQuestion] = []

        # (a) Direct contradiction: same field/value is both requested and excluded
        for pos in stated:
            for exc in excluded:
                if pos.field == exc.field and _values_contradict(pos.field, pos.value, exc.value):
                    conflicts.append(ConflictItem(
                        field=pos.field,
                        values=(pos.value, f"not:{exc.value}"),
                        reason=f"Contradictory requirement on {pos.field}: both requested and excluded.",
                        evidence=(pos.evidence, exc.evidence),
                    ))
                    questions.append(OpenQuestion(
                        id=f"q_conflict_{pos.field}_{len(conflicts)}",
                        field=pos.field,
                        question=_question_text(
                            lang,
                            f"需求中对 {pos.field} 存在冲突（同时包含“{pos.value}”与排除“{exc.value}”），请确认最终方案。",
                            f"Conflicting constraints detected for {pos.field} (both '{pos.value}' and excluding '{exc.value}'); confirm the intended requirement.",
                        ),
                        reason="Unresolved contradiction blocks schematic design.",
                        blocking=True,
                    ))

        # (b) Exclusive / ambiguous multi-value fields without explicit resolution
        exclusive_fields = (
            ("power_input", "Multiple distinct power inputs stated without priority/OR-ing specification."),
            ("logic_voltage", "Multiple logic voltage rails stated without domain/level-shifting specification."),
            ("layer_count", "Conflicting PCB layer counts specified."),
            ("board_dimensions_mm", "Conflicting PCB board dimensions specified."),
        )
        for field_name, reason in exclusive_fields:
            items = [item for item in stated if item.field == field_name]
            if len(items) > 1:
                vals = tuple(item.value for item in items)
                evs = tuple(item.evidence for item in items)
                normalized = {_canonical_value(field_name, value) for value in vals}
                if (field_name == "power_input" and normalized == {"usb_c", "5v"}
                        and not _ALTERNATIVE_PATTERN.search(text)):
                    # USB-C and its explicit 5 V input are complementary, not two supplies.
                    continue
                if field_name == "power_input" and _ALTERNATIVE_PATTERN.search(text):
                    reason = "Alternative power inputs require explicit user selection before design."
                conflicts.append(ConflictItem(
                    field=field_name,
                    values=vals,
                    reason=reason,
                    evidence=evs,
                ))
                questions.append(OpenQuestion(
                    id=f"q_ambiguous_{field_name}",
                    field=field_name,
                    question=_question_text(
                        lang,
                        f"检测到多个 {field_name} 约束（{', '.join(vals)}），请明确主用方案或双路/多域切换规则。",
                        f"Multiple {field_name} values detected ({', '.join(vals)}); confirm which applies or how they coexist.",
                    ),
                    reason=reason,
                    blocking=True,
                ))

        # Engineering inferences (strictly from non-excluded positive requirements)
        if ("usb" in power_hits or "usb_c" in power_hits) and "logic_voltage" not in stated_fields:
            inferred.append(EvidenceItem(
                field="voltage_regulation",
                value="5V USB input likely requires 3.3V LDO/buck regulator for typical MCU/sensor rails",
                origin="inferred",
                evidence="Derived from USB power input without explicit logic rail specification",
            ))

        if "usb_c" in power_hits:
            inferred.append(EvidenceItem(
                field="usb_c_cc_resistors",
                value="USB-C sink typically requires dual 5.1k CC pulldown resistors for 5V negotiation",
                origin="inferred",
                evidence="Derived from USB-C input mention",
            ))

        if (
            any(m.upper().startswith(("ESP32", "STM32", "RP2040", "NRF52")) for m in mcu_hits)
            and "logic_voltage" not in stated_fields
        ):
            inferred.append(EvidenceItem(
                field="expected_mcu_rail",
                value="Selected MCU family typically operates at 3.3V nominal",
                origin="inferred",
                evidence=f"Derived from MCU mention: {', '.join(mcu_hits)}",
            ))

        # Unknown mandatory constraints & open questions
        unknown_fields: list[str] = []

        checks: tuple[tuple[str, str, str, str, str, bool], ...] = (
            (
                "power_input",
                "q_power_input",
                "请确认供电方式与输入电压范围（例如 USB-C 5V、12V DC 或单节锂电池）。",
                "Confirm the power source and input voltage range (e.g. USB-C 5V, 12V DC, or 1S LiPo).",
                "Required to design input protection and power tree.",
                True,
            ),
            (
                "logic_voltage",
                "q_logic_voltage",
                "请确认板级主逻辑电平（如 3.3V 或 1.8V）及是否需要多电压域。",
                "Confirm the primary logic voltage rail (e.g. 3.3V or 1.8V) and any level-shifting domains.",
                "Required for regulator selection and I/O compatibility.",
                True,
            ),
            (
                "current_or_power_budget",
                "q_current_budget",
                "请确认峰值工作电流或功耗预算（如 500mA / 2A）。",
                "Confirm peak current draw or power budget (e.g. 500mA / 2A).",
                "Required for regulator sizing, trace width, and thermal margin.",
                True,
            ),
            (
                "mcu_or_compute",
                "q_mcu",
                "请确认目标主控芯片或计算平台（如 ESP32-S3、STM32、RP2040），或是否需要独立采集无主控方案。",
                "Confirm the target MCU/SoC (e.g. ESP32-S3, STM32, RP2040) or whether this is a hostless sensor module.",
                "Required for pinout, clock, boot/strap, and programming interface design.",
                True,
            ),
            (
                "interface",
                "q_interfaces",
                "请确认对外通信与调试接口（如 I2C、SPI、UART、SWD、USB 数据）。",
                "Confirm external communication and debug interfaces (e.g. I2C, SPI, UART, SWD, USB data).",
                "Required for connector selection, pull-ups, and ESD protection.",
                True,
            ),
            (
                "board_dimensions_mm",
                "q_dimensions",
                "请确认 PCB 外形尺寸、安装孔位置及外壳限高约束。",
                "Confirm PCB outline dimensions, mounting holes, and enclosure height limits.",
                "Required before placement and mechanical keepout definition.",
                False,
            ),
            (
                "layer_count",
                "q_layers",
                "请确认目标板层数与板厂工艺约束（如 2 层或 4 层标准工艺）。",
                "Confirm target PCB layer count and fabrication rules (e.g. 2-layer vs 4-layer).",
                "Required for impedance control, grounding strategy, and DRC rules.",
                False,
            ),
            (
                "operating_temp_range",
                "q_temp_range",
                "请确认目标工作温度范围与环境等级（消费级 0~70°C 或工业级 -40~85°C）。",
                "Confirm target operating temperature range (e.g. 0 to 70C commercial vs -40 to 85C industrial).",
                "Required for component rating and thermal derating.",
                False,
            ),
        )

        for field, qid, zh_q, en_q, reason, blocking in checks:
            if field not in stated_fields:
                unknown_fields.append(field)
                questions.append(OpenQuestion(
                    id=qid,
                    field=field,
                    question=_question_text(lang, zh_q, en_q),
                    reason=reason,
                    blocking=blocking,
                ))

        if sensor_hits:
            unknown_fields.append("measurement_accuracy_and_sampling_rate")
            questions.append(OpenQuestion(
                id="q_sensor_accuracy",
                field="measurement_accuracy_and_sampling_rate",
                question=_question_text(
                    lang,
                    "请确认传感器的测量精度、量程与采样率要求（如 ±0.1°C、10Hz）。",
                    "Confirm sensor accuracy, measurement range, and sampling rate requirements (e.g. +/-0.1C at 10Hz).",
                ),
                reason="Required to select verified sensor MPNs and analog/digital conditioning.",
                blocking=True,
            ))

        has_blocking = any(q.blocking for q in questions) or bool(conflicts)
        return RequirementSpec(
            schema_version=1,
            raw_requirement=text,
            language=lang,
            mode="deterministic_rule_baseline",
            user_stated=tuple(stated),
            inferred=tuple(inferred),
            unknown_fields=tuple(unknown_fields),
            open_questions=tuple(questions),
            ready_for_schematic=not has_blocking,
            excluded=tuple(excluded),
            conflicts=tuple(conflicts),
        )


def extract_requirements(requirement: str) -> RequirementSpec:
    """Convenience wrapper using DeterministicRequirementExtractor."""
    return DeterministicRequirementExtractor().extract(requirement)
