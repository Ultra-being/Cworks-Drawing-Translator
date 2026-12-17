import ezdxf

from dxft import inventory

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
