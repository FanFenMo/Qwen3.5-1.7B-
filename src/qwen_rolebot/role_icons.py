"""Deterministic and optional local-model-assisted role icon generation."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from .app_paths import get_paths


MOTIFS = ("star_core", "crystal", "orbit", "shield", "ripple", "prism", "terminal")
LINE_STYLES = ("clean", "fragmented", "radial", "woven")


@dataclass
class IconDesign:
    motif: str
    palette: str
    line_style: str
    complexity: int
    energy: int
    symmetry: int


def safe_role_filename(role_name: str) -> str:
    slug = re.sub(r"[^\w\u4e00-\u9fff]+", "_", role_name, flags=re.UNICODE).strip("_")
    return slug or "role"


def is_black_flower_role(role_name: str) -> bool:
    lowered = role_name.lower()
    return any(token in lowered for token in ("守岸人", "黑海岸", "shorekeeper", "black shores"))


def resolve_icon_path(path_text: str | None) -> Path | None:
    if not path_text:
        return None
    path = Path(str(path_text))
    if path.is_absolute():
        return path
    return get_paths().root / path


def portable_icon_path(path: Path) -> str:
    root = get_paths().root
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def ensure_role_icon(role_card: dict[str, Any], *, force: bool = False, use_local_model: bool = False) -> str:
    role_name = str(role_card.get("name") or "角色")
    existing = resolve_icon_path(str(role_card.get("icon_path") or ""))
    if existing and existing.exists() and not force:
        return portable_icon_path(existing)

    paths = get_paths()
    if is_black_flower_role(role_name):
        for candidate in (paths.asset_dir / "black_flower_logo_lit.png", paths.asset_dir / "black_flower_logo.png"):
            if candidate.exists():
                return portable_icon_path(candidate)

    icon_dir = paths.asset_dir / "role_icons"
    icon_dir.mkdir(parents=True, exist_ok=True)
    output = icon_dir / f"{safe_role_filename(role_name)}.png"
    if output.exists() and not force:
        return portable_icon_path(output)

    design = design_role_icon(role_card, use_local_model=use_local_model)
    _draw_role_icon(role_card, output, design)
    return portable_icon_path(output)


def design_role_icon(role_card: dict[str, Any], *, use_local_model: bool = False) -> IconDesign:
    if use_local_model:
        llm_design = _design_with_local_model(role_card)
        if llm_design:
            return llm_design
    return _design_from_role_card(role_card)


def _design_with_local_model(role_card: dict[str, Any]) -> IconDesign | None:
    try:
        from .llm_core import LocalLLM

        designer = LocalLLM(max_new_tokens=96)
        helper_card = {
            "name": "本地图标设计器",
            "persona": "你为本地桌面角色卡设计抽象 UI 图标，只输出 JSON。",
            "tone": "简洁、结构化。",
            "boundaries": "不要输出解释，不要使用版权角色形象，不要要求联网。",
            "tool_policy": "不调用工具。",
            "skill_pack": (
                "可选 motif：star_core, crystal, orbit, shield, ripple, prism, terminal。"
                "line_style：clean, fragmented, radial, woven。"
                "complexity、energy、symmetry 都是 1 到 5 的整数。"
            ),
            "model_preset": json.dumps({"max_new_tokens": 96, "recent_context_messages": 0, "do_sample": False}, ensure_ascii=False),
        }
        prompt = (
            "根据下面角色卡，设计一个抽象 UI 图标。只输出 JSON，不要解释。"
            "字段必须是 motif, palette, line_style, complexity, energy, symmetry。\n"
            f"角色名：{role_card.get('name', '')}\n"
            f"人设：{str(role_card.get('persona', ''))[:240]}\n"
            f"语气：{str(role_card.get('tone', ''))[:160]}\n"
            f"知识包：{str(role_card.get('skill_pack', ''))[:220]}"
        )
        result = designer.chat(prompt, helper_card, [])
        data = _extract_json_object(result.text)
        return _normalize_design(data, role_card) if data else None
    except Exception:
        return None


def _extract_json_object(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _normalize_design(data: dict[str, Any], role_card: dict[str, Any]) -> IconDesign:
    fallback = _design_from_role_card(role_card)
    motif = str(data.get("motif") or fallback.motif).strip()
    line_style = str(data.get("line_style") or fallback.line_style).strip()
    return IconDesign(
        motif=motif if motif in MOTIFS else fallback.motif,
        palette=str(data.get("palette") or fallback.palette)[:32],
        line_style=line_style if line_style in LINE_STYLES else fallback.line_style,
        complexity=_clamp_int(data.get("complexity"), 1, 5, fallback.complexity),
        energy=_clamp_int(data.get("energy"), 1, 5, fallback.energy),
        symmetry=_clamp_int(data.get("symmetry"), 1, 5, fallback.symmetry),
    )


def _design_from_role_card(role_card: dict[str, Any]) -> IconDesign:
    role_text = "\n".join(
        str(role_card.get(key, ""))
        for key in ("name", "persona", "tone", "skill_pack")
    )
    lowered = role_text.lower()
    digest = hashlib.sha256(role_text.encode("utf-8")).digest()

    if any(word in lowered for word in ("架构", "代码", "软件", "系统", "terminal", "python")):
        motif = "terminal"
    elif any(word in lowered for word in ("守护", "安全", "边界", "盾", "保护")):
        motif = "shield"
    elif any(word in lowered for word in ("星", "海", "信标", "宇宙", "orbit", "tethys")):
        motif = "orbit"
    elif any(word in lowered for word in ("温柔", "陪伴", "治愈", "水", "潮", "波")):
        motif = "ripple"
    elif any(word in lowered for word in ("冷静", "理性", "晶", "冰", "棱")):
        motif = "crystal"
    elif any(word in lowered for word in ("活泼", "魔法", "幻想", "光")):
        motif = "star_core"
    else:
        motif = MOTIFS[digest[0] % len(MOTIFS)]

    if any(word in lowered for word in ("黑海岸", "深海", "星", "守岸")):
        palette = "deep_cyan"
    elif any(word in lowered for word in ("软件", "代码", "架构", "技术")):
        palette = "signal_green"
    elif any(word in lowered for word in ("温柔", "可爱", "陪伴")):
        palette = "soft_mint"
    elif any(word in lowered for word in ("璃月", "古", "戏剧", "可靠")):
        palette = "warm_gold"
    else:
        palette = ("deep_cyan", "signal_green", "soft_mint", "warm_gold", "violet", "silver")[digest[1] % 6]

    line_style = LINE_STYLES[digest[2] % len(LINE_STYLES)]
    return IconDesign(
        motif=motif,
        palette=palette,
        line_style=line_style,
        complexity=1 + digest[3] % 5,
        energy=1 + digest[4] % 5,
        symmetry=1 + digest[5] % 5,
    )


def _draw_role_icon(role_card: dict[str, Any], output: Path, design: IconDesign) -> None:
    seed_text = json.dumps(
        {
            "name": role_card.get("name", ""),
            "persona": role_card.get("persona", ""),
            "tone": role_card.get("tone", ""),
            "skill_pack": role_card.get("skill_pack", ""),
            "design": design.__dict__,
        },
        ensure_ascii=False,
    )
    digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
    accent, accent_2, warm = _palette_colors(design.palette, digest)

    size = 320
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")
    _paint_glow(image, accent, accent_2)

    if design.motif == "terminal":
        _draw_terminal(draw, size, digest, accent, accent_2, warm, design)
    elif design.motif == "shield":
        _draw_shield(draw, size, digest, accent, accent_2, warm, design)
    elif design.motif == "orbit":
        _draw_orbit(draw, size, digest, accent, accent_2, warm, design)
    elif design.motif == "ripple":
        _draw_ripple(draw, size, digest, accent, accent_2, warm, design)
    elif design.motif == "crystal":
        _draw_crystal(draw, size, digest, accent, accent_2, warm, design)
    elif design.motif == "prism":
        _draw_prism(draw, size, digest, accent, accent_2, warm, design)
    else:
        _draw_star_core(draw, size, digest, accent, accent_2, warm, design)

    _draw_outer_sparks(draw, size, digest, accent_2, design)
    image = image.filter(ImageFilter.UnsharpMask(radius=1.1, percent=135, threshold=3))
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)


def _paint_glow(image: Image.Image, accent: tuple[int, int, int], accent_2: tuple[int, int, int]) -> None:
    size = image.size[0]
    cx = cy = size // 2
    glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow, "RGBA")
    draw.ellipse((cx - 128, cy - 128, cx + 128, cy + 128), fill=(*accent, 30))
    draw.ellipse((cx - 84, cy - 84, cx + 84, cy + 84), fill=(*accent_2, 24))
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(18)))


def _draw_star_core(draw: ImageDraw.ImageDraw, size: int, digest: bytes, accent, accent_2, warm, design: IconDesign) -> None:
    cx = cy = size // 2
    points = 6 + design.symmetry
    outer_r = 82 + design.energy * 5
    inner_r = 28 + design.complexity * 4
    poly = []
    for index in range(points * 2):
        angle = -math.pi / 2 + index * math.pi / points + digest[6] / 255 * 0.4
        radius = outer_r if index % 2 == 0 else inner_r
        poly.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    draw.polygon(poly, fill=(4, 13, 25, 196), outline=(*accent, 210))
    _draw_polyline(draw, poly + [poly[0]], (*accent, 130), 3, design)
    for index in range(points):
        draw.line((cx, cy, poly[index * 2][0], poly[index * 2][1]), fill=(*accent_2, 90), width=2)
    draw.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), fill=(*warm, 160), outline=(*accent, 230), width=2)


def _draw_crystal(draw, size, digest, accent, accent_2, warm, design):
    cx = cy = size // 2
    top = (cx, 46)
    left = (70 - design.energy * 3, cy + 20)
    right = (size - left[0], cy + 12)
    bottom = (cx + digest[7] % 18 - 9, size - 42)
    facets = [(top, left, bottom), (top, right, bottom), (left, (cx, cy - 8), right), ((cx, cy - 8), bottom, right)]
    for index, facet in enumerate(facets):
        fill = (*((accent, accent_2, warm, accent)[index % 4]), 46 + index * 18)
        draw.polygon(facet, fill=fill, outline=(*accent, 160))
    draw.line((top, bottom), fill=(*accent_2, 150), width=2)
    draw.line((left, right), fill=(*accent, 120), width=2)
    _draw_fragment_lines(draw, size, digest, accent, design)


def _draw_orbit(draw, size, digest, accent, accent_2, warm, design):
    cx = cy = size // 2
    for index in range(3 + design.complexity // 2):
        pad_x = 34 + index * 18
        pad_y = 76 + index * 13
        start = digest[8 + index] % 120
        draw.arc((pad_x, pad_y, size - pad_x, size - pad_y), start, start + 285, fill=(*accent, 92 - index * 12), width=3)
    satellite_count = 4 + design.energy
    for index in range(satellite_count):
        angle = index * math.tau / satellite_count + digest[11] / 255 * math.tau
        rx = 112
        ry = 54
        x = cx + math.cos(angle) * rx
        y = cy + math.sin(angle) * ry
        dot = 4 + index % 3
        draw.ellipse((x - dot, y - dot, x + dot, y + dot), fill=(*accent_2, 170))
    draw.polygon(_regular_points(cx, cy, 48, 6, digest[9] / 255 * math.tau), fill=(4, 13, 25, 188), outline=(*warm, 180))
    draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=(*accent, 180))


def _draw_shield(draw, size, digest, accent, accent_2, warm, design):
    cx = cy = size // 2
    shield = [(cx, 44), (238, 88), (224, 194), (cx, 274), (96, 194), (82, 88)]
    draw.polygon(shield, fill=(4, 13, 25, 204), outline=(*accent, 210))
    inset = [(cx, 78), (205, 105), (196, 184), (cx, 236), (124, 184), (115, 105)]
    draw.line(inset + [inset[0]], fill=(*accent_2, 120), width=2, joint="curve")
    for point in inset:
        draw.line((cx, cy, point[0], point[1]), fill=(*accent, 52), width=1)
    lock_r = 22 + design.complexity * 2
    draw.rounded_rectangle((cx - lock_r, cy - 4, cx + lock_r, cy + lock_r * 1.2), radius=8, outline=(*warm, 170), width=3)
    draw.arc((cx - lock_r * 0.7, cy - 34, cx + lock_r * 0.7, cy + 20), 200, -20, fill=(*warm, 150), width=3)


def _draw_ripple(draw, size, digest, accent, accent_2, warm, design):
    cx = cy = size // 2
    for index in range(5 + design.complexity):
        rx = 42 + index * 17
        ry = 20 + index * 10
        alpha = max(28, 142 - index * 16)
        draw.arc((cx - rx, cy - ry, cx + rx, cy + ry), 10 + index * 17, 345 - index * 9, fill=(*accent, alpha), width=2)
    for index in range(3 + design.energy):
        y = cy - 48 + index * 24
        points = []
        for step in range(0, 160, 12):
            x = cx - 80 + step
            points.append((x, y + math.sin(step * 0.08 + digest[index]) * (5 + index)))
        _draw_polyline(draw, points, (*accent_2, 120), 2, design)
    draw.ellipse((cx - 28, cy - 28, cx + 28, cy + 28), fill=(*warm, 90), outline=(*accent, 190), width=2)


def _draw_prism(draw, size, digest, accent, accent_2, warm, design):
    cx = cy = size // 2
    prism = [(cx, 48), (236, 122), (206, 246), (92, 246), (64, 122)]
    draw.polygon(prism, fill=(4, 13, 25, 192), outline=(*accent, 205))
    vertices = prism
    for index, point in enumerate(vertices):
        target = vertices[(index + 2 + digest[index] % 2) % len(vertices)]
        draw.line((point, target), fill=(*((accent_2 if index % 2 else warm)), 110), width=2)
    for index in range(3):
        triangle = [vertices[index], (cx, cy), vertices[(index + 1) % len(vertices)]]
        draw.polygon(triangle, fill=(*((accent, accent_2, warm)[index]), 28 + index * 16))


def _draw_terminal(draw, size, digest, accent, accent_2, warm, design):
    cx = cy = size // 2
    rect = (58, 72, 262, 238)
    draw.rounded_rectangle(rect, radius=18, fill=(3, 12, 24, 210), outline=(*accent, 210), width=3)
    draw.line((78, 112, 242, 112), fill=(*accent, 82), width=2)
    for index in range(3):
        dot_x = 84 + index * 17
        draw.ellipse((dot_x - 4, 90, dot_x + 4, 98), fill=(*((accent, accent_2, warm)[index]), 150))
    draw.line((92, 148, 118, 164, 92, 180), fill=(*accent_2, 175), width=4)
    for index in range(4 + design.complexity):
        y = 148 + index * 14
        x1 = 132 + (digest[12 + index] % 18)
        x2 = min(232, x1 + 48 + digest[17 + index] % 52)
        draw.line((x1, y, x2, y), fill=(*accent, 100), width=3)
    _draw_node_grid(draw, size, digest, warm, design)


def _draw_fragment_lines(draw, size, digest, accent, design):
    cx = cy = size // 2
    for index in range(7 + design.complexity):
        angle = digest[index] / 255 * math.tau
        r1 = 42 + digest[10 + index] % 48
        r2 = r1 + 22 + digest[18 + index] % 42
        p1 = (cx + math.cos(angle) * r1, cy + math.sin(angle) * r1)
        p2 = (cx + math.cos(angle + 0.16) * r2, cy + math.sin(angle + 0.16) * r2)
        draw.line((p1, p2), fill=(*accent, 95), width=2)


def _draw_node_grid(draw, size, digest, color, design):
    for index in range(6):
        x = 76 + (digest[index] % 168)
        y = 66 + (digest[6 + index] % 188)
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(*color, 120))
        if index:
            px = 76 + (digest[index - 1] % 168)
            py = 66 + (digest[5 + index] % 188)
            draw.line((px, py, x, y), fill=(*color, 42), width=1)


def _draw_outer_sparks(draw, size: int, digest: bytes, accent, design: IconDesign) -> None:
    cx = cy = size // 2
    count = 5 + design.energy + design.complexity
    for index in range(count):
        angle = digest[index % len(digest)] / 255 * math.tau + index * 0.31
        length = 110 + digest[(12 + index) % len(digest)] % 48
        x = cx + math.cos(angle) * length
        y = cy + math.sin(angle) * length
        dot = 2 + digest[(22 + index) % len(digest)] % 4
        draw.ellipse((x - dot, y - dot, x + dot, y + dot), fill=(*accent, 120))


def _regular_points(cx: float, cy: float, radius: float, count: int, rotation: float = 0.0) -> list[tuple[float, float]]:
    return [
        (cx + math.cos(rotation + index * math.tau / count) * radius, cy + math.sin(rotation + index * math.tau / count) * radius)
        for index in range(count)
    ]


def _draw_polyline(draw, points, fill, width: int, design: IconDesign) -> None:
    if design.line_style == "fragmented":
        for index in range(0, len(points) - 1, 2):
            draw.line((points[index], points[index + 1]), fill=fill, width=width)
        return
    draw.line(points, fill=fill, width=width, joint="curve")


def _palette_colors(palette: str, digest: bytes) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    palettes = {
        "deep_cyan": ((133, 222, 255), (104, 245, 222), (232, 226, 188)),
        "signal_green": ((126, 240, 174), (122, 211, 255), (226, 238, 168)),
        "soft_mint": ((174, 241, 221), (178, 211, 255), (246, 214, 231)),
        "warm_gold": ((238, 209, 139), (144, 219, 255), (246, 244, 218)),
        "violet": ((181, 171, 255), (125, 221, 255), (238, 211, 176)),
        "silver": ((215, 232, 240), (136, 203, 230), (239, 223, 188)),
    }
    if palette in palettes:
        return palettes[palette]
    hue_a = digest[0] / 255.0
    hue_b = digest[1] / 255.0
    return (
        _hsl_to_rgb(hue_a, 0.62, 0.66),
        _hsl_to_rgb((hue_b + 0.22) % 1.0, 0.50, 0.58),
        _hsl_to_rgb((hue_a + 0.11) % 1.0, 0.42, 0.70),
    )


def _clamp_int(value: Any, minimum: int, maximum: int, fallback: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(minimum, min(maximum, number))


def _hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    def hue_to_rgb(p: float, q: float, t: float) -> float:
        if t < 0:
            t += 1
        if t > 1:
            t -= 1
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    if s == 0:
        r = g = b = l
    else:
        q = l * (1 + s) if l < 0.5 else l + s - l * s
        p = 2 * l - q
        r = hue_to_rgb(p, q, h + 1 / 3)
        g = hue_to_rgb(p, q, h)
        b = hue_to_rgb(p, q, h - 1 / 3)
    return int(r * 255), int(g * 255), int(b * 255)
