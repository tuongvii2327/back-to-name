"""Drawing and export helpers for the app: SVG of a layout and a simple DXF for the cutting room."""

import colorsys
import html


def setColor(set_id):
    hue = (set_id * 0.618033988749895) % 1.0
    r, g, b = colorsys.hls_to_rgb(hue, 0.55, 0.55)
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


def layoutSvg(problem_json, solution, width_px=1200):
    """SVG of the fabric with every placed piece coloured by set. The y axis is flipped (y_svg = W - y)."""
    length, width = problem_json["L"], problem_json["W"]
    radius = {p["id"]: p.get("radius") for p in problem_json["pieces"]}
    scale = width_px / length
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_px}" height="{width * scale:.0f}" '
        f'viewBox="0 0 {length} {width}" style="background:#fafafa;border:1px solid #888">'
    ]
    for item in solution.get("placements", []):
        color = setColor(int(item["set_id"]))
        tip = html.escape(f"set {item['set_id']} · {item['piece_id']}")
        if "center" in item:
            cx, cy = item["center"]
            r = radius.get(item["piece_id"]) or 1
            parts.append(
                f'<circle cx="{cx:.3f}" cy="{width - cy:.3f}" r="{r}" fill="{color}" stroke="#333" '
                f'stroke-width="0.6"><title>{tip}</title></circle>'
            )
        else:
            pts = " ".join(f"{x:.3f},{width - y:.3f}" for x, y in item["vertices"])
            parts.append(
                f'<polygon points="{pts}" fill="{color}" stroke="#333" stroke-width="0.6"><title>{tip}</title></polygon>'
            )
    parts.append("</svg>")
    return "\n".join(parts)


def layoutDxf(problem_json, solution):
    """Minimal ASCII DXF (R12 entities): the fabric outline, one closed polyline or circle per piece."""
    radius = {p["id"]: p.get("radius") for p in problem_json["pieces"]}
    out = ["0", "SECTION", "2", "ENTITIES"]

    def poly(points, layer):
        out.extend(["0", "POLYLINE", "8", layer, "66", "1", "70", "1"])
        for x, y in points:
            out.extend(["0", "VERTEX", "8", layer, "10", f"{x:.6f}", "20", f"{y:.6f}"])
        out.extend(["0", "SEQEND"])

    length, width = problem_json["L"], problem_json["W"]
    poly([(0, 0), (length, 0), (length, width), (0, width)], "FABRIC")
    for item in solution.get("placements", []):
        layer = f"SET_{item['set_id']}"
        if "center" in item:
            cx, cy = item["center"]
            out.extend(["0", "CIRCLE", "8", layer, "10", f"{cx:.6f}", "20", f"{cy:.6f}", "40", str(radius[item["piece_id"]])])
        else:
            poly(item["vertices"], layer)
    out.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(out) + "\n"


def pieceBounds(problem_json, item):
    radius = {p["id"]: p.get("radius") for p in problem_json["pieces"]}
    if "center" in item:
        cx, cy = item["center"]
        r = radius.get(item["piece_id"]) or 1
        return cx - r, cy - r, cx + r, cy + r
    xs = [v[0] for v in item["vertices"]]
    ys = [v[1] for v in item["vertices"]]
    return min(xs), min(ys), max(xs), max(ys)


def interactiveSvg(problem_json, solution, highlight=(), focus=None, height_px=380):
    """HTML: the layout SVG with mouse-wheel zoom and drag pan. `highlight` = placement indices drawn in red;
    `focus` = (minx, miny, maxx, maxy) in fabric mm to zoom to (y up, flipped for SVG)."""
    width = problem_json["W"]
    svg = layoutSvg(problem_json, solution)
    marks = []
    for i in highlight:
        item = solution["placements"][i]
        x0, y0, x1, y1 = pieceBounds(problem_json, item)
        marks.append(
            f'<rect x="{x0:.3f}" y="{width - y1:.3f}" width="{x1 - x0:.3f}" height="{y1 - y0:.3f}" fill="none" '
            f'stroke="red" stroke-width="3" vector-effect="non-scaling-stroke"/>'
        )
    svg = svg.replace("</svg>", "".join(marks) + "</svg>")
    if focus:
        x0, y0, x1, y1 = focus
        pad = max(x1 - x0, y1 - y0) * 0.6 + 20
        view = f"{x0 - pad:.1f} {width - y1 - pad:.1f} {x1 - x0 + 2 * pad:.1f} {y1 - y0 + 2 * pad:.1f}"
    else:
        view = f"0 0 {problem_json['L']} {width}"
    svg = svg.replace('<svg xmlns="http://www.w3.org/2000/svg"', '<svg id="lay" xmlns="http://www.w3.org/2000/svg"', 1)
    svg = svg.replace(f'viewBox="0 0 {problem_json["L"]} {width}"', f'viewBox="{view}"', 1)
    script = """
<script>
const s = document.getElementById('lay');
s.setAttribute('width', '100%'); s.setAttribute('height', '%HEIGHT%px');
let vb = s.getAttribute('viewBox').split(' ').map(Number), drag = null;
const set = () => s.setAttribute('viewBox', vb.join(' '));
s.addEventListener('wheel', e => { e.preventDefault();
  const r = s.getBoundingClientRect(), k = e.deltaY > 0 ? 1.2 : 1 / 1.2;
  const mx = vb[0] + (e.clientX - r.left) / r.width * vb[2], my = vb[1] + (e.clientY - r.top) / r.height * vb[3];
  vb = [mx - (mx - vb[0]) * k, my - (my - vb[1]) * k, vb[2] * k, vb[3] * k]; set(); }, {passive: false});
s.addEventListener('mousedown', e => drag = [e.clientX, e.clientY, vb[0], vb[1]]);
window.addEventListener('mouseup', () => drag = null);
window.addEventListener('mousemove', e => { if (!drag) return; const r = s.getBoundingClientRect();
  vb[0] = drag[2] - (e.clientX - drag[0]) / r.width * vb[2];
  vb[1] = drag[3] - (e.clientY - drag[1]) / r.height * vb[3]; set(); });
</script>
<div style="font:12px sans-serif;color:#666">Lăn chuột để zoom, kéo để di chuyển, rê chuột lên mảnh để xem bộ / mảnh.</div>
""".replace("%HEIGHT%", str(height_px))
    return svg + script
