"""Minimal sourced component knowledge for the approved low-voltage experiment."""

SCHEMA = "r07-low-voltage-knowledge/v1"
PARTS = {
    "B2B-XH-A": {
        "role": "dc_input",
        "symbol": "Connector_Generic:Conn_01x02",
        "footprint": "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
        "value": "B2B-XH-A",
        "pins": {"1": "positive", "2": "return"},
        "source": "https://www.jst-mfg.com/product/pdf/eng/eXH.pdf",
        "source_revision": "eXH",
        "evidence_level": "DATASHEET_GEOMETRY",
        "verification": "PHYSICAL_ASSEMBLY_UNKNOWN",
    },
    "RC1206FR-07330RL": {
        "role": "current_limiting_resistor",
        "symbol": "Device:R",
        "footprint": "Resistor_SMD:R_1206_3216Metric",
        "value": "330",
        "pins": {"1": "passive", "2": "passive"},
        "resistance_ohm": 330.0,
        "tolerance": 0.01,
        "tcr_absolute_per_c": 0.0001,
        "power_w": 0.25,
        "source": "https://yageogroup.com/component-documentation/download/specsheet/RC1206FR-07330RL",
        "source_revision": "manufacturer single-MPN sheet p.1 and RC series sheet",
        "evidence_level": "DATASHEET_LIMIT_PLUS_FIRST_PRINCIPLES",
        "verification": "THEORY_ONLY",
    },
    "WP7113ID": {
        "role": "red_status_led",
        "symbol": "Device:LED",
        "footprint": "LED_THT:LED_D5.0mm",
        "value": "LED_RED",
        "pins": {"1": "cathode", "2": "anode"},
        "vf_typical_v_at_10ma_25c": 1.9,
        "vf_max_v_at_10ma_25c": 2.3,
        "vf_temperature_coefficient_characteristic_v_per_c": -0.0019,
        "absolute_max_forward_current_a": 0.030,
        "absolute_max_power_w": 0.075,
        "absolute_max_reverse_v": 5.0,
        "absolute_max_junction_c": 125.0,
        "rth_ja_c_per_w": 560.0,
        "source": "https://www.kingbrightusa.com/images/catalog/spec/wp7113id.pdf",
        "source_revision": "V14A pp.1-3",
        "evidence_level": "DATASHEET_LIMIT_PLUS_CHARACTERISTIC",
        "verification": "FULL_TEMPERATURE_AND_OPTICS_UNKNOWN",
    },
}


def electrical_budget():
    """Return the corrected Rmax and conservative/characteristic-only budgets."""
    nominal = PARTS["RC1206FR-07330RL"]["resistance_ohm"]
    tolerance = PARTS["RC1206FR-07330RL"]["tolerance"]
    tcr = PARTS["RC1206FR-07330RL"]["tcr_absolute_per_c"]
    rmin_50 = nominal * (1 - tolerance) * (1 - tcr * 25)
    rmax_0 = nominal * (1 + tolerance) * (1 + tcr * 25)
    rmax_50 = nominal * (1 + tolerance) * (1 + tcr * 25)
    vf50_characteristic = 2.3 - 0.0019 * (50 - 25)
    return {
        "rmin_50c_ohm": rmin_50,
        "rmax_0c_ohm": rmax_0,
        "rmax_50c_ohm": rmax_50,
        "maximum_current_ma_with_vf_between_zero_and_supply": 5.25 / rmin_50 * 1000,
        "maximum_resistor_power_mw": 5.25 ** 2 / rmin_50 * 1000,
        "maximum_led_power_mw_by_power_transfer_bound": 5.25 ** 2 / (4 * rmin_50) * 1000,
        "current_estimate_0c_ma": (4.75 - (2.3 - 0.0019 * (0 - 25))) / rmax_0 * 1000,
        "current_estimate_50c_ma": (4.75 - vf50_characteristic) / rmax_50 * 1000,
        "current_estimates_evidence": "CHARACTERISTIC_ONLY_NOT_GUARANTEED_LIMITS",
        "self_heating": "UNKNOWN",
        "brightness_acceptance": "UNKNOWN",
    }


CONSTRAINTS = {
    "schema": "r07-dual-led-constraints/v1",
    "knowledge_schema": SCHEMA,
    "supply_v": {"nominal": 5.0, "min": 4.75, "max": 5.25},
    "ambient_c": {"min": 0, "max": 50},
    "copper_layers": 2,
    "branch_count": 2,
    "application": "two_independent_red_status_indicators",
    "reverse_connection": "forbidden",
    "input": "shared_correct_polarity_two_pin_dc",
    "current_limiting": "one_series_resistor_per_branch",
    "unknowns": ["minimum_brightness_acceptance", "physical_thermal_and_optical_measurements",
                 "finished_hole_process_and_assembly", "harness_and_physical_polarity"],
    "production_ready": False,
}
