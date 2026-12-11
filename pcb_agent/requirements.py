"""Deterministic bilingual (ZH/EN) hardware requirement extraction baseline.

Separates explicit user-stated requirements, engineering inferences, and
unknown constraints so missing values are never silently treated as false or zero.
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

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "raw_requirement": self.raw_requirement,
            "language": self.language,
            "mode": self.mode,
            "user_stated": [item.to_dict() for item in self.user_stated],
            "inferred": [item.to_dict() for item in self.inferred],
            "unknown_fields": list(self.unknown_fields),
            "open_questions": [q.to_dict() for q in self.open_questions],
            "ready_for_schematic": self.ready_for_schematic,
        }


class RequirementExtractor(Protocol):
    def extract(self, requirement: str) -> RequirementSpec: ...


_POWER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("usb_c", re.compile(r"(?:USB[\s-]*C|Type[\s-]*C)", re.IGNORECASE)),
    ("usb", re.compile(r"\bUSB\b|USB(?=\s*供电|接口|电源)", re.IGNORECASE)),
    ("poe", re.compile(r"\bPoE\b|以太网供电", re.IGNORECASE)),
    ("battery_lipo", re.compile(r"\bLi[\s-]?Po\b|\b18650\b|锂电池|电池供电|battery", re.IGNORECASE)),
    ("dc_voltage", re.compile(r"\b(?:5|9|12|15|24|48)\s*V(?:\s*DC)?\b", re.IGNORECASE)),
)

_LOGIC_VOLTAGE_PATTERN = re.compile(
    r"(?:\b3\.3\s*V\b|\b3V3\b|\b1\.8\s*V\b|\b1V8\b|\b5\s*V\s*(?:logic|逻辑))",
    re.IGNORECASE,
)

_MCU_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ESP32-S3", re.compile(r"\bESP32[\s-]*S3\b", re.IGNORECASE)),
    ("ESP32-C3", re.compile(r"\bESP32[\s-]*C3\b", re.IGNORECASE)),
    ("ESP32", re.compile(r"\bESP32\b(?!\s*[-_]?[SC]\d)", re.IGNORECASE)),
    ("STM32", re.compile(r"\bSTM32[A-Z0-9]*\b", re.IGNORECASE)),
    ("RP2040", re.compile(r"\bRP2040\b", re.IGNORECASE)),
    ("nRF52", re.compile(r"\bnRF52\d*\b", re.IGNORECASE)),
)

_SENSOR_FUNCTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("temperature_sensing", re.compile(r"温度|测温|temperature|thermal|NTC|PT100|TMP\d+|SHT\d+", re.IGNORECASE)),
    ("humidity_sensing", re.compile(r"湿度|humidity|SHT\d+", re.IGNORECASE)),
    ("imu_motion", re.compile(r"\bIMU\b|陀螺仪|加速度|accelerometer|gyroscope", re.IGNORECASE)),
    ("pressure_sensing", re.compile(r"气压|压力传感器|pressure\s+sensor|barometer", re.IGNORECASE)),
    ("motor_control", re.compile(r"电机|步进|无刷|motor|stepper|BLDC", re.IGNORECASE)),
    ("relay_switching", re.compile(r"继电器|relay", re.IGNORECASE)),
)

_INTERFACE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("I2C", re.compile(r"\bI2C\b|\bIIC\b", re.IGNORECASE)),
    ("SPI", re.compile(r"\bSPI\b", re.IGNORECASE)),
    ("UART", re.compile(r"\bUART\b|串口", re.IGNORECASE)),
    ("RS485", re.compile(r"\bRS[\s-]?485\b", re.IGNORECASE)),
    ("CAN", re.compile(r"\bCAN(?:\s*FD)?\b", re.IGNORECASE)),
    ("Wi-Fi", re.compile(r"\bWi[\s-]?Fi\b", re.IGNORECASE)),
    ("BLE", re.compile(r"\bBLE\b|蓝牙|Bluetooth", re.IGNORECASE)),
    ("Ethernet", re.compile(r"\bEthernet\b|以太网", re.IGNORECASE)),
)

_DIMENSION_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[xX×*]\s*(\d+(?:\.\d+)?)\s*mm",
    re.IGNORECASE,
)

_LAYER_PATTERN = re.compile(
    r"(?:([2468])\s*层|\b([2468])\s*[-\s]?layer(?:s)?\b)",
    re.IGNORECASE,
)

_CURRENT_POWER_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mA|A|mW|W)\b",
    re.IGNORECASE,
)

_TEMP_RANGE_PATTERN = re.compile(
    r"(?:-?\d+\s*(?:~|～|到|to)\s*\+?\d+\s*(?:°C|℃|C)\b|工业级|车规级|industrial\s+grade|automotive\s+grade)",
    re.IGNORECASE,
)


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


class DeterministicRequirementExtractor:
    """Offline rule-based requirement extractor (no LLM calls)."""

    def extract(self, requirement: str) -> RequirementSpec:
        if not isinstance(requirement, str) or not requirement.strip():
            raise ValueError("Requirement must be a non-empty string")

        text = requirement.strip()
        lang = _detect_language(text)
        stated: list[EvidenceItem] = []
        inferred: list[EvidenceItem] = []

        # 1. Power input
        power_hits: list[str] = []
        for label, pattern in _POWER_PATTERNS:
            m = pattern.search(text)
            if m:
                power_hits.append(label)
                stated.append(EvidenceItem(
                    field="power_input",
                    value=label if label != "dc_voltage" else m.group(0).strip(),
                    origin="user_stated",
                    evidence=m.group(0),
                ))

        # 2. Logic voltage
        m_lv = _LOGIC_VOLTAGE_PATTERN.search(text)
        if m_lv:
            stated.append(EvidenceItem(
                field="logic_voltage",
                value=m_lv.group(0).strip(),
                origin="user_stated",
                evidence=m_lv.group(0),
            ))

        # 3. MCU / compute
        mcu_hits: list[str] = []
        for label, pattern in _MCU_PATTERNS:
            m = pattern.search(text)
            if m:
                mcu_hits.append(label)
                stated.append(EvidenceItem(
                    field="mcu_or_compute",
                    value=m.group(0).strip(),
                    origin="user_stated",
                    evidence=m.group(0),
                ))

        # 4. Sensors & core functions
        sensor_hits: list[str] = []
        for label, pattern in _SENSOR_FUNCTION_PATTERNS:
            m = pattern.search(text)
            if m:
                sensor_hits.append(label)
                stated.append(EvidenceItem(
                    field="functional_block",
                    value=label,
                    origin="user_stated",
                    evidence=m.group(0),
                ))

        # 5. External interfaces
        for label, pattern in _INTERFACE_PATTERNS:
            m = pattern.search(text)
            if m:
                stated.append(EvidenceItem(
                    field="interface",
                    value=label,
                    origin="user_stated",
                    evidence=m.group(0),
                ))

        # 6. Board dimensions
        m_dim = _DIMENSION_PATTERN.search(text)
        if m_dim:
            stated.append(EvidenceItem(
                field="board_dimensions_mm",
                value=f"{m_dim.group(1)}x{m_dim.group(2)}mm",
                origin="user_stated",
                evidence=m_dim.group(0),
            ))

        # 7. Layer count
        m_layer = _LAYER_PATTERN.search(text)
        if m_layer:
            layers = m_layer.group(1) or m_layer.group(2)
            stated.append(EvidenceItem(
                field="layer_count",
                value=layers,
                origin="user_stated",
                evidence=m_layer.group(0),
            ))

        # 8. Current / power budget
        m_curr = _CURRENT_POWER_PATTERN.search(text)
        if m_curr:
            stated.append(EvidenceItem(
                field="current_or_power_budget",
                value=m_curr.group(0).strip(),
                origin="user_stated",
                evidence=m_curr.group(0),
            ))

        # 9. Operating temperature range
        m_temp = _TEMP_RANGE_PATTERN.search(text)
        if m_temp:
            stated.append(EvidenceItem(
                field="operating_temp_range",
                value=m_temp.group(0).strip(),
                origin="user_stated",
                evidence=m_temp.group(0),
            ))

        stated_fields = {item.field for item in stated}

        # Engineering inferences (strictly separated from user_stated)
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

        if any(m in ("ESP32", "ESP32-S3", "ESP32-C3", "STM32", "RP2040", "nRF52") for m in mcu_hits) and "logic_voltage" not in stated_fields:
            inferred.append(EvidenceItem(
                field="expected_mcu_rail",
                value="Selected MCU family typically operates at 3.3V nominal",
                origin="inferred",
                evidence=f"Derived from MCU mention: {', '.join(mcu_hits)}",
            ))

        # Unknown mandatory constraints & open questions
        unknown_fields: list[str] = []
        questions: list[OpenQuestion] = []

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

        has_blocking = any(q.blocking for q in questions)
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
        )


def extract_requirements(requirement: str) -> RequirementSpec:
    """Convenience wrapper using DeterministicRequirementExtractor."""
    return DeterministicRequirementExtractor().extract(requirement)
