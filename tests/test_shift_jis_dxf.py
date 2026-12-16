"""An R12 DXF with Shift-JIS layer names and no $DWGCODEPAGE must open, measure
and save back with the layer names unchanged. Before the fix ezdxf read it as
Windows-1252 and the geometry check died with "surrogates not allowed"."""
import tempfile
from pathlib import Path

from dxft import inventory, patch

LAYER = "実線_平面図"


def _r12(layer_bytes: bytes, text: bytes = b"\x8e\xc0\x90\xfc") -> bytes:
    rows = [b"0", b"SECTION", b"2", b"HEADER", b"9", b"$ACADVER", b"1", b"AC1009", b"0", b"ENDSEC",
            b"0", b"SECTION", b"2", b"TABLES", b"0", b"TABLE", b"2", b"LAYER", b"70", b"1",
            b"0", b"LAYER", b"2", layer_bytes, b"70", b"0", b"62", b"7", b"6", b"CONTINUOUS",
            b"0", b"ENDTAB", b"0", b"ENDSEC",
            b"0", b"SECTION", b"2", b"ENTITIES",
            b"0", b"LINE", b"8", layer_bytes, b"10", b"0", b"20", b"0", b"11", b"10", b"21", b"10",
            b"0", b"TEXT", b"8", layer_bytes, b"10", b"1", b"20", b"1", b"40", b"2.5", b"1", text,
            b"0", b"ENDSEC", b"0", b"EOF"]
    return b"\r\n".join(rows) + b"\r\n"


def test_shift_jis_layer_names_open_and_survive_a_save():
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d, "in.dxf"), Path(d, "out.dxf")
        src.write_bytes(_r12(LAYER.encode("cp932")))
        doc, _ = inventory.load(str(src))
        assert LAYER in [l.dxf.name for l in doc.layers]
        patch.measure_doc(doc)  # used to raise UnicodeEncodeError
        patch.save(doc, str(out))
        assert LAYER.encode("cp932") in out.read_bytes()


def test_plain_ascii_r12_is_left_alone():
    with tempfile.TemporaryDirectory() as d:
        src = Path(d, "in.dxf")
        src.write_bytes(_r12(b"WALLS", b"wall"))
        assert inventory._declare_shift_jis_if_undeclared(str(src)) is None
