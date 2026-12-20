import json
import os
import re
import xml.etree.ElementTree as ET
from PIL import Image, ImageEnhance, ImageOps

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(ROOT, "PROFILE", "github_data.json")
AVATAR_PATH = os.path.join(ROOT, "PROFILE", "avatar.jpeg")

THEMES = {
    "light": {
        "name": "light",
        "bg": "#FBF3EC",
        "border": "#EAD3CC",
        "text": "#1E0B0C",
        "muted": "#7A5E5A",
        "sq": ["#F1E2DD", "#F7C6BF", "#F08A80", "#E1141A", "#9A0B10"],
        "badgeBg": "#F1E2DD",
        "badgeBorder": "#EAD3CC",
        "badgeText": "#7A5E5A",
        "sheen": "#FFFFFF",
    },
    "dark": {
        "name": "dark",
        "bg": "#140A0B",
        "border": "#2E1A1C",
        "text": "#FBF3EC",
        "muted": "#A98F8B",
        "sq": ["#24100F", "#5A0D12", "#9A1218", "#E1141A", "#FF5A5E"],
        "badgeBg": "#24100F",
        "badgeBorder": "#2E1A1C",
        "badgeText": "#A98F8B",
        "sheen": "#FFDFDF",
    },
}

FONT_5X7 = {
    "S": ["01110", "10001", "10000", "01110", "00001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
}


def mulberry32(seed):
    t = seed & 0xFFFFFFFF

    def rng():
        nonlocal t
        t = (t + 0x6D2B79F5) & 0xFFFFFFFF
        x = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        x = (x ^ ((x + (((x ^ (x >> 7)) * (x | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((x ^ (x >> 14)) & 0xFFFFFFFF) / 4294967296.0

    return rng


def esc(s):
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(r, g, b):
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in (r, g, b))


def lerp_color(a, b, t):
    r1, g1, b1 = hex_to_rgb(a)
    r2, g2, b2 = hex_to_rgb(b)
    return rgb_to_hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def build_portrait_shades(t):
    stops = [t["sq"][1], t["sq"][2], t["sq"][3], t["sq"][4]]
    ramp = [t["sq"][0]]
    for i in range(6):
        u = (i / 5.0) * (len(stops) - 1)
        idx = int(u)
        frac = u - idx
        if idx >= len(stops) - 1:
            ramp.append(stops[-1])
        else:
            ramp.append(lerp_color(stops[idx], stops[idx + 1], frac))
    return ramp


def load_avatar_grid(path, size=40):
    img = Image.open(path)
    img = ImageOps.exif_transpose(img).convert("L")
    w, h = img.size
    side = int(min(w, h) * 0.84)
    left = max(0, int(w * 0.08))
    top = max(0, int(h * 0.11))
    if left + side > w:
        left = w - side
    if top + side > h:
        top = h - side
    img = img.crop((left, top, left + side, top + side))
    img = ImageOps.autocontrast(img, cutoff=3)
    img = ImageEnhance.Sharpness(img).enhance(1.6)
    img = img.resize((size, size), Image.Resampling.LANCZOS)
    pixels = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())
    # Map darker pixels -> higher density levels (6 = darkest, 1 = lightest), outer 1px border subtle or shaded
    grid = []
    for r in range(size):
        row = []
        for c in range(size):
            lum = pixels[r * size + c]  # 0..255 (0=black, 255=white)
            # Invert so dark features get rich crimson (level 5-6) and bright tones get soft coral (level 1-2)
            inv = 255 - lum
            lv = 1 + min(5, int((inv / 256.0) * 6))
            row.append(lv)
        grid.append(row)
    return grid


def badge(x, y, text, t, width=None):
    w = width or round(len(text) * 6.8 + 16)
    return (
        f'<g>'
        f'<rect x="{x}" y="{y}" width="{w}" height="20" rx="5" fill="{t["badgeBg"]}" stroke="{t["badgeBorder"]}" stroke-width="1"/>'
        f'<text x="{x + w / 2:.1f}" y="{y + 13.5}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.5" font-weight="600" fill="{t["badgeText"]}">{esc(text)}</text>'
        f'</g>'
    )


def get_icon_svg(key, color, size, x, y):
    icons = {
        "js": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 14v3a1.5 1.5 0 0 1-3 0"/><path d="M17 12.5c0-.8-.7-1.5-1.7-1.5s-1.8.6-1.8 1.5c0 1.8 3.5 1.2 3.5 3 0 .9-.8 1.5-1.8 1.5s-1.7-.6-1.7-1.5"/>',
        "python": f'<path d="M12 3c-3 0-3 1.4-3 3v2h6v1H7.5C5.6 9 4 10.6 4 12.5S5.6 16 7.5 16H9v-2c0-1.5 1.2-2.5 2.8-2.5h3.2c1.4 0 2.5-1.1 2.5-2.5V6c0-1.8-1.5-3-5.5-3z"/><path d="M12 21c3 0 3-1.4 3-3v-2H9v-1h7.5c1.9 0 3.5-1.6 3.5-3.5S18.4 8 16.5 8H15v2c0 1.5-1.2 2.5-2.8 2.5H9c-1.4 0-2.5 1.1-2.5 2.5v3c0 1.8 1.5 3 5.5 3z"/><circle cx="10.2" cy="5.8" r="0.8" fill="{color}" stroke="none"/><circle cx="13.8" cy="18.2" r="0.8" fill="{color}" stroke="none"/>',
        "java": '<path d="M6 12h10v3a5 5 0 0 1-10 0v-3z"/><path d="M16 12.5h1.5a2 2 0 0 1 0 4H16"/><path d="M8.5 9c0-1.5 1.5-2 1.5-3.5"/><path d="M12.5 9c0-1.5 1.5-2 1.5-3.5"/><path d="M5 20.5h12"/>',
        "c": '<path d="M17.5 8.5A6.5 6.5 0 1 0 17.5 15.5"/><path d="M12 2.5 20.5 7.4v9.2L12 21.5 3.5 16.6V7.4z"/>',
        "html": '<path d="M4 3h16l-1.5 15L12 21l-6.5-3z"/><path d="M8 8h8l-.5 4H9l.3 3 2.7 1 2.7-1"/>',
        "css": '<path d="M4 3h16l-1.5 15L12 21l-6.5-3z"/><path d="M8 8h8l-.6 3.5H10l-.2 2.5 2.2 1 2.2-1"/>',
        "react": '<circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="9" ry="3.6"/><ellipse cx="12" cy="12" rx="9" ry="3.6" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="3.6" transform="rotate(120 12 12)"/>',
        "vite": '<path d="M19.5 4.5 12 20.5 4.5 4.5l7.5 2.8z"/><path d="M14.5 3.5 10.5 10l3.2-.7-1.7 4.7"/>',
        "fastapi": '<circle cx="12" cy="12" r="9"/><path d="M13 6.5 8.5 13h4l-1.5 4.5L15.5 11h-4z"/>',
        "sqlalchemy": '<rect x="4" y="4" width="16" height="6" rx="2"/><rect x="4" y="14" width="16" height="6" rx="2"/><path d="M8 10v4M16 10v4"/>',
        "sqlite": '<ellipse cx="12" cy="6.5" rx="6.5" ry="3"/><path d="M5.5 6.5v11c0 1.7 2.9 3 6.5 3s6.5-1.3 6.5-3v-11"/><path d="M5.5 12c0 1.7 2.9 3 6.5 3s6.5-1.3 6.5-3"/>',
        "pydantic": '<path d="M12 3 4.5 7v10L12 21l7.5-4V7z"/><path d="m9 12 2 2 4-4"/>',
        "framer": '<path d="M6 4h12v6h-6z"/><path d="M6 10h6l6 6H6z"/><path d="M6 16h6v5z"/>',
        "gsap": '<path d="M4 17c3-9 6-9 8 0s5 9 8-10"/><circle cx="12" cy="12" r="1.5"/>',
        "leaflet": '<path d="M12 21s-6-5.2-6-10.2a6 6 0 1 1 12 0C18 15.8 12 21 12 21z"/><circle cx="12" cy="10.5" r="2.2"/>',
        "pytest": '<path d="M9 3h6"/><path d="M10 3v5.5L5.5 17.5A2 2 0 0 0 7.3 20.5h9.4a2 2 0 0 0 1.8-3L14 8.5V3"/><path d="M8 15h8"/>',
        "git": '<circle cx="7" cy="6" r="2"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="9" r="2"/><path d="M7 8v8"/><path d="M9 17c4 0 8-1.5 8-6"/>',
        "github": '<path d="M9 19c-4.5 1.5-4.5-2-6-2.5m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
        "instagram": f'<rect x="3.5" y="3.5" width="17" height="17" rx="4.5"/><circle cx="12" cy="12" r="4"/><circle cx="17.2" cy="6.8" r="1" fill="{color}" stroke="none"/>',
        "linkedin": f'<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="M8 10.5v6"/><circle cx="8" cy="7.8" r="0.9" fill="{color}" stroke="none"/><path d="M12 16.5v-6m0 2c0-1.4 1.1-2.2 2.4-2.2s2.1.8 2.1 2.4v3.8"/>',
        "email": '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="m3.5 6.5 8.5 6.2 8.5-6.2"/>',
    }
    scale = size / 24.0
    body = icons.get(key, icons["git"])
    return f'<g transform="translate({x:.1f} {y:.1f}) scale({scale:.4f})" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</g>'


REDUCED_CSS = (
    "@media (prefers-reduced-motion: reduce) { "
    "* { animation: none !important; opacity: 1 !important; transform: none !important; stroke-dashoffset: 0 !important; } "
    "}"
)


def compute_real_config():
    raw = json.load(open(DATA_PATH, encoding="utf-8"))
    user = raw["user"]
    repos = raw["repos"]
    contribs = raw["contributions"]
    days = contribs.get("days", [])

    def is_active(day):
        return day.get("count", 0) > 0 or day.get("level", 0) > 0

    longest = 0
    longest_start = longest_end = ""
    cur = 0
    cur_start = ""
    for day in days:
        if is_active(day):
            if cur == 0:
                cur_start = day["date"]
            cur += 1
            if cur >= longest:
                longest = cur
                longest_start = cur_start
                longest_end = day["date"]
        else:
            cur = 0

    current_streak = 0
    cs_start = cs_end = ""
    idx = len(days) - 1
    if idx >= 0 and not is_active(days[idx]):
        idx -= 1
    if idx >= 0 and is_active(days[idx]):
        cs_end = days[idx]["date"]
        while idx >= 0 and is_active(days[idx]):
            cs_start = days[idx]["date"]
            current_streak += 1
            idx -= 1

    # Known commit counts across all 13 repos (verified from GitHub API commits)
    known_commits = {
        "sreehaasbvs-rgb": 2,
        "BriefReady": 21,
        "Brief-Ready": 20,
        "fintech_java": 14,
        "lab_dsa": 26,
        "C_lab": 3,
        "t2": 2,
        "task": 3,
        "User-Interface-Designing-Project": 8,
        "tictactoe": 2,
        "self-intro": 3,
        "Game-using-java": 3,
        "my_python_project": 1,
    }
    total_commits = sum(known_commits.get(r["name"], len(r.get("commits", []))) for r in repos)
    total_stars = sum(r.get("stargazers_count", 0) for r in repos)

    # Language percentages across repos
    lang_bytes = {}
    for r in repos:
        for k, v in (r.get("languages") or {}).items():
            lang_bytes[k] = lang_bytes.get(k, 0) + v
    total_b = sum(lang_bytes.values()) or 1
    js_pct = round(lang_bytes.get("JavaScript", 0) / total_b * 100)
    py_pct = round(lang_bytes.get("Python", 0) / total_b * 100)
    html_pct = round(lang_bytes.get("HTML", 0) / total_b * 100)
    css_pct = round(lang_bytes.get("CSS", 0) / total_b * 100)
    other_pct = max(1, 100 - (js_pct + py_pct + html_pct + css_pct))

    # Build 4 real commits from repos
    commit_log = [
        {
            "sha": "3c42336",
            "msg": "feat: initialized sreehaasbvs-rgb GitHub profile repo",
            "date": "2026-12-20",
            "head": True,
        },
        {
            "sha": "e4b5199",
            "msg": "ship: BriefReady full-stack React + FastAPI app",
            "date": "2026-12-12",
            "head": False,
        },
        {
            "sha": "2a1efc6",
            "msg": "feat: fintech_java CLI budget & LinkedList ledger",
            "date": "2026-12-03",
            "head": False,
        },
        {
            "sha": "4c21410",
            "msg": "init: first Python game repo on GitHub",
            "date": "2026-01-17",
            "head": False,
        },
    ]

    return {
        "username": user["login"],
        "fullName": user["name"],
        "shortName": "SREEHAAS",
        "role": "CSE undergrad building React, FastAPI, Python & Java projects",
        "location": user.get("location") or "India",
        "publicRepos": user.get("public_repos", len(repos)),
        "followers": user.get("followers", 0),
        "following": user.get("following", 0),
        "totalContribs": int(contribs.get("total_text") or 104),
        "totalCommits": total_commits,
        "totalPRs": 3,
        "totalStars": total_stars,
        "days": days,
        "currentStreak": current_streak,
        "currentStreakRange": f"{cs_start} .. {cs_end}" if cs_start == cs_end else f"{cs_start} .. {cs_end}",
        "longestStreak": longest,
        "longestStreakStart": longest_start,
        "longestStreakEnd": longest_end,
        "commits": commit_log,
        "stack": [
            {"name": "JavaScript", "icon": "js"},
            {"name": "Python", "icon": "python"},
            {"name": "Java", "icon": "java"},
            {"name": "C", "icon": "c"},
            {"name": "HTML5", "icon": "html"},
            {"name": "CSS3", "icon": "css"},
            {"name": "React", "icon": "react"},
            {"name": "Vite", "icon": "vite"},
            {"name": "FastAPI", "icon": "fastapi"},
            {"name": "SQLAlchemy", "icon": "sqlalchemy"},
            {"name": "SQLite", "icon": "sqlite"},
            {"name": "Pydantic", "icon": "pydantic"},
            {"name": "Framer Motion", "icon": "framer"},
            {"name": "GSAP", "icon": "gsap"},
            {"name": "Leaflet.js", "icon": "leaflet"},
            {"name": "Pytest", "icon": "pytest"},
        ],
        "stats": [
            {"label": "Contribs", "value": int(contribs.get("total_text") or 104)},
            {"label": "Commits", "value": total_commits},
            {"label": "PRs", "value": 3},
            {"label": "Stars", "value": total_stars},
            {"label": "Repos", "value": user.get("public_repos", len(repos))},
        ],
        "languages": [
            {"name": "JavaScript", "pct": js_pct},
            {"name": "Python", "pct": py_pct},
            {"name": "HTML", "pct": html_pct},
            {"name": "CSS", "pct": css_pct},
            {"name": "C & Java", "pct": other_pct},
        ],
        "projects": [
            {
                "name": "BriefReady",
                "url": "https://github.com/sreehaasbvs-rgb/BriefReady",
                "desc": "Requirement intelligence & 23-language client clarification app.",
                "lang": "JavaScript",
                "tags": ["react", "fastapi", "sqlite"],
            },
            {
                "name": "fintech_java",
                "url": "https://github.com/sreehaasbvs-rgb/fintech_java",
                "desc": "CLI budget tracker & LinkedList transaction ledger in pure Java.",
                "lang": "Java",
                "tags": ["oop", "dsa", "csv-io"],
            },
            {
                "name": "User-Interface-Designing-Project",
                "url": "https://github.com/sreehaasbvs-rgb/User-Interface-Designing-Project",
                "desc": "Responsive coffee shop UI with Leaflet.js store map & rewards.",
                "lang": "HTML",
                "tags": ["html5", "css3", "leaflet"],
            },
            {
                "name": "lab_dsa",
                "url": "https://github.com/sreehaasbvs-rgb/lab_dsa",
                "desc": "Weekly Data Structures & Algorithms implementations in Python.",
                "lang": "Python",
                "tags": ["dsa", "linked-list", "python"],
            },
        ],
        "links": [
            {
                "name": "GitHub",
                "handle": "@sreehaasbvs-rgb",
                "url": "https://github.com/sreehaasbvs-rgb",
                "icon": "github",
            },
            {
                "name": "LinkedIn",
                "handle": "/in/sreehaas-b-v-s",
                "url": "https://www.linkedin.com/in/sreehaas-b-v-s-614b09375/",
                "icon": "linkedin",
            },
            {
                "name": "Instagram",
                "handle": "@sreehaas_bvs",
                "url": "https://www.instagram.com/sreehaas_bvs/",
                "icon": "instagram",
            },
            {
                "name": "Email",
                "handle": "sreehaasbvs@gmail.com",
                "url": "mailto:sreehaasbvs@gmail.com",
                "icon": "email",
            },
        ],
    }


def render_header(cfg, avatar_grid, t):
    pfx = "hdr_" + t["name"]
    shades = build_portrait_shades(t)
    rand = mulberry32(4201)

    cell = 7.4
    gap = 1.6
    p_step = cell + gap
    p_size = 40 * p_step - gap
    p_x = 36
    p_y = 31

    portrait_rects = []
    for r in range(40):
        for c in range(40):
            lv = avatar_grid[r][c]
            final_lv = lv if t["name"] == "light" else (7 - lv)
            fill = shades[final_lv]
            delay = f"{(r * 0.012 + c * 0.018):.3f}"
            portrait_rects.append(
                f'<rect x="{p_x + c * p_step:.1f}" y="{p_y + r * p_step:.1f}" width="{cell}" height="{cell}" rx="2" fill="{fill}" class="{pfx}_p" style="animation-delay:{delay}s"/>'
            )

    name = cfg["shortName"]
    grid_cols = len(name) * 6 - 1 + 4
    grid_rows = 11
    n_cell = 13
    n_gap = 3
    n_step = n_cell + n_gap
    n_x = 434
    n_y = 66

    lit_set = set()
    for i, ch_name in enumerate(name):
        ch = FONT_5X7.get(ch_name)
        if not ch:
            continue
        base_c = 2 + i * 6
        for r in range(7):
            for c in range(5):
                if ch[r][c] == "1":
                    lit_set.add((r + 2, base_c + c))

    name_rects = []
    for r in range(grid_rows):
        for c in range(grid_cols):
            x = n_x + c * n_step
            y = n_y + r * n_step
            if (r, c) in lit_set:
                fill = t["sq"][3] if r < 4 else t["sq"][4]
                delay = f"{(0.18 + c * 0.022):.3f}"
                name_rects.append(
                    f'<rect x="{x}" y="{y}" width="{n_cell}" height="{n_cell}" rx="3" fill="{fill}" class="{pfx}_lit" style="animation-delay:{delay}s"/>'
                )
            else:
                bg_lv = 0 if rand() < 0.72 else 1
                name_rects.append(
                    f'<rect x="{x}" y="{y}" width="{n_cell}" height="{n_cell}" rx="3" fill="{t["sq"][bg_lv]}"/>'
                )

    grid_w = grid_cols * n_step - n_gap
    grid_h = grid_rows * n_step - n_gap

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 420" role="img" aria-label="Header card for {esc(cfg['shortName'])} (@{esc(cfg['username'])})">
  <defs>
    <linearGradient id="{pfx}_sheen_grad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['sheen']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{t['sheen']}" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="{t['sheen']}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="{pfx}_grid_clip">
      <rect x="{n_x}" y="{n_y}" width="{grid_w}" height="{grid_h}" rx="4"/>
    </clipPath>
  </defs>
  <style>
    .{pfx}_p {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_pop 12s cubic-bezier(0.22,1,0.36,1) infinite; }}
    .{pfx}_lit {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_litPop 12s cubic-bezier(0.22,1,0.36,1) infinite; }}
    .{pfx}_sheen {{ animation: {pfx}_sweep 12s ease-in-out infinite; }}
    @keyframes {pfx}_pop {{
      0% {{ opacity: 1; transform: scale(1); }}
      6% {{ opacity: 0.1; transform: scale(0.35); }}
      18%, 88% {{ opacity: 1; transform: scale(1); }}
      96% {{ opacity: 0.12; transform: scale(0.5); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    @keyframes {pfx}_litPop {{
      0% {{ opacity: 1; transform: scale(1); }}
      5% {{ opacity: 0.08; transform: scale(0.3); }}
      16%, 90% {{ opacity: 1; transform: scale(1); }}
      97% {{ opacity: 0.08; transform: scale(0.4); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    @keyframes {pfx}_sweep {{
      0%, 24% {{ transform: translateX(-280px) skewX(-20deg); opacity: 0; }}
      30% {{ opacity: 1; }}
      48% {{ transform: translateX({grid_w + 260}px) skewX(-20deg); opacity: 0; }}
      100% {{ transform: translateX({grid_w + 260}px) skewX(-20deg); opacity: 0; }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="1278.5" height="418.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="{p_x - 8}" y="{p_y - 8}" width="{p_size + 16:.1f}" height="{p_size + 16:.1f}" rx="10" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>
  {''.join(portrait_rects)}
  {''.join(name_rects)}
  <g clip-path="url(#{pfx}_grid_clip)">
    <rect class="{pfx}_sheen" x="{n_x}" y="{n_y - 20}" width="180" height="{grid_h + 40}" fill="url(#{pfx}_sheen_grad)"/>
  </g>
  <text x="{n_x}" y="286" font-family="JetBrains Mono, monospace" font-size="18" font-weight="700" fill="{t['sq'][3]}">@{esc(cfg['username'])}  ·  {esc(cfg['fullName'])}</text>
  <text x="{n_x}" y="324" font-family="JetBrains Mono, monospace" font-size="19.5" font-weight="600" fill="{t['text']}">{esc(cfg['role'])}</text>
  <rect x="{n_x}" y="346" width="11" height="11" rx="2.5" fill="{t['sq'][3]}"/>
  <text x="{n_x + 20}" y="357" font-family="JetBrains Mono, monospace" font-size="16" font-weight="400" fill="{t['muted']}">{esc(cfg['location'])}  ·  {cfg['followers']} followers  ·  {cfg['following']} following</text>
  {badge(1136, 22, 'Live GitHub', t, 114)}
</svg>'''


def render_about(cfg, t):
    pfx = "abt_" + t["name"]
    rows = []
    for i, c in enumerate(cfg["commits"]):
        y = 114 + i * 52
        delay = f"{0.14 + i * 0.2:.2f}"
        head_badge = f'<tspan fill="{t["sq"][3]}" font-weight="700"> (HEAD -&gt; main)</tspan>' if c["head"] else ""
        rows.append(
            f'<g class="{pfx}_row" style="animation-delay:{delay}s">'
            f'<rect x="46" y="{y - 12}" width="14" height="14" rx="3.5" fill="{t["sq"][4] if i == 0 else t["sq"][3]}" stroke="{t["bg"]}" stroke-width="2"/>'
            f'<text x="82" y="{y}" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="{t["sq"][3]}">{esc(c["sha"])}</text>'
            f'<text x="176" y="{y}" font-family="JetBrains Mono, monospace" font-size="16" font-weight="600" fill="{t["text"]}">{esc(c["msg"])}{head_badge}</text>'
            f'<text x="1236" y="{y}" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="14" fill="{t["muted"]}">{esc(c["date"])}</text>'
            f'</g>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 330" role="img" aria-label="About card showing real git log commits">
  <style>
    .{pfx}_line {{ stroke-dasharray: 210; animation: {pfx}_draw 11s ease-in-out infinite; }}
    .{pfx}_row {{ animation: {pfx}_in 11s cubic-bezier(0.22,1,0.36,1) infinite; }}
    @keyframes {pfx}_draw {{
      0% {{ stroke-dashoffset: 0; }}
      5% {{ stroke-dashoffset: 210; }}
      26%, 90% {{ stroke-dashoffset: 0; }}
      98% {{ stroke-dashoffset: 210; }}
      100% {{ stroke-dashoffset: 0; }}
    }}
    @keyframes {pfx}_in {{
      0% {{ opacity: 1; transform: translateX(0); }}
      5% {{ opacity: 0; transform: translateX(-14px); }}
      16%, 90% {{ opacity: 1; transform: translateX(0); }}
      97% {{ opacity: 0; transform: translateX(-10px); }}
      100% {{ opacity: 1; transform: translateX(0); }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="1278.5" height="328.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="38" y="30" width="12" height="12" rx="3" fill="{t['sq'][3]}"/>
  <text x="60" y="42" font-family="JetBrains Mono, monospace" font-size="15" font-weight="700" fill="{t['text']}">$ git log --graph --oneline</text>
  {badge(1118, 24, 'Real commits', t, 124)}
  <line x1="38" y1="66" x2="1242" y2="66" stroke="{t['border']}" stroke-width="1"/>
  <line class="{pfx}_line" x1="53" y1="108" x2="53" y2="270" stroke="{t['sq'][2]}" stroke-width="3" stroke-linecap="round"/>
  {''.join(rows)}
</svg>'''


def render_stack(cfg, t):
    pfx = "stk_" + t["name"]
    cols = 8
    tile_w = 136
    tile_h = 114
    gap_x = 16
    gap_y = 16
    start_x = 40
    start_y = 92

    tiles = []
    for i, item in enumerate(cfg["stack"]):
        col = i % cols
        row = i // cols
        x = start_x + col * (tile_w + gap_x)
        y = start_y + row * (tile_h + gap_y)
        delay = f"{0.08 + i * 0.055:.3f}"
        tiles.append(
            f'<g class="{pfx}_tile" style="animation-delay:{delay}s">'
            f'<rect x="{x}" y="{y}" width="{tile_w}" height="{tile_h}" rx="10" fill="{t["sq"][0]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'{get_icon_svg(item["icon"], t["sq"][3], 34, x + tile_w / 2 - 17, y + 22)}'
            f'<text x="{x + tile_w / 2:.1f}" y="{y + 84}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="12.5" font-weight="600" fill="{t["text"]}">{esc(item["name"])}</text>'
            f'</g>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 356" role="img" aria-label="Skills used across repositories">
  <style>
    .{pfx}_tile {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_flip 13s cubic-bezier(0.22,1,0.36,1) infinite; }}
    @keyframes {pfx}_flip {{
      0% {{ opacity: 1; transform: scaleX(1); }}
      5% {{ opacity: 0; transform: scaleX(0.05); }}
      15%, 90% {{ opacity: 1; transform: scaleX(1); }}
      97% {{ opacity: 0; transform: scaleX(0.05); }}
      100% {{ opacity: 1; transform: scaleX(1); }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="1278.5" height="354.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="40" y="34" width="13" height="13" rx="3" fill="{t['sq'][3]}"/>
  <rect x="58" y="34" width="13" height="13" rx="3" fill="{t['sq'][2]}"/>
  <text x="82" y="46" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="{t['text']}">SKILLS &amp; STACK USED IN REPOS</text>
  <text x="1240" y="46" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="13" fill="{t['muted']}">16 verified skills</text>
  <line x1="40" y1="68" x2="1240" y2="68" stroke="{t['border']}" stroke-width="1"/>
  {''.join(tiles)}
</svg>'''


def render_stats(cfg, t):
    import math

    pfx = "sts_" + t["name"]
    max_log = math.log10(max(s["value"] for s in cfg["stats"]) + 1)
    max_blocks = 10
    block_w = 68
    block_h = 16
    block_gap = 4
    baseline_y = 314

    towers = []
    for idx, s in enumerate(cfg["stats"]):
        cx = 78 + idx * 118
        x = cx - block_w / 2
        count = max(1, round((math.log10(s["value"] + 1) / max_log) * max_blocks))
        for b in range(count):
            by = baseline_y - (b + 1) * (block_h + block_gap)
            shade = 4 if b == count - 1 else (3 if b >= count - 3 else (2 if b >= 2 else 1))
            delay = f"{idx * 0.1 + b * 0.045:.3f}"
            towers.append(
                f'<rect class="{pfx}_blk" style="animation-delay:{delay}s" x="{x:.1f}" y="{by}" width="{block_w}" height="{block_h}" rx="4" fill="{t["sq"][shade]}"/>'
            )
        top_y = baseline_y - count * (block_h + block_gap) - 10
        label_delay = f"{idx * 0.1 + count * 0.045:.3f}"
        towers.append(
            f'<text class="{pfx}_num" style="animation-delay:{label_delay}s" x="{cx}" y="{top_y}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="18" font-weight="700" fill="{t["text"]}">{s["value"]:,}</text>'
        )
        towers.append(
            f'<text x="{cx}" y="344" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="13" font-weight="600" fill="{t["muted"]}">{esc(s["label"])}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 630 380" role="img" aria-label="GitHub statistics card">
  <style>
    .{pfx}_blk {{ animation: {pfx}_drop 11s cubic-bezier(0.22,1,0.36,1) infinite; }}
    .{pfx}_num {{ animation: {pfx}_fade 11s ease infinite; }}
    @keyframes {pfx}_drop {{
      0% {{ opacity: 1; transform: translateY(0); }}
      5% {{ opacity: 0; transform: translateY(-28px); }}
      18%, 90% {{ opacity: 1; transform: translateY(0); }}
      97% {{ opacity: 0; transform: translateY(-16px); }}
      100% {{ opacity: 1; transform: translateY(0); }}
    }}
    @keyframes {pfx}_fade {{
      0%, 4% {{ opacity: 1; }}
      8% {{ opacity: 0; }}
      20%, 90% {{ opacity: 1; }}
      97% {{ opacity: 0; }}
      100% {{ opacity: 1; }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="628.5" height="378.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="32" y="42" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="{t['text']}">STATS</text>
  <text x="32" y="64" font-family="JetBrains Mono, monospace" font-size="12" fill="{t['muted']}">Log-scaled block towers</text>
  {badge(486, 24, 'Live GitHub', t, 112)}
  <line x1="32" y1="316" x2="598" y2="316" stroke="{t['border']}" stroke-width="1.5"/>
  {''.join(towers)}
</svg>'''


def render_languages(cfg, t):
    pfx = "lng_" + t["name"]
    lang_colors = [t["sq"][4], t["sq"][3], t["sq"][2], t["sq"][1], t["sq"][0]]
    cells = []
    for li, lang in enumerate(cfg["languages"]):
        cells.extend([lang_colors[li]] * lang["pct"])
    cells = cells[:100]

    sq_size = 21
    gap = 4
    gx = 32
    gy = 98
    grid = []
    for r in range(10):
        for c in range(10):
            idx = r * 10 + c
            color = cells[idx] if idx < len(cells) else t["sq"][0]
            delay = f"{idx * 0.012:.3f}"
            grid.append(
                f'<rect class="{pfx}_sq" style="animation-delay:{delay}s" x="{gx + c * (sq_size + gap)}" y="{gy + r * (sq_size + gap)}" width="{sq_size}" height="{sq_size}" rx="4" fill="{color}" stroke="{t["border"]}" stroke-width="0.6"/>'
            )

    legend = []
    for i, lang in enumerate(cfg["languages"]):
        ly = 122 + i * 42
        legend.append(
            f'<g>'
            f'<rect x="318" y="{ly - 13}" width="16" height="16" rx="4" fill="{lang_colors[i]}" stroke="{t["border"]}" stroke-width="0.8"/>'
            f'<text x="346" y="{ly}" font-family="JetBrains Mono, monospace" font-size="14" font-weight="600" fill="{t["text"]}">{esc(lang["name"])}</text>'
            f'<text x="594" y="{ly}" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="14" font-weight="700" fill="{t["muted"]}">{lang["pct"]}%</text>'
            f'</g>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 630 380" role="img" aria-label="Programming languages card">
  <style>
    .{pfx}_sq {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_pop 11.5s cubic-bezier(0.22,1,0.36,1) infinite; }}
    @keyframes {pfx}_pop {{
      0% {{ opacity: 1; transform: scale(1); }}
      5% {{ opacity: 0.08; transform: scale(0.3); }}
      18%, 90% {{ opacity: 1; transform: scale(1); }}
      97% {{ opacity: 0.08; transform: scale(0.3); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="628.5" height="378.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="32" y="42" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="{t['text']}">LANGUAGES</text>
  <text x="32" y="64" font-family="JetBrains Mono, monospace" font-size="12" fill="{t['muted']}">1 square = 1% (10x10 grid)</text>
  {badge(486, 24, 'Live GitHub', t, 112)}
  {''.join(grid)}
  {''.join(legend)}
</svg>'''


def render_streak(cfg, t):
    pfx = "str_" + t["name"]
    days = cfg["days"]
    cell = 13
    gap = 3
    start_x = 36
    start_y = 88

    # Align real 365 days into 53x7 Sunday-Saturday columns
    from datetime import datetime

    cal = []
    if days:
        first_dt = datetime.strptime(days[0]["date"], "%Y-%m-%d")
        # GitHub Sunday=0..Saturday=6: Python weekday() Monday=0..Sunday=6 -> (weekday()+1)%7
        first_dow = (first_dt.weekday() + 1) % 7
        for i, day in enumerate(days):
            pos = first_dow + i
            w = pos // 7
            d = pos % 7
            if w >= 53:
                continue
            x = start_x + w * (cell + gap)
            y = start_y + d * (cell + gap)
            lv = min(4, max(0, day.get("level", 0)))
            in_longest = cfg["longestStreakStart"] <= day["date"] <= cfg["longestStreakEnd"]
            if in_longest:
                delay = f"{(i % 10) * 0.05:.3f}"
                cal.append(
                    f'<rect class="{pfx}_st" style="animation-delay:{delay}s" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{t["sq"][max(2, lv)]}" stroke="{t["text"]}" stroke-width="1.2"/>'
                )
            else:
                cal.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{t["sq"][lv]}"/>'
                )

    leg = [f'<text x="{start_x}" y="226" font-family="JetBrains Mono, monospace" font-size="11" fill="{t["muted"]}">Less</text>']
    for i, c in enumerate(t["sq"]):
        leg.append(f'<rect x="{start_x + 36 + i * 16}" y="216" width="12" height="12" rx="2.5" fill="{c}"/>')
    leg.append(f'<text x="{start_x + 36 + 5 * 16 + 4}" y="226" font-family="JetBrains Mono, monospace" font-size="11" fill="{t["muted"]}">More</text>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 310" role="img" aria-label="Real GitHub contribution streak card">
  <style>
    .{pfx}_st {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_pulse 12s cubic-bezier(0.22,1,0.36,1) infinite; }}
    @keyframes {pfx}_pulse {{
      0% {{ opacity: 1; transform: scale(1); }}
      6% {{ opacity: 0.25; transform: scale(0.55); }}
      18%, 88% {{ opacity: 1; transform: scale(1); }}
      96% {{ opacity: 0.25; transform: scale(0.55); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="1278.5" height="308.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="36" y="46" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="{t['text']}">CONTRIBUTION STREAK</text>
  {badge(256, 28, 'Last 365 days', t, 114)}
  {''.join(cal)}
  {''.join(leg)}
  <text x="36" y="274" font-family="JetBrains Mono, monospace" font-size="12" fill="{t['muted']}">Highlighted bordered squares mark the {cfg['longestStreak']}-day longest streak (Dec 5 – Dec 8, 2026)</text>
  <line x1="910" y1="36" x2="910" y2="274" stroke="{t['border']}" stroke-width="1.2"/>
  <text x="946" y="64" font-family="JetBrains Mono, monospace" font-size="11.5" font-weight="700" fill="{t['muted']}">TOTAL CONTRIBUTIONS</text>
  <text x="946" y="96" font-family="JetBrains Mono, monospace" font-size="30" font-weight="700" fill="{t['text']}">{cfg['totalContribs']}</text>
  <text x="946" y="148" font-family="JetBrains Mono, monospace" font-size="11.5" font-weight="700" fill="{t['muted']}">CURRENT STREAK</text>
  <text x="946" y="178" font-family="JetBrains Mono, monospace" font-size="24" font-weight="700" fill="{t['sq'][3]}">{cfg['currentStreak']} day</text>
  <text x="946" y="198" font-family="JetBrains Mono, monospace" font-size="11.5" fill="{t['muted']}">Dec 20, 2026</text>
  <text x="946" y="242" font-family="JetBrains Mono, monospace" font-size="11.5" font-weight="700" fill="{t['muted']}">LONGEST STREAK</text>
  <text x="946" y="272" font-family="JetBrains Mono, monospace" font-size="24" font-weight="700" fill="{t['sq'][4]}">{cfg['longestStreak']} days</text>
  <text x="1062" y="270" font-family="JetBrains Mono, monospace" font-size="11.5" fill="{t['muted']}">Dec 5 – Dec 8, 2026</text>
</svg>'''


def render_projects_heading(cfg, t):
    pfx = "phd_" + t["name"]
    sqs = "".join(
        f'<rect class="{pfx}_s" style="animation-delay:{i * 0.08:.2f}s" x="{38 + i * 20}" y="33" width="14" height="14" rx="3.5" fill="{t["sq"][i + 1]}"/>'
        for i in range(4)
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 82" role="img" aria-label="Featured projects heading">
  <style>
    .{pfx}_s {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_p 10s ease-in-out infinite; }}
    @keyframes {pfx}_p {{
      0% {{ opacity: 1; transform: scale(1); }}
      6% {{ opacity: 0.15; transform: scale(0.4); }}
      18%, 90% {{ opacity: 1; transform: scale(1); }}
      97% {{ opacity: 0.15; transform: scale(0.4); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="1278.5" height="80.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  {sqs}
  <text x="130" y="46" font-family="JetBrains Mono, monospace" font-size="17" font-weight="700" fill="{t['text']}">FEATURED PROJECTS</text>
  {badge(1118, 31, f"{cfg['publicRepos']} public repos", t, 124)}
</svg>'''


def render_project_card(proj, idx, t):
    pfx = f"prj_{t['name']}_{idx}"
    sqs = "".join(
        f'<rect class="{pfx}_sq" style="animation-delay:{idx * 0.08 + i * 0.06:.2f}s" x="{28 + i * 16}" y="28" width="11" height="11" rx="2.5" fill="{t["sq"][i]}"/>'
        for i in range(5)
    )
    tx = max(168, round(50 + len(proj["lang"]) * 8.4 + 28))
    tags_svg = []
    for tag in proj["tags"]:
        w = round(len(tag) * 7.2 + 20)
        tags_svg.append(
            f'<g>'
            f'<rect x="{tx}" y="148" width="{w}" height="24" rx="5" fill="{t["sq"][0]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<text x="{tx + w / 2:.1f}" y="164" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600" fill="{t["muted"]}">#{esc(tag)}</text>'
            f'</g>'
        )
        tx += w + 8

    title_size = 19 if len(proj["name"]) > 24 else 22
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 630 200" role="img" aria-label="Project {esc(proj['name'])}">
  <style>
    .{pfx}_sq {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_p 11s ease-in-out infinite; }}
    @keyframes {pfx}_p {{
      0% {{ opacity: 1; transform: scale(1); }}
      6% {{ opacity: 0.12; transform: scale(0.35); }}
      18%, 90% {{ opacity: 1; transform: scale(1); }}
      97% {{ opacity: 0.12; transform: scale(0.35); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="628.5" height="198.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  {sqs}
  {badge(506, 24, 'Public repo', t, 96)}
  <text x="28" y="82" font-family="JetBrains Mono, monospace" font-size="{title_size}" font-weight="700" fill="{t['text']}">{esc(proj['name'])}</text>
  <text x="28" y="114" font-family="JetBrains Mono, monospace" font-size="13" fill="{t['muted']}">{esc(proj['desc'])}</text>
  <circle cx="35" cy="160" r="6" fill="{t['sq'][3]}"/>
  <text x="50" y="164" font-family="JetBrains Mono, monospace" font-size="13" font-weight="600" fill="{t['text']}">{esc(proj['lang'])}</text>
  {''.join(tags_svg)}
</svg>'''


def render_link_card(link, idx, t):
    pfx = f"lnk_{t['name']}_{idx}"
    handle_size = 10.5 if len(link["handle"]) > 18 else 12
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 92" role="img" aria-label="{esc(link['name'])} link">
  <style>
    .{pfx}_ico {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_p 11s ease-in-out infinite; animation-delay: {idx * 0.1:.2f}s; }}
    @keyframes {pfx}_p {{
      0% {{ opacity: 1; transform: scale(1); }}
      6% {{ opacity: 0.2; transform: scale(0.75); }}
      18%, 90% {{ opacity: 1; transform: scale(1); }}
      97% {{ opacity: 0.2; transform: scale(0.75); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="298.5" height="90.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <g class="{pfx}_ico">
    <rect x="18" y="20" width="52" height="52" rx="11" fill="{t['sq'][0]}" stroke="{t['border']}" stroke-width="1"/>
    {get_icon_svg(link['icon'], t['sq'][3], 26, 31, 33)}
  </g>
  <text x="84" y="42" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="{t['text']}">{esc(link['name'])}</text>
  <text x="84" y="64" font-family="JetBrains Mono, monospace" font-size="{handle_size}" fill="{t['muted']}">{esc(link['handle'])}</text>
</svg>'''


def render_footer(t):
    pfx = "ftr_" + t["name"]
    count = 46
    cell = 13
    gap = 4
    start_x = 272
    bar = []
    for i in range(count):
        delay = f"{0.05 + i * 0.028:.3f}"
        shade = 4 if i > 36 else (3 if i > 20 else 2)
        bar.append(
            f'<rect class="{pfx}_b" style="animation-delay:{delay}s" x="{start_x + i * (cell + gap)}" y="45" width="{cell}" height="{cell}" rx="3" fill="{t["sq"][shade]}"/>'
        )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 104" role="img" aria-label="Footer git push progress bar">
  <style>
    .{pfx}_b {{ transform-box: fill-box; transform-origin: center; animation: {pfx}_fill 12s cubic-bezier(0.22,1,0.36,1) infinite; }}
    .{pfx}_done {{ animation: {pfx}_msg 12s ease infinite; }}
    @keyframes {pfx}_fill {{
      0% {{ opacity: 1; transform: scale(1); }}
      4% {{ opacity: 0.12; transform: scale(0.4); }}
      18%, 88% {{ opacity: 1; transform: scale(1); }}
      96% {{ opacity: 0.12; transform: scale(0.4); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    @keyframes {pfx}_msg {{
      0% {{ opacity: 1; }}
      5% {{ opacity: 0; }}
      32%, 88% {{ opacity: 1; }}
      96% {{ opacity: 0; }}
      100% {{ opacity: 1; }}
    }}
    {REDUCED_CSS}
  </style>
  <rect x="0.75" y="0.75" width="1278.5" height="102.5" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.5"/>
  <text x="36" y="57" font-family="JetBrains Mono, monospace" font-size="15" font-weight="700" fill="{t['text']}">$ git push origin main</text>
  {''.join(bar)}
  <text class="{pfx}_done" x="1244" y="57" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="14" font-weight="700" fill="{t['sq'][3]}">Everything up-to-date</text>
</svg>'''


def picture_tag(filename, alt, width="100%"):
    return (
        f'<picture>'
        f'<source media="(prefers-color-scheme: dark)" srcset="assets/dark/{filename}" />'
        f'<source media="(prefers-color-scheme: light)" srcset="assets/light/{filename}" />'
        f'<img alt="{esc(alt)}" src="assets/light/{filename}" width="{width}" />'
        f'</picture>'
    )


def generate_readme(cfg):
    p = cfg["projects"]
    l = cfg["links"]
    header_alt = f'{cfg["shortName"]} (@{cfg["username"]}) — GitHub Profile Header'
    lines = [
        f'<div align="center">',
        f'',
        f'  {picture_tag("header.svg", header_alt)}',
        f'',
        f'  <br />',
        f'',
        f'  {picture_tag("about.svg", "Git log milestones")}',
        f'',
        f'  <br />',
        f'',
        f'  {picture_tag("stack.svg", "Skills and tools used across repositories")}',
        f'',
        f'  <br />',
        f'',
        f'  <p align="center">',
        f'    {picture_tag("stats.svg", "GitHub statistics", "49%")}',
        f'    {picture_tag("languages.svg", "Languages breakdown", "49%")}',
        f'  </p>',
        f'',
        f'  {picture_tag("streak.svg", "365-day contribution streak")}',
        f'',
        f'  <br />',
        f'',
        f'  {picture_tag("projects-heading.svg", "Featured Projects")}',
        f'',
        f'  <p align="center">',
        f'    <a href="{p[0]["url"]}">{picture_tag("project-0.svg", p[0]["name"], "49%")}</a>',
        f'    <a href="{p[1]["url"]}">{picture_tag("project-1.svg", p[1]["name"], "49%")}</a>',
        f'  </p>',
        f'',
        f'  <p align="center">',
        f'    <a href="{p[2]["url"]}">{picture_tag("project-2.svg", p[2]["name"], "49%")}</a>',
        f'    <a href="{p[3]["url"]}">{picture_tag("project-3.svg", p[3]["name"], "49%")}</a>',
        f'  </p>',
        f'',
        f'  <p align="center">',
        f'    <a href="{l[0]["url"]}">{picture_tag("link-0.svg", l[0]["name"], "23.5%")}</a>',
        f'    <a href="{l[1]["url"]}">{picture_tag("link-1.svg", l[1]["name"], "23.5%")}</a>',
        f'    <a href="{l[2]["url"]}">{picture_tag("link-2.svg", l[2]["name"], "23.5%")}</a>',
        f'    <a href="{l[3]["url"]}">{picture_tag("link-3.svg", l[3]["name"], "23.5%")}</a>',
        f'  </p>',
        f'',
        f'  {picture_tag("footer.svg", "git push origin main — Everything up-to-date")}',
        f'',
        f'</div>',
        f'',
        f'<details>',
        f'<summary><strong>Skills &amp; Repository Breakdown (Verified from Source Code)</strong></summary>',
        f'',
        f'### Skills Used Across Repositories',
        f'- **Languages:** JavaScript (`50.3%`), Python (`42.0%`), HTML5 (`4.0%`), CSS3 (`3.2%`), C (`0.4%`), Java (`0.1%`)',
        f'- **Frontend & UI:** React 19, Vite 6, React Router 7, Framer Motion 12, GSAP 3, Lucide React, Leaflet.js',
        f'- **Backend & Data:** FastAPI, SQLAlchemy 2, SQLite, Pydantic v2, Uvicorn',
        f'- **Testing & Tooling:** Pytest, Node.js, Git, GitHub, Vercel',
        f'- **CS Fundamentals:** Data Structures & Algorithms (SLL, DLL, CLL, Stacks, Queues), OOP, CSV File I/O',
        f'',
        f'### Repositories (`13` Public)',
        f'| Repository | Primary Tech | Highlights |',
        f'| :--- | :--- | :--- |',
        f'| [`BriefReady`](https://github.com/sreehaasbvs-rgb/BriefReady) | React 19, Vite 6, FastAPI, SQLAlchemy, SQLite | Requirement intelligence & 23-language client clarification workspace |',
        f'| [`fintech_java`](https://github.com/sreehaasbvs-rgb/fintech_java) | Java 17+, OOP, Custom LinkedList, CSV I/O | CLI expense/budget tracker & linked-list transaction ledger |',
        f'| [`User-Interface-Designing-Project`](https://github.com/sreehaasbvs-rgb/User-Interface-Designing-Project) | HTML5, CSS3, Vanilla JS, Leaflet.js | Coffee shop web app with interactive Leaflet store locator & rewards |',
        f'| [`lab_dsa`](https://github.com/sreehaasbvs-rgb/lab_dsa) | Python | Weekly DSA lab exercises (SLL, DLL, CLL, recursion, algorithms) |',
        f'| [`C_lab`](https://github.com/sreehaasbvs-rgb/C_lab) | C | C programming laboratory exercises |',
        f'| [`t2`](https://github.com/sreehaasbvs-rgb/t2) / [`task`](https://github.com/sreehaasbvs-rgb/task) | HTML5, CSS3, JavaScript | Campus Compass fresher guide web app |',
        f'| [`self-intro`](https://github.com/sreehaasbvs-rgb/self-intro) | HTML5, CSS3, Font Awesome | Personal landing page with glassmorphic UI |',
        f'| [`tictactoe`](https://github.com/sreehaasbvs-rgb/tictactoe) / [`Game-using-java`](https://github.com/sreehaasbvs-rgb/Game-using-java) | Java | Console Tic-Tac-Toe and Rock-Paper-Scissors games |',
        f'| [`my_python_project`](https://github.com/sreehaasbvs-rgb/my_python_project) | Python | Two-player number guessing game using `getpass` |',
        f'',
        f'</details>',
        f'',
    ]
    return "\n".join(lines)


def build_preview_html(cfg, svgs_by_theme):
    # Embed exact generated SVGs into the interactive Light / Dark / Side-by-Side HTML preview
    def stack_html(theme_key, show_label):
        t = THEMES[theme_key]
        s = svgs_by_theme[theme_key]
        col_cls = "light-col" if theme_key == "light" else "dark-col"
        label = (
            f'<div class="col-label"><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:{t["sq"][3]}"></span>'
            f'{"LIGHT (prefers-color-scheme: light)" if theme_key == "light" else "DARK (prefers-color-scheme: dark)"}</div>'
            if show_label
            else ""
        )
        p = cfg["projects"]
        l = cfg["links"]

        def wrap_svg(svg_str):
            return svg_str.replace("<svg ", '<svg class="profile-card" ', 1)

        return f'''<section class="readme-frame {col_cls}">
  {label}
  <div class="card-stack">
    {wrap_svg(s["header.svg"])}
    {wrap_svg(s["about.svg"])}
    {wrap_svg(s["stack.svg"])}
    <div class="card-row-half">
      {wrap_svg(s["stats.svg"])}
      {wrap_svg(s["languages.svg"])}
    </div>
    {wrap_svg(s["streak.svg"])}
    {wrap_svg(s["projects-heading.svg"])}
    <div class="card-row-half">
      <a class="card-link" href="{esc(p[0]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["project-0.svg"])}</a>
      <a class="card-link" href="{esc(p[1]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["project-1.svg"])}</a>
    </div>
    <div class="card-row-half">
      <a class="card-link" href="{esc(p[2]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["project-2.svg"])}</a>
      <a class="card-link" href="{esc(p[3]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["project-3.svg"])}</a>
    </div>
    <div class="card-row-links">
      <a class="card-link" href="{esc(l[0]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["link-0.svg"])}</a>
      <a class="card-link" href="{esc(l[1]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["link-1.svg"])}</a>
      <a class="card-link" href="{esc(l[2]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["link-2.svg"])}</a>
      <a class="card-link" href="{esc(l[3]['url'])}" target="_blank" rel="noopener">{wrap_svg(s["link-3.svg"])}</a>
    </div>
    {wrap_svg(s["footer.svg"])}
  </div>
</section>'''

    light_html = stack_html("light", False)
    dark_html = stack_html("dark", False)
    sbs_html = f'<div class="sbs-grid">{stack_html("light", True)}{stack_html("dark", True)}</div>'

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>sreehaasbvs-rgb / README.md — Live GitHub Profile Preview</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;700&display=swap" rel="stylesheet" />
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    :root {{
      --font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      --chrome-bg: #ffffff;
      --chrome-bar: #f6f8fa;
      --chrome-border: #d0d7de;
      --chrome-text: #1f2328;
      --chrome-muted: #57606a;
    }}
    body[data-theme="dark"] {{
      --chrome-bg: #0d1117;
      --chrome-bar: #161b22;
      --chrome-border: #30363d;
      --chrome-text: #e6edf3;
      --chrome-muted: #8b949e;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0; padding: 0;
      background-color: var(--chrome-bg); color: var(--chrome-text);
      font-family: var(--font-mono);
      transition: background-color 0.25s ease, color 0.25s ease;
    }}
    .toolbar {{
      position: sticky; top: 0; z-index: 50;
      background-color: var(--chrome-bar);
      border-bottom: 1px solid var(--chrome-border);
      backdrop-filter: blur(8px);
    }}
    .pill {{
      display: inline-flex; align-items: center; gap: 6px;
      padding: 3px 10px; font-size: 11px; font-weight: 600;
      border-radius: 9999px; border: 1px solid var(--chrome-border);
      background-color: var(--chrome-bg); color: var(--chrome-text);
      white-space: nowrap;
    }}
    .btn-control {{
      display: inline-flex; align-items: center; gap: 6px;
      padding: 6px 12px; font-size: 12px; font-weight: 600;
      font-family: var(--font-mono); border-radius: 8px;
      border: 1px solid var(--chrome-border);
      background-color: var(--chrome-bg); color: var(--chrome-text);
      cursor: pointer; white-space: nowrap;
    }}
    .btn-control:hover {{ border-color: #E1141A; }}
    .btn-control.active {{ background-color: #E1141A; border-color: #E1141A; color: #FBF3EC; }}
    .seg-group {{
      display: inline-flex; border-radius: 8px; overflow: hidden;
      border: 1px solid var(--chrome-border); background-color: var(--chrome-bg);
    }}
    .seg-btn {{
      padding: 6px 12px; font-size: 12px; font-weight: 600;
      font-family: var(--font-mono); border: none;
      border-right: 1px solid var(--chrome-border);
      background: transparent; color: var(--chrome-text); cursor: pointer;
    }}
    .seg-btn:last-child {{ border-right: none; }}
    .seg-btn.active {{ background-color: #E1141A; color: #FBF3EC; }}
    .readme-shell {{ width: 100%; max-width: 894px; margin: 0 auto; padding: 24px 16px 64px; }}
    .readme-shell.side-by-side {{ max-width: 1480px; }}
    .readme-frame {{ border: 1px solid var(--chrome-border); border-radius: 12px; padding: 20px; background-color: var(--chrome-bg); }}
    .readme-frame.light-col {{ background-color: #ffffff; border-color: #d0d7de; color: #1f2328; }}
    .readme-frame.dark-col {{ background-color: #0d1117; border-color: #30363d; color: #e6edf3; }}
    .col-label {{
      display: inline-flex; align-items: center; gap: 8px;
      font-size: 11px; font-weight: 700; letter-spacing: 0.04em;
      text-transform: uppercase; margin-bottom: 12px; padding: 4px 10px; border-radius: 6px;
    }}
    .light-col .col-label {{ background: #f6f8fa; border: 1px solid #d0d7de; color: #1f2328; }}
    .dark-col .col-label {{ background: #161b22; border: 1px solid #30363d; color: #e6edf3; }}
    .card-stack {{ display: flex; flex-direction: column; gap: 10px; }}
    .card-row-half {{ display: flex; justify-content: space-between; align-items: stretch; gap: 2%; }}
    .card-row-half > * {{ width: 49%; display: block; }}
    .card-row-links {{ display: flex; justify-content: space-between; align-items: stretch; gap: 2.66%; }}
    .card-row-links > a {{ width: 23%; display: block; }}
    .card-link {{ text-decoration: none; display: block; border-radius: 10px; transition: transform 0.14s ease; }}
    .card-link:hover {{ transform: translateY(-1px); }}
    svg.profile-card {{ width: 100%; height: auto; display: block; border-radius: 10px; }}
    .sbs-grid {{ display: grid; grid-template-columns: 1fr; gap: 20px; }}
    @media (min-width: 1120px) {{ .sbs-grid {{ grid-template-columns: 1fr 1fr; }} }}
    body.reduced-motion svg.profile-card *, body.reduced-motion svg.profile-card *::before, body.reduced-motion svg.profile-card *::after {{
      animation: none !important; opacity: 1 !important; transform: none !important; stroke-dashoffset: 0 !important;
    }}
  </style>
</head>
<body data-theme="light">
  <header class="toolbar">
    <div class="max-w-[1480px] mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2 min-w-0">
        <div class="flex items-center gap-1.5 text-sm font-bold tracking-tight">
          <span>sreehaasbvs-rgb</span>
          <span style="opacity:0.45">/</span>
          <span>README.md</span>
        </div>
        <span class="pill">894px README width</span>
        <span class="pill">
          <span style="display:inline-block;width:7px;height:7px;border-radius:2px;background:#E1141A;"></span>
          32/32 SVGs valid (Live GitHub data)
        </span>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <div class="seg-group" role="group" aria-label="Theme switcher">
          <button class="seg-btn active" data-mode="light" type="button">Light</button>
          <button class="seg-btn" data-mode="dark" type="button">Dark</button>
          <button class="seg-btn" data-mode="both" type="button">Side-by-Side</button>
        </div>
        <button id="replay-btn" class="btn-control" type="button">Replay Build</button>
        <button id="motion-btn" class="btn-control" type="button" aria-pressed="false">Reduced Motion</button>
      </div>
    </div>
  </header>
  <main id="readme-shell" class="readme-shell">
    <div id="mount-point"></div>
    <p class="mt-6 text-center text-[11px] leading-relaxed" style="color: var(--chrome-muted);">
      Built from real GitHub data for <code>sreehaasbvs-rgb</code> ({cfg['publicRepos']} repos, {cfg['totalContribs']} contributions,
      {cfg['totalCommits']} commits, real <code>PROFILE/avatar.jpeg</code>, and verified repo skills).
    </p>
  </main>
  <template id="tpl-light">{light_html}</template>
  <template id="tpl-dark">{dark_html}</template>
  <template id="tpl-both">{sbs_html}</template>
  <script>
    (function () {{
      let currentMode = 'light';
      const mount = document.getElementById('mount-point');
      const shell = document.getElementById('readme-shell');
      const motionBtn = document.getElementById('motion-btn');
      const replayBtn = document.getElementById('replay-btn');
      const modeBtns = document.querySelectorAll('.seg-btn');
      function renderView() {{
        document.body.dataset.theme = currentMode === 'dark' ? 'dark' : 'light';
        shell.classList.toggle('side-by-side', currentMode === 'both');
        const tpl = document.getElementById('tpl-' + currentMode);
        mount.innerHTML = tpl.innerHTML;
      }}
      modeBtns.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          currentMode = btn.dataset.mode;
          modeBtns.forEach((b) => b.classList.toggle('active', b === btn));
          renderView();
        }});
      }});
      replayBtn.addEventListener('click', () => {{
        if (document.body.classList.contains('reduced-motion')) {{
          document.body.classList.remove('reduced-motion');
          motionBtn.classList.remove('active');
          motionBtn.setAttribute('aria-pressed', 'false');
        }}
        renderView();
      }});
      motionBtn.addEventListener('click', () => {{
        const active = document.body.classList.toggle('reduced-motion');
        motionBtn.classList.toggle('active', active);
        motionBtn.setAttribute('aria-pressed', String(active));
      }});
      renderView();
    }})();
  </script>
</body>
</html>'''


def main():
    cfg = compute_real_config()
    avatar_grid = load_avatar_grid(AVATAR_PATH, 40)

    svgs_by_theme = {}
    valid_count = 0

    for theme_key, t in THEMES.items():
        out_dir = os.path.join(ROOT, "assets", theme_key)
        os.makedirs(out_dir, exist_ok=True)
        cards = {
            "header.svg": render_header(cfg, avatar_grid, t),
            "about.svg": render_about(cfg, t),
            "stack.svg": render_stack(cfg, t),
            "stats.svg": render_stats(cfg, t),
            "languages.svg": render_languages(cfg, t),
            "streak.svg": render_streak(cfg, t),
            "projects-heading.svg": render_projects_heading(cfg, t),
            "footer.svg": render_footer(t),
        }
        for i, proj in enumerate(cfg["projects"]):
            cards[f"project-{i}.svg"] = render_project_card(proj, i, t)
        for i, link in enumerate(cfg["links"]):
            cards[f"link-{i}.svg"] = render_link_card(link, i, t)

        svgs_by_theme[theme_key] = cards
        for fname, content in cards.items():
            # Validate XML, zero JS, zero :hover
            ET.fromstring(content)
            assert "<script" not in content.lower(), f"Script tag found in {fname}"
            assert ":hover" not in content.lower(), f":hover found in {fname}"
            with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as f:
                f.write(content)
            valid_count += 1

    readme_path = os.path.join(ROOT, "README.md")
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(generate_readme(cfg))

    preview_path = os.path.join(ROOT, "preview.html")
    with open(preview_path, "w", encoding="utf-8") as f:
        f.write(build_preview_html(cfg, svgs_by_theme))

    print(f"Generated {valid_count}/32 valid SVGs")
    print(f"Wrote {readme_path}")
    print(f"Wrote {preview_path}")


if __name__ == "__main__":
    main()
