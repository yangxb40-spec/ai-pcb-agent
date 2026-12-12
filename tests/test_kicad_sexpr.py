import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pcb_agent.ingest.kicad_sexpr import (
    CONNECTIVITY_STATUS,
    KiCadLimitError,
    KiCadParseError,
    ParseLimits,
    parse_kicad_schematic_metadata,
    parse_sexpr,
)


class KiCadSExprTests(unittest.TestCase):
    def _fixture_path(self) -> Path:
        return Path(__file__).resolve().parent / "fixtures/minimal_valid.kicad_sch"

    def test_parse_sexpr_basic_and_escapes(self):
        ast = parse_sexpr('(kicad_sch (property "Note" "line1\\n\\"quoted\\""))')
        self.assertEqual(ast[0], "kicad_sch")
        self.assertEqual(ast[1], ["property", "Note", 'line1\n"quoted"'])

    def test_parse_sexpr_malformed_inputs(self):
        for bad in ("", "   ", "(a (b)", "(a))", "atom", "(a) (b)", '(a "unterminated)'):
            with self.subTest(bad=bad):
                with self.assertRaises(KiCadParseError):
                    parse_sexpr(bad)

    def test_parse_limits_depth_nodes_and_file_size(self):
        deep = "(" * 10 + "a" + ")" * 10
        with self.assertRaises(KiCadLimitError):
            parse_sexpr(deep, limits=ParseLimits(max_depth=5))

        wide = "(" + " ".join(["x"] * 20) + ")"
        with self.assertRaises(KiCadLimitError):
            parse_sexpr(wide, limits=ParseLimits(max_nodes=10))

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "oversize.kicad_sch"
            p.write_text("(kicad_sch " + "a " * 100 + ")", encoding="utf-8")
            with self.assertRaises(KiCadLimitError):
                parse_kicad_schematic_metadata(p, limits=ParseLimits(max_file_bytes=32))

    def test_file_size_exact_limit_and_limit_plus_one(self):
        payload = b'(kicad_sch (version 20231120) (generator "eeschema"))'
        exact_size = len(payload)

        with tempfile.TemporaryDirectory() as tmp:
            exact_path = Path(tmp) / "exact.kicad_sch"
            exact_path.write_bytes(payload)
            meta = parse_kicad_schematic_metadata(
                exact_path, limits=ParseLimits(max_file_bytes=exact_size)
            )
            self.assertEqual(meta.provenance.size_bytes, exact_size)
            self.assertEqual(meta.provenance.sha256, hashlib.sha256(payload).hexdigest())

            plus_one_path = Path(tmp) / "plus_one.kicad_sch"
            plus_one_path.write_bytes(payload + b" ")
            with self.assertRaises(KiCadLimitError):
                parse_kicad_schematic_metadata(
                    plus_one_path, limits=ParseLimits(max_file_bytes=exact_size)
                )

    def test_bounded_read_enforced_before_full_file_load(self):
        payload = b'(kicad_sch (version 20231120))'
        limit = 16
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "too_big.kicad_sch"
            p.write_bytes(payload)
            # Ensure fast-fail via stat() rejects before even opening the file
            with patch.object(Path, "open", side_effect=AssertionError("Should not open oversized file")):
                with self.assertRaises(KiCadLimitError):
                    parse_kicad_schematic_metadata(p, limits=ParseLimits(max_file_bytes=limit))

            # Also verify bounded read(limit + 1) when stat() reports a smaller size (TOCTOU/growing file)
            read_sizes: list[int] = []
            real_open = Path.open

            class _SpyFile:
                def __init__(self, inner):
                    self._inner = inner

                def __enter__(self):
                    self._inner.__enter__()
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return self._inner.__exit__(exc_type, exc, tb)

                def read(self, size=-1):
                    read_sizes.append(size)
                    return self._inner.read(size)

            class _FakeStat:
                st_size = 0

            with patch.object(Path, "stat", return_value=_FakeStat()):
                with patch.object(Path, "open", lambda self, *a, **kw: _SpyFile(real_open(self, *a, **kw))):
                    with self.assertRaises(KiCadLimitError):
                        parse_kicad_schematic_metadata(p, limits=ParseLimits(max_file_bytes=limit))
            self.assertEqual(read_sizes, [limit + 1])

    def test_parse_minimal_valid_schematic_fixture(self):
        path = self._fixture_path()
        expected_sha = hashlib.sha256(path.read_bytes()).hexdigest()

        meta = parse_kicad_schematic_metadata(path)
        self.assertEqual(meta.provenance.sha256, expected_sha)
        self.assertEqual(meta.provenance.origin, "parsed_fact")
        self.assertEqual(meta.kicad_version, "20231120")
        self.assertEqual(meta.generator, "eeschema")
        self.assertEqual(meta.paper, "A4")

        # Must extract top-level symbol instances only (skipping lib_symbols definitions)
        self.assertEqual(len(meta.symbols), 2)
        r1, u1 = meta.symbols
        self.assertEqual(r1.reference, "R1")
        self.assertEqual(r1.value, "10k")
        self.assertEqual(r1.footprint, "Resistor_SMD:R_0603_1608Metric")
        self.assertEqual(r1.pin_numbers, ("1", "2"))
        self.assertIs(r1.in_bom, True)
        self.assertIs(r1.dnp, False)
        self.assertEqual(dict(r1.properties)["MPN"], "RC0603FR-0710KL")

        self.assertEqual(u1.reference, "U1")
        self.assertIs(u1.dnp, True)
        self.assertEqual(dict(u1.properties)["Note"], 'Escaped "quote" test')
        self.assertEqual(u1.pin_numbers, ("1", "2", "3"))

        # Explicit annotations & sheet references
        self.assertEqual(meta.labels, ("I2C_SDA", "I2C_SCL"))
        self.assertEqual(meta.global_labels, ("3V3",))
        self.assertEqual(meta.hierarchical_labels, ("TEMP_ALERT",))
        self.assertEqual(meta.no_connect_count, 1)
        self.assertEqual(len(meta.sheets), 1)
        self.assertEqual(meta.sheets[0].sheet_name, "Power")
        self.assertEqual(meta.sheets[0].sheet_file, "power.kicad_sch")

        # Explicit netlist boundary: never guesses nets from geometry
        self.assertEqual(meta.connectivity_status, CONNECTIVITY_STATUS)
        payload = meta.to_dict()
        self.assertNotIn("nets", payload)
        self.assertEqual(payload["connectivity_status"], CONNECTIVITY_STATUS)

    def test_reject_non_schematic_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "board.kicad_pcb"
            p.write_text('(kicad_pcb (version 20240108))', encoding="utf-8")
            with self.assertRaises(KiCadParseError):
                parse_kicad_schematic_metadata(p)


if __name__ == "__main__":
    unittest.main()
