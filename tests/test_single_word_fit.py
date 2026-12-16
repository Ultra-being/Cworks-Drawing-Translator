"""A single English word cannot be wrapped, so it has to be narrowed. Before the
fix it counted as "one line, fits" at full width and ran through the cell wall:
"Relocation" into the next column of a Japanese specification table."""
from dxft import layout


def test_a_single_long_word_is_narrowed():
    room = layout.em_width("Relocation") * 0.7
    lines, wf, overflow = layout.wrap_best("Relocation", room, room, 1, False)
    assert lines == ["Relocation"] and wf <= 0.7 and not overflow


def test_a_word_too_long_even_at_the_narrowest_is_reported():
    room = layout.em_width("Relocation") * 0.3
    assert layout.wrap_best("Relocation", room, room, 1, False)[2]


def test_a_word_that_fits_is_left_alone():
    room = layout.em_width("Road") + 1
    assert layout.wrap_best("Road", room, room, 1, False)[1:] == (1.0, False)
