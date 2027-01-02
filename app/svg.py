"""Turn a simple SVG line drawing (the text an AI writes) into pen strokes: [[x...], [y...]] per stroke."""
import math
import re

NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
STEPS = 14                                       # points used for each curve
MARGIN = 14                                      # empty border around the finished drawing
ARGUMENTS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def _bezier(points):
    """Points along a curve with 3 or 4 control points, without the first one."""
    line = []
    for step in range(1, STEPS + 1):
        t, level = step / STEPS, points
        while len(level) > 1:
            level = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(level, level[1:])]
        line.append(level[0])
    return line


def _arc(start, rx, ry, turn, large, sweep, end):
    """Points along an SVG elliptical arc (the formulas from the SVG standard, appendix F.6)."""
    rx, ry, phi = abs(rx), abs(ry), math.radians(turn)
    if not rx or not ry or start == end:
        return [end]
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (start[0] - end[0]) / 2, (start[1] - end[1]) / 2
    x, y = cos * dx + sin * dy, cos * dy - sin * dx
    grow = math.sqrt(max(1, (x / rx) ** 2 + (y / ry) ** 2))      # too small to reach: make it bigger
    rx, ry = rx * grow, ry * grow
    below = (rx * y) ** 2 + (ry * x) ** 2
    k = math.sqrt(max(0, (rx * ry) ** 2 - below) / below) * (1 if bool(large) != bool(sweep) else -1)
    cx, cy = k * rx * y / ry, -k * ry * x / rx
    first, last = math.atan2((y - cy) / ry, (x - cx) / rx), math.atan2((-y - cy) / ry, (-x - cx) / rx)
    if sweep and last < first:
        last += 2 * math.pi
    if not sweep and last > first:
        last -= 2 * math.pi
    middle = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    count = max(4, math.ceil(abs(last - first) * 5))
    line = []
    for step in range(1, count + 1):
        angle = first + (last - first) * step / count
        u, v = cx + rx * math.cos(angle), cy + ry * math.sin(angle)
        line.append((cos * u - sin * v + middle[0], sin * u + cos * v + middle[1]))
    return line


def path_to_lines(d):
    """An SVG path -> lists of (x, y). Every pen lift starts a new list. Stops at the first broken part."""
    tokens = re.findall(rf"[A-Za-z]|{NUMBER}", d)
    lines, here, start, control, last, i, letter = [], (0.0, 0.0), (0.0, 0.0), None, "", 0, ""
    while i < len(tokens):
        if tokens[i].isalpha():
            letter, i = tokens[i], i + 1
        elif letter in "Zz":                     # numbers need a command first
            break
        command, need = letter.upper(), ARGUMENTS.get(letter.upper())
        if need is None or i + need > len(tokens) or any(t.isalpha() for t in tokens[i:i + need]):
            break
        v, i = [float(t) for t in tokens[i:i + need]], i + need
        ox, oy = here if letter.islower() else (0.0, 0.0)
        if command == "M":
            here = start = (v[0] + ox, v[1] + oy)
            lines.append([here])
            letter = "l" if letter == "m" else "L"           # more numbers after a move are lines
            last, control = "M", None
            continue
        if not lines or last == "Z":
            lines.append([here])
        line, reflected = lines[-1], None
        if command == "Z":
            new = [start]
        elif command == "H":
            new = [(v[0] + ox, here[1])]
        elif command == "V":
            new = [(here[0], v[0] + oy)]
        elif command == "L":
            new = [(v[0] + ox, v[1] + oy)]
        elif command == "A":
            new = _arc(here, *v[:5], (v[5] + ox, v[6] + oy))
        else:                                    # curves
            points = [(v[k] + ox, v[k + 1] + oy) for k in range(0, need, 2)]
            if command in "ST":
                smooth = control is not None and last in ("CS" if command == "S" else "QT")
                points.insert(0, (2 * here[0] - control[0], 2 * here[1] - control[1]) if smooth else here)
            reflected = points[-2]
            new = _bezier([here] + points)
        line.extend(new)
        here, control, last = new[-1], reflected, command
    return [line for line in lines if len(line) > 1]


def _oval(cx, cy, rx, ry):
    count = 28
    return [(cx + rx * math.cos(2 * math.pi * k / count - math.pi / 2),
             cy + ry * math.sin(2 * math.pi * k / count - math.pi / 2)) for k in range(count + 1)]


def svg_to_strokes(text, size):
    """Read the shapes one by one and fit them on a size x size page."""
    lines = []
    for tag, body in re.findall(r"<\s*(path|circle|ellipse|line|polyline|polygon|rect)\b([^<>]*)>", text):
        values = {name: a or b for name, a, b in re.findall(r"""([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", body)}

        def number(name, default=0.0):
            found = re.match(rf"\s*({NUMBER})", values.get(name, ""))
            return float(found.group(1)) if found else default

        if tag == "path":
            lines += path_to_lines(values.get("d", ""))
        elif tag in ("circle", "ellipse"):
            rx = number("r") if tag == "circle" else number("rx")
            ry = number("r") if tag == "circle" else number("ry")
            if rx > 0 and ry > 0:
                lines.append(_oval(number("cx"), number("cy"), rx, ry))
        elif tag == "line":
            lines.append([(number("x1"), number("y1")), (number("x2"), number("y2"))])
        elif tag == "rect":
            x, y, w, h = number("x"), number("y"), number("width"), number("height")
            if w > 0 and h > 0:
                lines.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)])
        else:
            n = [float(t) for t in re.findall(NUMBER, values.get("points", ""))]
            line = list(zip(n[::2], n[1::2]))
            if len(line) > 1:
                lines.append(line + line[:1] if tag == "polygon" else line)
    lines = [line for line in lines if all(abs(v) < 1e5 for point in line for v in point)]
    if not lines:
        return []
    xs, ys = [x for line in lines for x, _ in line], [y for line in lines for _, y in line]
    wide = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    scale = (size - 1 - 2 * MARGIN) / wide
    dx = (size - 1 - scale * (max(xs) + min(xs))) / 2
    dy = (size - 1 - scale * (max(ys) + min(ys))) / 2
    return [[[round(x * scale + dx, 1) for x, _ in line], [round(y * scale + dy, 1) for _, y in line]]
            for line in lines]
