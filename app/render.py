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
