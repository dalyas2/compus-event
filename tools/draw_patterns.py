"""Draws the geometric covers with Hankin's polygons-in-contact method.

Usage: python tools/draw_patterns.py static/img/covers

Each category uses its own tiling; three crops keep neighbouring cards distinct.
"""
import math
import os
import sys

WIDTH, HEIGHT = 800, 600
BRASS = "#dcbf7c"


def polygon(cx, cy, sides, edge, rotation):
    radius = edge / (2 * math.sin(math.pi / sides))
    return [
        (
            cx + radius * math.cos(rotation + 2 * math.pi * i / sides),
            cy + radius * math.sin(rotation + 2 * math.pi * i / sides),
        )
        for i in range(sides)
    ]


def strapwork(points, angle):
    """Join neighbouring edge midpoints with rays that leave each edge at one angle."""
    sides = len(points)
    cx = sum(x for x, _ in points) / sides
    cy = sum(y for _, y in points) / sides
    path = ""
    for i in range(sides):
        a, b, c = points[i], points[(i + 1) % sides], points[(i + 2) % sides]
        m1 = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        m2 = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
        half = math.hypot(b[0] - m1[0], b[1] - m1[1])
        ux, uy = (b[0] - m1[0]) / half, (b[1] - m1[1]) / half
        nx, ny = -uy, ux
        if (cx - m1[0]) * nx + (cy - m1[1]) * ny < 0:
            nx, ny = -nx, -ny
        # Both rays meet on the bisector through the shared corner b.
        interior = math.pi * (sides - 2) / sides
        length = half * math.sin(interior / 2) / math.sin(interior / 2 + angle)
        px = m1[0] + length * (ux * math.cos(angle) + nx * math.sin(angle))
        py = m1[1] + length * (uy * math.cos(angle) + ny * math.sin(angle))
        path += f"M{m1[0]:.1f} {m1[1]:.1f}L{px:.1f} {py:.1f} {m2[0]:.1f} {m2[1]:.1f}"
    return path


