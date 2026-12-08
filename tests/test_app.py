"""App helpers: SVG and DXF export (the Streamlit page itself needs the app group)."""

from app.render import layoutDxf, layoutSvg

DATA = {
    "L": 100,
    "W": 50,
    "pieces": [
        {"id": "sq", "quantity": 1, "vertices": [[0, 0], [10, 0], [10, 10], [0, 10]]},
        {"id": "c", "quantity": 1, "radius": 3},
    ],
}
SOLUTION = {
    "placements": [
        {"set_id": 0, "piece_id": "sq", "vertices": [[0, 0], [10, 0], [10, 10], [0, 10]]},
        {"set_id": 0, "piece_id": "c", "center": [20, 20]},
    ]
}


def test_svg_flips_y_axis():
    svg = layoutSvg(DATA, SOLUTION)
    assert "0.000,50.000" in svg  # (0, 0) drawn at the bottom
    assert 'cy="30.000"' in svg


def test_dxf_has_entities():
    dxf = layoutDxf(DATA, SOLUTION)
    assert dxf.count("POLYLINE") == 2 and "CIRCLE" in dxf and dxf.rstrip().endswith("EOF")


def test_interactive_svg_focus_and_highlight():
    from app.render import interactiveSvg

    html = interactiveSvg(DATA, SOLUTION, highlight=[0], focus=(0, 0, 10, 10))
    assert 'id="lay"' in html and 'stroke="red"' in html and "addEventListener('wheel'" in html
    assert 'viewBox="0 0 100 50"' not in html
