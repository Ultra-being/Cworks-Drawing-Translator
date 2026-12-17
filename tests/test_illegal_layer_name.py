import ezdxf
import pytest

from dxft import inventory, patch

BAD = "GAIKOU?"


def test_layer_name_with_question_mark_loads_and_keeps_its_name(tmp_path):
    doc = ezdxf.new("R2018")
    doc.modelspace().add_polyline2d([(0, 0), (1, 1)], dxfattribs={"layer": "GAIKOUX"})
    path = tmp_path / "a.dxf"
    doc.saveas(path)
    path.write_bytes(path.read_bytes().replace(b"GAIKOUX", BAD.encode()))

    loaded, _ = inventory.load(str(path))
    out = tmp_path / "b.dxf"
    loaded.saveas(out)

    again, _ = inventory.load(str(out))
    line = again.modelspace().query("POLYLINE").first
    assert line.dxf.layer == BAD
    assert line.seqend.dxf.layer == BAD


@pytest.mark.parametrize("version,encoding", [("R2018", "utf-8"), ("R2000", "cp932")])
def test_written_file_gets_names_autocad_accepts(tmp_path, version, encoding):
    doc = ezdxf.new(version)
    if encoding == "cp932":
        doc.encoding = encoding
    # "ポ" ends in the byte for "|" in Shift-JIS; it must not be read as one.
    doc.layers.add("ポンプ")
    doc.modelspace().add_line((0, 0), (1, 1), dxfattribs={"layer": "ポンプ"})
    doc.modelspace().add_line((0, 0), (1, 1), dxfattribs={"layer": "GAIKOUX"})
    path = tmp_path / "a.dxf"
    doc.saveas(path)
    path.write_bytes(path.read_bytes().replace(b"GAIKOUX", BAD.encode()))

    assert patch.legal_layer_names(str(path), encoding) == {BAD: "GAIKOU_"}
    again, _ = inventory.load(str(path))
    assert [e.dxf.layer for e in again.modelspace()] == ["ポンプ", "GAIKOU_"]