def medallion(points):
    """Set a small star polygon in the open centre of a large polygon."""
    sides = len(points)
    if sides < 8:
        return ""
    cx = sum(x for x, _ in points) / sides
    cy = sum(y for _, y in points) / sides
    radius = math.hypot(points[0][0] - cx, points[0][1] - cy) * 0.4
    path = ""
    for skip in (sides // 2 - 1, sides // 2 - 2):
        for i in range(sides):
            a = 2 * math.pi * i / sides
            b = 2 * math.pi * (i + skip) / sides
            path += (
                f"M{cx + radius * math.cos(a):.1f} {cy + radius * math.sin(a):.1f}"
                f"L{cx + radius * math.cos(b):.1f} {cy + radius * math.sin(b):.1f}"
            )
    return path


def lattice(kind, edge, width, height, x0=0.0, y0=0.0):
    """Yield the polygons of a uniform tiling that cover the given area."""
    if kind == "4.8.8":
        step = edge * (1 + math.sqrt(2))
        reach = int(max(width, height) / step) + 2
        for i in range(-reach, reach + 1):
            for j in range(-reach, reach + 1):
                x, y = x0 + i * step, y0 + j * step
                yield polygon(x, y, 8, edge, math.pi / 8)
                yield polygon(x + step / 2, y + step / 2, 4, edge, 0)
        return
    apothem = edge / (2 * math.tan(math.pi / 12))
    step = {
        "3.12.12": 2 * apothem,
        "4.6.12": 2 * apothem + edge,
        "6.6.6": edge * math.sqrt(3),
    }[kind]
    row = step * math.sqrt(3) / 2
    reach = int(max(width, height) / row) + 3
    for j in range(-reach, reach + 1):
        for i in range(-reach, reach + 1):
            x, y = x0 + (i + (j % 2) / 2) * step, y0 + j * row
            if kind == "6.6.6":
                yield polygon(x, y, 6, edge, math.pi / 6)
                continue
            yield polygon(x, y, 12, edge, math.pi / 12)
            for side in (1, -1):
                tx, ty = x + step / 2, y + side * row / 3
                if kind == "3.12.12":
                    yield polygon(tx, ty, 3, edge, side * math.pi / 2)
                else:
                    yield polygon(tx, ty, 6, edge, 0)
            if kind == "4.6.12":
                for turn in (0, math.pi / 3, 2 * math.pi / 3):
                    yield polygon(
                        x + step / 2 * math.cos(turn),
                        y + step / 2 * math.sin(turn),
                        4,
                        edge,
                        turn + math.pi / 4,
                    )


COVERS = {
    # name: tiling, edge, contact angle in degrees, light and dark ground
    "workshop": ("4.8.8", 78, 67.5, "#2f5d8c", "#0d2038"),
    "seminar": ("3.12.12", 66, 60, "#1c7370", "#062b2d"),
    "competition": ("4.6.12", 56, 60, "#93354a", "#320d19"),
    "visit": ("6.6.6", 92, 60, "#4d7455", "#15291c"),
    "other": ("4.8.8", 84, 45, "#6a5690", "#201733"),
}
CROPS = ((400, 300, 0.32), (150, 420, 0.72), (640, 130, 0.5))


def bands(path, ground, width):
    """Draw a strap as two parallel hairlines."""
    return (
        f'<path d="{path}" stroke="{BRASS}" stroke-width="{width}"/>'
        f'<path d="{path}" stroke="{ground}" stroke-width="{width - 2.6}"/>'
    )


def cover(kind, edge, angle, light, dark, crop):
    cx, cy, glow = crop
    tiles = [
        points
        for points in lattice(kind, edge, WIDTH, HEIGHT, cx, cy)
        if any(-60 < x < WIDTH + 60 and -60 < y < HEIGHT + 60 for x, y in points)
    ]
    path = "".join(strapwork(points, math.radians(angle)) for points in tiles)
    stars = "".join(medallion(points) for points in tiles)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        'preserveAspectRatio="xMidYMid slice"><defs>'
        f'<radialGradient id="g" cx="{glow}" cy=".25" r=".95">'
        f'<stop offset="0" stop-color="{light}"/><stop offset="1" stop-color="{dark}"/>'
        '</radialGradient><radialGradient id="m" cx="'
        f'{glow}" cy=".25" r="1"><stop offset="0" stop-color="#fff"/>'
        '<stop offset=".9" stop-color="#fff" stop-opacity=".3"/></radialGradient>'
        '<mask id="k"><rect width="800" height="600" fill="url(#m)"/></mask></defs>'
        '<rect width="800" height="600" fill="url(#g)"/>'
        f'<g fill="none" stroke-linejoin="miter" mask="url(#k)">'
        f'<path d="{path}" stroke="#000" stroke-width="13" opacity=".22"/>'
        f'{bands(path, light, 9)}'
        f'<path d="{stars}" stroke="{BRASS}" stroke-width="1"/></g></svg>\n'
    )


def seamless(edge, colour, width):
    """One period of the 4.6.12 tiling as a transparent repeating tile."""
    apothem = edge / (2 * math.tan(math.pi / 12))
    step = 2 * apothem + edge
    height = step * math.sqrt(3)
    path = "".join(
        strapwork(points, math.radians(60)) + medallion(points)
        for points in lattice("4.6.12", edge, step, height)
        if any(-5 < x < step + 5 and -5 < y < height + 5 for x, y in points)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{step:.3f}" '
        f'height="{height:.3f}" viewBox="0 0 {step:.3f} {height:.3f}">'
        f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="{width}"/></svg>\n'
    )


def main(folder):
    os.makedirs(folder, exist_ok=True)
    for name, settings in COVERS.items():
        for number, crop in enumerate(CROPS, start=1):
            with open(f"{folder}/{name}-{number}.svg", "w") as file:
                file.write(cover(*settings, crop))
    with open(f"{folder}/ground.svg", "w") as file:
        file.write(seamless(46, "#ffffff", 1))
    with open(f"{folder}/ground-brass.svg", "w") as file:
        file.write(seamless(46, "#e7c57a", 1.5))


if __name__ == "__main__":
    main(sys.argv[1])
