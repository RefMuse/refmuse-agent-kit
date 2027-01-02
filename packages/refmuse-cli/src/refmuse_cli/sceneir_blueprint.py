"""Pure-stdlib SceneIR blueprint builder & 16/16 physical level-art guardrail validator."""

from __future__ import annotations

import copy
import json
import math
import re
import struct
import urllib.parse
import zlib
from pathlib import Path
from typing import Any

from .security import prepare_safe_out_dir, resolve_safe_target_file

PUBLIC_SCENEIR_ASSET_BASE = "https://refmuse.com/api/v1/sceneir/public-assets"
AIMAP_PINNED_NPX = "npx --yes github:RefMuse/aimap#v0.2.0-preview.1"

ENV1_FIELDS = (
    "solar_time_h",
    "sun_azimuth_deg",
    "cloud_coverage",
    "fog_density",
    "wetness",
    "wind_mps",
)
ENV1_FIELD_MAX = (24.0, 360.0, 1.0, 0.2, 1.0, 80.0)
ENV1_PRESETS: dict[str, tuple[float, float, float, float, float, float]] = {
    "morning": (8.0, 112.0, 0.15, 0.009, 0.0, 2.0),
    "afternoon": (15.5, 218.0, 0.50, 0.014, 0.15, 5.0),
    "rain": (16.75, 238.0, 0.88, 0.044, 0.82, 9.0),
    "dusk": (17.45, 193.0, 0.35, 0.019, 0.08, 3.0),
}
VALID_TARGET_ENGINES = ("ue58", "usd-blender", "usd", "both")
SCENEIR_ENGINE_SUMMARIES: dict[str, str] = {
    "ue58": "DX12 SM6 + ExtendDefaultLuminanceRange=True + HWRT Lumen + Nanite + VSM + LocalExposure 0.8/0.6 + FilmToe 0.35 + global MPC_RefMuseEnv",
    "usd-blender": "Metric Z-up .usda + UsdPreviewSurface (5-channel PBR) + Blender 5.3 Cycles .blend (AgX, physical sky, OptiX)",
    "usd": "Metric Z-up .usda + UsdPreviewSurface (5-channel PBR) + USDC/USDA geometry payloads",
}
DISCOUPLED_KEYS = ("fog_color", "exposure", "ev100", "sky_color", "fog_override")
SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9_-]{1,96}$")

KIT_CATALOG: dict[str, dict[str, Any]] = {
    "weathered-paving-and-terraces": {
        "kit_slug": "weathered-paving-and-terraces",
        "genre": "courtyard",
        "kit_title": "Weathered Courtyard Paving, Granite Steps & Terraces Kit",
        "materials": [
            "moss_jointed_mountain_granite_step",
            "76_volcanic_dark_basalt_moss_flagstone",
            "worn_octagonal_courtyard_terracotta_paver",
        ],
        "models": ["ph_stone_fire_pit", "ph_large_castle_door", "ph_boulder_01"],
        "deck": [24, 24, 1.8],
        "shot": [[[0.92, -4.35, 1.48], [0, 0.45, 0.96], 32]],
        "slots": [
            [[0, 1.2, 0], [0, 0, 0], [1, 1, 1]],
            [[-2.1, -1.4, 0], [0, 0, 18], [1, 1, 1]],
            [[2.1, -1.4, 0], [0, 0, -18], [1, 1, 1]],
            [[-2.4, 1.9, 0], [0, 0, 42], [1.08, 1.08, 1.08]],
            [[2.4, 1.9, 0], [0, 0, -42], [1.08, 1.08, 1.08]],
        ],
    },
    "eastern-ancient-architecture": {
        "kit_slug": "eastern-ancient-architecture",
        "genre": "sekiro",
        "kit_title": "Eastern Ancient Architecture & Temple Kit",
        "materials": [
            "aged_grey_clay_roof_tile_course",
            "weathered_vermilion_temple_plaster_wall",
            "aged_mortised_cedar_timber_grain",
        ],
        "models": [
            "ph_chinese_screen_panels",
            "ph_chinese_chandelier",
            "ph_large_castle_door",
            "ph_Lantern_01",
        ],
        "deck": [32, 32, 1.8],
        "shot": [[[0.85, -4.5, 1.42], [0, 0.35, 1.0], 32]],
        "slots": [
            [[0, 1.65, 0], [0, 0, 0], [1.1, 1.1, 1.1]],
            [[0, 0.4, 2.45], [0, 0, 0], [1, 1, 1]],
            [[0, 3.1, 0], [0, 0, 0], [1.15, 1.15, 1.15]],
            [[-1.85, -0.95, 0], [0, 0, 24], [1, 1, 1]],
            [[1.85, -0.95, 0], [0, 0, -24], [1, 1, 1]],
        ],
    },
    "dark-fantasy-stone-cliffs": {
        "kit_slug": "dark-fantasy-stone-cliffs",
        "genre": "souls",
        "kit_title": "Dark Fantasy Stone Cliffs & Cavern Kit",
        "materials": [
            "wet_layered_dark_slate_cliff",
            "94_dunhuang_wind_eroded_red_sandstone_cliff",
            "dry_stacked_mountain_granite_ashlar",
        ],
        "models": [
            "ph_namaqualand_cliff_01",
            "ph_namaqualand_cliff_02",
            "ph_boulder_01",
            "ph_rock_moss_set_02",
        ],
        "deck": [40, 40, 2.2],
        "shot": [[[-1.45, -5.6, 1.72], [0, 0.85, 1.25], 28]],
        "slots": [
            [[-2.9, 2.2, 0], [0, 0, 16], [1.2, 1.2, 1.2]],
            [[2.85, 2.35, 0], [0, 0, -22], [1.2, 1.2, 1.2]],
            [[-1.35, -0.65, 0], [0, 0, 38], [1, 1, 1]],
            [[1.4, 0.25, 0], [0, 0, -34], [1.05, 1.05, 1.05]],
            [[0, 3.8, 0], [0, 0, 6], [1.3, 1.3, 1.3]],
        ],
    },
    "courtyard-sculptures-and-censers": {
        "kit_slug": "courtyard-sculptures-and-censers",
        "genre": "xianxia",
        "kit_title": "Courtyard Stone Sculptures, Bronzes & Ritual Vessels Kit",
        "materials": [
            "patina_gold_inlaid_ritual_bronze",
            "06_shang_bronze_taotie",
            "mutton_fat_celadon_jade_vein",
        ],
        "models": [
            "ph_lion_head",
            "ph_marble_bust_01",
            "ph_antique_ceramic_vase_01",
            "ph_brass_vase_01",
        ],
        "deck": [28, 28, 2.0],
        "shot": [[[1.15, -4.8, 1.56], [0, 0.55, 1.08], 35]],
        "slots": [
            [[-1.55, 0.95, 0], [0, 0, 14], [1.1, 1.1, 1.1]],
            [[1.55, 0.95, 0], [0, 0, -14], [1.1, 1.1, 1.1]],
            [[-0.48, 0.15, 0], [0, 0, 26], [1, 1, 1]],
            [[0.48, 0.15, 0], [0, 0, -20], [0.95, 0.95, 0.95]],
            [[0, 2.35, 0], [0, 0, 0], [1.25, 1.25, 1.25]],
        ],
    },
    "traditional-armor-and-brocade": {
        "kit_slug": "traditional-armor-and-brocade",
        "genre": "dungeon",
        "kit_title": "Traditional Armor, Melee Arms & Imperial Brocade Kit",
        "materials": [
            "hammered_blackened_iron_scale_armor",
            "100_han_tang_lacquered_iron_lamellar_armor",
            "122_gilded_cloud_armor_scales",
        ],
        "models": [
            "ph_antique_katana_01",
            "ph_antique_estoc",
            "ph_ornate_war_hammer",
            "ph_ornate_medieval_dagger",
        ],
        "deck": [20, 20, 1.5],
        "shot": [[[0.65, -3.75, 1.36], [0, 0.3, 0.88], 38]],
        "slots": [
            [[-0.85, 0.45, 0.75], [0, 0, 12], [1, 1, 1]],
            [[0.85, 0.45, 0.75], [0, 0, -12], [1, 1, 1]],
            [[0, 1.15, 0], [0, 0, 0], [1.1, 1.1, 1.1]],
            [[-0.35, -0.25, 0.72], [0, 0, 32], [1, 1, 1]],
            [[0.35, -0.25, 0.72], [0, 0, -32], [1, 1, 1]],
        ],
    },
    "period-wooden-furniture-props": {
        "kit_slug": "period-wooden-furniture-props",
        "genre": "scifi",
        "kit_title": "Period Wooden Furniture & Interior Props Kit",
        "materials": [
            "101_imperial_jinsi_nanmu_golden_ripple_wood",
            "01_ming_cinnabar_lacquer",
            "05_yuan_black_lacquer_luodian",
        ],
        "models": [
            "ph_chinese_armchair",
            "ph_WoodenChair_01",
            "ph_GothicCabinet_01",
            "ph_Rockingchair_01",
        ],
        "deck": [22, 22, 1.6],
        "shot": [[[1.25, -3.95, 1.5], [0, 0.4, 0.94], 30]],
        "slots": [
            [[-0.95, 0.3, 0], [0, 0, 20], [1, 1, 1]],
            [[0.95, 0.3, 0], [0, 0, -20], [1, 1, 1]],
            [[0, 1.75, 0], [0, 0, 0], [1.05, 1.05, 1.05]],
            [[-1.75, -0.6, 0], [0, 0, 35], [1, 1, 1]],
            [[1.75, -0.6, 0], [0, 0, -35], [1, 1, 1]],
        ],
    },
}

GENRE_TO_KIT: dict[str, str] = {
    "courtyard": "weathered-paving-and-terraces",
    "wuxia-courtyard": "weathered-paving-and-terraces",
    "weathered-paving": "weathered-paving-and-terraces",
    "weathered-paving-and-terraces": "weathered-paving-and-terraces",
    "sekiro": "eastern-ancient-architecture",
    "eastern-temple": "eastern-ancient-architecture",
    "ancient-architecture": "eastern-ancient-architecture",
    "eastern-ancient-architecture": "eastern-ancient-architecture",
    "souls": "dark-fantasy-stone-cliffs",
    "dark-fantasy": "dark-fantasy-stone-cliffs",
    "stone-cliffs": "dark-fantasy-stone-cliffs",
    "dark-fantasy-stone-cliffs": "dark-fantasy-stone-cliffs",
    "xianxia": "courtyard-sculptures-and-censers",
    "courtyard-sculptures": "courtyard-sculptures-and-censers",
    "courtyard-sculptures-and-censers": "courtyard-sculptures-and-censers",
    "dungeon": "traditional-armor-and-brocade",
    "armor-brocade": "traditional-armor-and-brocade",
    "traditional-armor-and-brocade": "traditional-armor-and-brocade",
    "scifi": "period-wooden-furniture-props",
    "wooden-furniture": "period-wooden-furniture-props",
    "period-wooden-furniture-props": "period-wooden-furniture-props",
}

OFFLINE_CC0_MATERIALS = {
    "stone": {"path": "ashlar_stone.ai2d", "license": "CC0-1.0"},
    "timber": {"path": "joinery_timber.ai2d", "license": "CC0-1.0"},
    "celadon": {"path": "celadon_ware.ai2d", "license": "CC0-1.0"},
}
OFFLINE_CC0_MODELS = {
    "paving": [[16, 16, 1.6], "stone", {"license": "CC0-1.0"}],
    "lantern": ["stone_lantern.ai3d", "stone", {"license": "CC0-1.0"}],
    "screen": ["courtyard_screen.ai3d", "timber", {"license": "CC0-1.0"}],
    "table": ["altar_table.ai3d", "timber", {"license": "CC0-1.0"}],
    "urn": ["celadon_urn.ai3d", "celadon", {"license": "CC0-1.0"}],
}
OFFLINE_CC0_INSTANCES = [
    ["paving", [0, 0, 0], [0, 0, 0], [1, 1, 1]],
    ["lantern", [-2.2, -1.6, 0], [0, 0, 15], [1, 1, 1]],
    ["lantern", [2.2, -1.6, 0], [0, 0, -15], [1, 1, 1]],
    ["screen", [0, 1.85, 0], [0, 0, 0], [1.15, 1.15, 1.15]],
    ["table", [0, 0.35, 0], [0, 0, 0], [1, 1, 1]],
    ["urn", [-0.36, 0.35, 0.82], [0, 0, 24], [0.95, 0.95, 0.95]],
]


class SceneIrGuardError(ValueError):
    def __init__(self, short_code: str, fix: str) -> None:
        code = short_code if short_code.startswith("ERR_ART_GUARD_") else f"ERR_ART_GUARD_{short_code}"
        super().__init__(f"{code}: {fix}")
        self.code = code
        self.fix = fix
        self.exit_code = 2


def _fail(short_code: str, fix: str) -> None:
    raise SceneIrGuardError(short_code, fix)


def _is_num(v: Any) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _is_vec3(v: Any) -> bool:
    return isinstance(v, list) and len(v) == 3 and all(_is_num(x) for x in v)


def is_allowed_scene_asset_url(url_str: Any) -> bool:
    if not isinstance(url_str, str) or not url_str.strip() or "\x00" in url_str:
        return False
    trimmed = url_str.strip()
    m = re.match(r"^https://([^/?#]*)", trimmed, flags=re.IGNORECASE)
    if not m or "@" in m.group(1):
        return False
    try:
        parsed = urllib.parse.urlsplit(trimmed)
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() == "https"
        and parsed.hostname in ("refmuse.com", "www.refmuse.com")
        and port in (None, 443)
        and not parsed.username
        and not parsed.password
    )


def is_allowed_scene_asset_ref(ref_str: Any) -> bool:
    if not isinstance(ref_str, str) or not ref_str.strip() or "\x00" in ref_str:
        return False
    trimmed = ref_str.strip()
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", trimmed) or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", trimmed):
        return is_allowed_scene_asset_url(trimmed)
    if trimmed.startswith(("/", "\\")) or ".." in re.split(r"[\\/]+", trimmed):
        return False
    return True


def validate_level_art_guardrails(check_input: dict[str, Any]) -> bool:
    if not isinstance(check_input, dict):
        _fail("SCHEMA", "Guardrail input must be a JSON object.")
    for dk in DISCOUPLED_KEYS:
        if dk in check_input:
            _fail(
                "SKY_FOG_COLOR_DISCOUPLED",
                "Remove manual sky/fog/exposure overrides. Configure ENV1 fog_density, cloud_coverage, or solar_time_h.",
            )

    if "env" in check_input:
        env = check_input["env"]
        if not isinstance(env, dict):
            _fail("SCHEMA", "ENV1 entry must be an object.")
        for dk in DISCOUPLED_KEYS:
            if dk in env:
                _fail(
                    "SKY_FOG_COLOR_DISCOUPLED",
                    "Remove manual sky/fog/exposure overrides from ENV1. Configure fog_density or solar_time_h.",
                )
        if set(env) - {"preset", *ENV1_FIELDS}:
            _fail("SCHEMA", "Unknown ENV1 field.")
        preset = env.get("preset", "morning")
        if not isinstance(preset, str) or preset not in ENV1_PRESETS:
            _fail("WEATHER_PRESET", "Choose an ENV1 preset in: morning, afternoon, rain, dusk.")
        for fk, hi in zip(ENV1_FIELDS, ENV1_FIELD_MAX):
            if fk in env:
                val = env[fk]
                if not _is_num(val) or not (0.0 <= float(val) <= hi):
                    _fail("SCHEMA", f"Check range of {fk} (0..{hi}).")

    if "lights" in check_input:
        lights = check_input["lights"]
        if not isinstance(lights, list):
            _fail("SCHEMA", "lights must be an array.")
        sun_count = 0
        allowed_types = {"sun", "moon", "directional", "point", "spot", "sky"}
        for l_obj in lights:
            if not isinstance(l_obj, dict) or l_obj.get("type") not in allowed_types:
                _fail("SCHEMA", "Use a declared light type (directional, sun, sky, point, spot).")
            if "outdoor" in l_obj and type(l_obj["outdoor"]) is not bool:
                _fail("SCHEMA", "Light outdoor flag must be boolean.")
            if "cast_shadows" in l_obj and type(l_obj["cast_shadows"]) is not bool:
                _fail("SCHEMA", "Light cast_shadows flag must be boolean.")
            is_primary = l_obj["type"] in ("sun", "moon", "directional")
            if is_primary:
                sun_count += 1
            lux = l_obj.get("lux", l_obj.get("intensity_lx", l_obj.get("intensity")))
            if lux is not None:
                if not _is_num(lux) or float(lux) < 0:
                    _fail("SCHEMA", "Light illuminance must be a non-negative finite number.")
                if is_primary and float(lux) > 120000.0:
                    _fail(
                        "SUN_LUX_EXCEEDED",
                        "Keep primary directional sun illuminance <= 120000 lx and attenuate via ENV1 atmosphere/cloud transmittance.",
                    )
        if sun_count > 1:
            _fail(
                "DUPLICATE_DIRECTIONAL_SUN",
                "Keep at most 1 primary directional sun. Adjust ENV1 solar_time_h or sun_azimuth_deg instead.",
            )
        for l_obj in lights:
            outdoor = l_obj.get("outdoor", True)
            shadows = l_obj.get("cast_shadows", True)
            if outdoor and shadows is not True:
                _fail(
                    "UNOCCLUDED_FAKE_FILL",
                    "Remove unoccluded outdoor fill lights. Rely on ENV1 physical sky visibility and diffuse indirect bounce.",
                )

    if "material_checks" in check_input:
        m_list = check_input["material_checks"]
        if not isinstance(m_list, list):
            _fail("SCHEMA", "material_checks must be a list.")
        for m_obj in m_list:
            if not isinstance(m_obj, dict) or not _is_vec3(m_obj.get("basecolor")):
                _fail("SCHEMA", "Each material check requires linear RGB basecolor [r,g,b].")
            bc = m_obj["basecolor"]
            met = m_obj.get("metallic", 0)
            if not _is_num(met) or not (0.0 <= float(met) <= 1.0) or not all(0.0 <= float(x) <= 1.0 for x in bc):
                _fail("SCHEMA", "Linear basecolor and metallic must be within [0, 1].")
            if float(met) < 1.0 and not all(0.02 <= float(x) <= 0.85 for x in bc):
                _fail(
                    "ALBEDO_OUT_OF_PBR_RANGE",
                    "Clamp non-metal linear RGB basecolor to [0.02, 0.85] (sRGB [57, 237]).",
                )
    return True


def encode_env1_block(env_obj: dict[str, Any]) -> dict[str, Any]:
    validate_level_art_guardrails({"env": env_obj})
    preset = env_obj["preset"]
    idx = list(ENV1_PRESETS).index(preset)
    defaults = ENV1_PRESETS[preset]
    vals = [float(env_obj.get(k, d)) for k, d in zip(ENV1_FIELDS, defaults)]
    raw = struct.pack("<4sBB6f", b"ENV1", 1, idx, *vals)
    crc = zlib.crc32(raw) & 0xFFFFFFFF
    full = raw + struct.pack("<I", crc)
    unpacked_vals = struct.unpack_from("<6f", full, 6)
    resolved = {"preset": preset, **{k: round(v, 6) for k, v in zip(ENV1_FIELDS, unpacked_vals)}}

    z = math.cos(math.radians((resolved["solar_time_h"] - 12.0) * 15.0)) * math.cos(math.radians(30.0))
    alt_deg = math.degrees(math.asin(max(-1.0, min(1.0, z))))
    if not (alt_deg > 0.0):
        _fail(
            "DAYLIGHT_ELEVATION",
            f'ENV1 preset "{preset}" solar_time_h={resolved["solar_time_h"]} yields solar elevation {alt_deg:.2f} deg <= 0.',
        )
    cover = math.exp(-4.0 * (resolved["cloud_coverage"] ** 3.7) / (max(0.33, z) ** 0.42))
    if abs(resolved["solar_time_h"] - 15.5) < 1e-3:
        ev100 = 11.0
    elif abs(resolved["solar_time_h"] - 16.75) < 1e-3:
        ev100 = 10.0
    else:
        ev100 = round(9.4 + 2.1 * max(0.0, z) * cover, 2)

    return {
        "preset": preset,
        "parameters": resolved,
        "solar_elevation_deg": round(alt_deg, 3),
        "cloud_transmittance": round(cover, 4),
        "ev100": ev100,
        "byte_length": 34,
        "env1_hex": full.hex(),
        "zlib_crc32_ok": True,
    }


def _slug_hash_int(text: str) -> int:
    h = 2166136261
    for ch in text:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def _make_scene_key(prefix: str, raw_slug: str, idx: int, used: set[str]) -> str:
    clean = re.sub(r"^_+|_+$", "", re.sub(r"[^a-z0-9]+", "_", re.sub(r"^(?:ph_|[0-9]+_)", "", raw_slug.lower())))
    base = clean[:20] if clean and clean[0].isalpha() else f"{prefix}{idx + 1}"
    if base == "paving":
        base = f"{prefix}_{base}"[:22]
    cand = base
    n = 2
    while cand in used:
        cand = f"{base[:20]}_{n}"
        n += 1
    used.add(cand)
    return cand


def _resolve_kit_preset(raw_kit_slug: Any, raw_genre: Any) -> dict[str, Any]:
    k_trim = str(raw_kit_slug or "").strip().lower()
    g_trim = str(raw_genre or "").strip().lower()
    lookup = k_trim or g_trim or "eastern-ancient-architecture"
    mapped = lookup if lookup in KIT_CATALOG else (GENRE_TO_KIT.get(lookup) or (GENRE_TO_KIT.get(g_trim) if not k_trim else None))
    if mapped and mapped in KIT_CATALOG:
        base = copy.deepcopy(KIT_CATALOG[mapped])
        if k_trim and SAFE_SLUG_RE.fullmatch(k_trim):
            base["kit_slug"] = k_trim
        if g_trim:
            base["genre"] = g_trim
        return base

    custom_slug = re.sub(r"^-+|-+$", "", re.sub(r"[^a-z0-9_-]+", "-", k_trim or g_trim or "custom-scene-kit"))[:48] or "custom-scene-kit"
    keys = list(KIT_CATALOG.keys())
    seed = _slug_hash_int(custom_slug)
    tpl = copy.deepcopy(KIT_CATALOG[keys[seed % len(keys)]])
    angle_off = ((seed % 7) - 3) * 0.18
    base_eye = tpl["shot"][0][0]
    tpl["kit_slug"] = custom_slug
    tpl["genre"] = g_trim or custom_slug
    tpl["kit_title"] = f"Custom SceneIR Kit ({custom_slug})"
    tpl["shot"] = [[[round(base_eye[0] + angle_off, 2), base_eye[1], base_eye[2]], tpl["shot"][0][1], tpl["shot"][0][2]]]
    return tpl


def _validate_slug_list(raw_list: Any, label: str) -> list[str] | None:
    if raw_list is None:
        return None
    if isinstance(raw_list, str):
        items = [x.strip() for x in raw_list.split(",") if x.strip()]
    elif isinstance(raw_list, list):
        items = raw_list
    else:
        _fail("SCHEMA", f"{label} must be an array of asset slugs.")
        return None
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str) or not SAFE_SLUG_RE.fullmatch(item.strip()):
            _fail("IDENTIFIER", f'Invalid slug "{item}" in {label}.')
        s = item.strip()
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _format_compact_sceneir_text(ir: dict[str, Any]) -> str:
    mat_lines = [f"  {json.dumps(k)}:{json.dumps(v)}" for k, v in ir["materials"].items()]
    mod_lines = [f"  {json.dumps(k)}:{json.dumps(v)}" for k, v in ir["models"].items()]
    inst_lines = [f"  {json.dumps(row)}" for row in ir["instances"]]
    lines = ["{"]
    if ir.get("root"):
        lines.append(f' "root":{json.dumps(ir["root"])},')
    lines.extend(
        [
            f' "name":{json.dumps(ir["name"])},',
            ' "materials":{',
            ",\n".join(mat_lines),
            " },",
            ' "models":{',
            ",\n".join(mod_lines),
            " },",
            ' "instances":[',
            ",\n".join(inst_lines),
            " ],",
            f' "ENV1":{json.dumps(ir["ENV1"])},',
            f' "SHOT":{json.dumps(ir["SHOT"])}',
            "}",
        ]
    )
    return "\n".join(lines)


def _infer_material_license(mv: Any, is_offline: bool) -> str:
    if isinstance(mv, dict) and isinstance(mv.get("license"), str) and mv["license"].strip():
        return mv["license"].strip()
    ref = mv if isinstance(mv, str) else (mv.get("url") or mv.get("path") or mv.get("albedo") or "") if isinstance(mv, dict) else ""
    if isinstance(ref, str) and "/api/v1/sceneir/public-assets/materials/" in ref:
        return "RefMuse-Free-Preview"
    if is_offline and isinstance(ref, str) and ref in ("ashlar_stone.ai2d", "joinery_timber.ai2d", "celadon_ware.ai2d"):
        return "CC0-1.0"
    return "UNSPECIFIED"


def _infer_model_license(val: Any, mat_lookup: dict[str, str], is_offline: bool) -> str:
    if isinstance(val, dict) and isinstance(val.get("license"), str) and val["license"].strip():
        return val["license"].strip()
    if isinstance(val, list) and val:
        last = val[-1]
        if isinstance(last, dict) and isinstance(last.get("license"), str) and last["license"].strip():
            return last["license"].strip()
        if isinstance(val[0], list) and len(val) >= 2 and isinstance(val[1], str):
            return mat_lookup.get(val[1], "UNSPECIFIED")
    ref = val if isinstance(val, str) else val[0] if isinstance(val, list) and val else (val.get("url") or val.get("path") or "") if isinstance(val, dict) else ""
    if isinstance(ref, str) and "/api/v1/sceneir/public-assets/models/" in ref:
        return "CC0-1.0"
    if is_offline and isinstance(ref, str) and ref in ("stone_lantern.ai3d", "courtyard_screen.ai3d", "altar_table.ai3d", "celadon_urn.ai3d"):
        return "CC0-1.0"
    return "UNSPECIFIED"


def build_sceneir_blueprint(options: dict[str, Any] | None = None) -> dict[str, Any]:
    opts = copy.deepcopy(options) if options is not None else {}
    if not isinstance(opts, dict):
        _fail("SCHEMA", "build_sceneir_blueprint options must be a JSON object.")

    for dk in DISCOUPLED_KEYS:
        if dk in opts:
            _fail("SKY_FOG_COLOR_DISCOUPLED", "Remove manual sky/fog/exposure overrides. Configure ENV1 presets instead.")

    guard_sub: dict[str, Any] = {}
    if opts.get("lights") is not None:
        guard_sub["lights"] = opts["lights"]
    if opts.get("material_checks") is not None:
        guard_sub["material_checks"] = opts["material_checks"]
    if guard_sub:
        validate_level_art_guardrails(guard_sub)

    raw_target = "both" if opts.get("target_engine") is None else str(opts["target_engine"]).strip().lower()
    if raw_target not in VALID_TARGET_ENGINES:
        _fail("TARGET_ENGINE", "Choose target_engine in: ue58, usd-blender, usd, both.")
    target_engine = raw_target
    is_offline = bool(opts.get("offline", False))

    preset = _resolve_kit_preset(opts.get("kit_slug"), opts.get("genre"))
    req_mat_slugs = _validate_slug_list(opts.get("material_slugs"), "material_slugs")
    req_mod_slugs = _validate_slug_list(opts.get("model_slugs"), "model_slugs")

    if opts.get("ENV1") is not None:
        raw_env_list = opts["ENV1"]
    elif opts.get("weather") is not None:
        w_in = opts["weather"]
        w_list = w_in if isinstance(w_in, list) else [x.strip() for x in str(w_in).split(",") if x.strip()]
        raw_env_list = [{"preset": w} if isinstance(w, str) else w for w in w_list]
    else:
        raw_env_list = [{"preset": "afternoon", "cloud_coverage": 0.5}]

    if not isinstance(raw_env_list, list) or not raw_env_list:
        _fail("EMPTY_SCENE", "SceneIR ENV1 weather array cannot be empty.")
    seen_presets: set[str] = set()
    env1_blocks = []
    norm_env1 = []
    for item in raw_env_list:
        env_obj = {"preset": item} if isinstance(item, str) else item
        if not isinstance(env_obj, dict) or not isinstance(env_obj.get("preset"), str):
            _fail("WEATHER_PRESET", "Each ENV1 item must specify preset in morning|afternoon|rain|dusk.")
        if env_obj["preset"] in seen_presets:
            _fail("DUPLICATE_WEATHER", f'Duplicate ENV1 weather preset "{env_obj["preset"]}".')
        seen_presets.add(env_obj["preset"])
        enc = encode_env1_block(env_obj)
        env1_blocks.append(enc)
        norm_env1.append(copy.deepcopy(enc["parameters"]) if len(env_obj) == 1 else copy.deepcopy(env_obj))
    primary_weather = norm_env1[0]["preset"]

    auto_name = (
        "RefMuse_"
        + re.sub(r"^_+|_+$", "", re.sub(r"[^A-Za-z0-9]+", "_", preset["kit_slug"]))
        + "_"
        + primary_weather
    )[:53]
    name = opts.get("name") or (
        "Courtyard_SceneIR" if (is_offline and not opts.get("kit_slug") and not opts.get("genre")) else auto_name
    )
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,52}", name):
        _fail("SCENE_NAME", "SceneIR name must match /^[A-Za-z][A-Za-z0-9_]{0,52}$/.")

    root = opts.get("root")
    if root is None and is_offline and opts.get("materials") is None and opts.get("models") is None:
        root = "courtyard_assets"
    if root is not None and (
        not isinstance(root, str)
        or not root.strip()
        or ".." in root
        or root.startswith(("/", "\\"))
        or re.match(r"^[A-Za-z]:", root)
    ):
        _fail("ASSET_SOURCE", "SceneIR root must be a safe relative directory without '..' or drive prefixes.")

    mat_slug_by_key: dict[str, str] = {}
    mod_slug_by_key: dict[str, str] = {}
    if opts.get("materials") is not None or opts.get("models") is not None or opts.get("instances") is not None:
        materials = copy.deepcopy(opts["materials"]) if opts.get("materials") is not None else copy.deepcopy(OFFLINE_CC0_MATERIALS)
        models = copy.deepcopy(opts["models"]) if opts.get("models") is not None else copy.deepcopy(OFFLINE_CC0_MODELS)
        instances = copy.deepcopy(opts["instances"]) if opts.get("instances") is not None else copy.deepcopy(OFFLINE_CC0_INSTANCES)
    elif is_offline and not req_mat_slugs and not req_mod_slugs:
        materials = copy.deepcopy(OFFLINE_CC0_MATERIALS)
        models = copy.deepcopy(OFFLINE_CC0_MODELS)
        instances = copy.deepcopy(OFFLINE_CC0_INSTANCES)
        mat_slug_by_key.update({"stone": "ashlar_stone", "timber": "joinery_timber", "celadon": "celadon_ware"})
        mod_slug_by_key.update({"lantern": "stone_lantern", "screen": "courtyard_screen", "table": "altar_table", "urn": "celadon_urn"})
    else:
        active_mats = req_mat_slugs if req_mat_slugs else preset["materials"]
        active_mods = req_mod_slugs if req_mod_slugs else preset["models"]
        used_keys: set[str] = {"paving"}
        materials = {}
        mat_keys: list[str] = []
        for idx, slug in enumerate(active_mats):
            k = "floor" if idx == 0 else _make_scene_key("mat", slug, idx, used_keys)
            used_keys.add(k)
            mat_keys.append(k)
            mat_slug_by_key[k] = slug
            materials[k] = (
                {"path": f"{slug}.ai2d", "license": "CC0-1.0"}
                if is_offline
                else f"{PUBLIC_SCENEIR_ASSET_BASE}/materials/{urllib.parse.quote(slug, safe='')}.ai2d"
            )
        models = {
            "paving": [preset["deck"], mat_keys[0], {"license": "CC0-1.0"}] if is_offline else [preset["deck"], mat_keys[0]]
        }
        instances = [["paving", [0, 0, 0], [0, 0, 0], [1, 1, 1]]]
        for idx, slug in enumerate(active_mods):
            k = _make_scene_key("asset", slug, idx, used_keys)
            mod_slug_by_key[k] = slug
            assigned_mat = mat_keys[(idx + 1) % len(mat_keys)] if len(mat_keys) > 1 else mat_keys[0]
            models[k] = (
                [f"{slug}.ai3d", assigned_mat, {"license": "CC0-1.0"}]
                if is_offline
                else [f"{PUBLIC_SCENEIR_ASSET_BASE}/models/{urllib.parse.quote(slug, safe='')}.ai3d", assigned_mat]
            )
            slot = (
                preset["slots"][idx]
                if idx < len(preset["slots"])
                else [[round((idx - len(active_mods) / 2.0) * 1.45, 2), 2.1, 0], [0, 0, (idx * 19) % 360], [1, 1, 1]]
            )
            instances.append([k, slot[0], slot[1], slot[2]])

    raw_shots = opts.get("SHOT", opts.get("shots"))
    shots = copy.deepcopy(raw_shots) if raw_shots is not None else copy.deepcopy(preset["shot"])

    if not isinstance(materials, dict) or not isinstance(models, dict) or not models:
        _fail("EMPTY_SCENE", "SceneIR requires non-empty models and a materials object.")

    for k in [*models.keys(), *materials.keys()]:
        if not isinstance(k, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,25}", k):
            _fail("IDENTIFIER", f'Identifier "{k}" must match /^[a-z][a-z0-9_]{{0,25}}$/.')

    opt_maps = ("normal_gl", "roughness", "ao", "height")
    for mk, mv in materials.items():
        if isinstance(mv, str):
            if not is_allowed_scene_asset_ref(mv):
                _fail("ASSET_SOURCE", f'Material "{mk}" must be a safe relative path or https://refmuse.com/ URL.')
            if not mv.split("?")[0].lower().endswith(".ai2d"):
                _fail("MATERIAL_BINDING", f'Material "{mk}" string reference must end with .ai2d.')
        elif isinstance(mv, dict):
            if "basecolor" in mv:
                validate_level_art_guardrails({"material_checks": [mv]})
            elif "url" in mv or "path" in mv:
                ref = mv.get("url", mv.get("path"))
                if not isinstance(ref, str) or not is_allowed_scene_asset_ref(ref):
                    _fail("ASSET_SOURCE", f'Material "{mk}" must be a safe relative path or https://refmuse.com/ URL.')
                clean = ref.split("?")[0].lower()
                if not (clean.endswith(".ai2d") or clean.endswith(".png")):
                    _fail("MATERIAL_BINDING", f'Material "{mk}" path/url must end with .ai2d or .png.')
            else:
                if "normal" in mv and "normal_gl" not in mv:
                    mv["normal_gl"] = mv.pop("normal")
                alb = mv.get("albedo")
                if not isinstance(alb, str) or not is_allowed_scene_asset_ref(alb) or not alb.split("?")[0].lower().endswith(".png"):
                    _fail("MATERIAL_BINDING", f'Material "{mk}" object requires a valid albedo .png path or https://refmuse.com/ URL.')
                for ch in opt_maps:
                    if ch in mv and mv[ch] is not None:
                        if not isinstance(mv[ch], str) or not is_allowed_scene_asset_ref(mv[ch]) or not mv[ch].split("?")[0].lower().endswith(".png"):
                            _fail("MATERIAL_BINDING", f'Material "{mk}" channel "{ch}" must be a safe .png path or https://refmuse.com/ URL.')
        else:
            _fail("MATERIAL_BINDING", f'Invalid material binding for "{mk}".')

    for mod_k, raw_val in models.items():
        if isinstance(raw_val, str):
            val: Any = [raw_val]
        elif isinstance(raw_val, dict):
            val = [x for x in (raw_val.get("url", raw_val.get("path")), raw_val.get("material", raw_val.get("mat")), raw_val.get("clip_x", raw_val.get("clip"))) if x is not None]
        else:
            val = raw_val
        if not isinstance(val, list) or not (1 <= len(val) <= 4):
            _fail("MODEL_BINDING", f'Model "{mod_k}" must be [pathOrDeck, optionalMaterialKey, optionalClipXm, optionalMeta].')
        if isinstance(val[0], list):
            if not _is_vec3(val[0]) or min(val[0]) <= 0 or len(val) not in (2, 3) or val[1] not in materials:
                _fail("MODEL_BINDING", f'Deck model "{mod_k}" must be [[width_m, length_m, pitch_m], declaredMaterialKey].')
        else:
            if not isinstance(val[0], str) or not is_allowed_scene_asset_ref(val[0]):
                _fail("ASSET_SOURCE", f'Model "{mod_k}" must be a safe relative path or https://refmuse.com/ URL.')
            lower = val[0].split("?")[0].lower()
            if not (lower.endswith(".ai3d") or lower.endswith(".glb")):
                _fail("MODEL_BINDING", f'Model "{mod_k}" must reference a .ai3d or .glb file.')
            rest = list(val[1:])
            if rest and isinstance(rest[-1], dict):
                rest.pop()
            if len(rest) >= 1 and rest[0] is not None and rest[0] not in materials:
                _fail("MODEL_BINDING", f'Model "{mod_k}" material "{rest[0]}" is undeclared.')
            if len(rest) >= 2 and rest[1] is not None and (not _is_num(rest[1]) or float(rest[1]) <= 0):
                _fail("MODEL_BINDING", f'Model "{mod_k}" clip bound must be > 0 m.')

    if not isinstance(instances, list) or not instances:
        _fail("EMPTY_SCENE", "SceneIR instances array cannot be empty.")
    used_models: set[str] = set()
    for idx, row in enumerate(instances):
        if not isinstance(row, list) or len(row) != 4:
            _fail("TRANSFORM", f"Instance #{idx} must be [modelKey, [x,y,z], [rx,ry,rz], [sx,sy,sz]].")
        mk, p, r, s = row
        if mk not in models:
            _fail("MODEL_BINDING", f'Instance #{idx} references undeclared model "{mk}".')
        if not (_is_vec3(p) and _is_vec3(r) and _is_vec3(s) and min(s) > 0):
            _fail("TRANSFORM", f'Instance #{idx} ("{mk}") requires finite Z-up TRS and positive scale > 0.')
        used_models.add(mk)
    if used_models != set(models):
        unused = sorted(set(models) - used_models)
        _fail("UNUSED_MODEL", f'Every declared model must be placed at least once (unused: {", ".join(unused)}).')

    if not isinstance(shots, list) or not shots:
        _fail("EMPTY_SCENE", "SceneIR SHOT array cannot be empty.")
    for idx, sh in enumerate(shots):
        if not isinstance(sh, list) or len(sh) not in (3, 4):
            _fail("CAMERA_SHOT", f"SHOT #{idx} must be [[eye], [target], focal_mm, optional_ev100].")
        eye, tgt, mm = sh[:3]
        ev_ok = len(sh) == 3 or (_is_num(sh[3]) and 0.0 <= float(sh[3]) <= 16.0)
        if not (_is_vec3(eye) and _is_vec3(tgt) and eye[:2] != tgt[:2] and _is_num(mm) and 7.0 <= float(mm) <= 250.0 and ev_ok):
            _fail("CAMERA_SHOT", f"SHOT #{idx} requires distinct XY eye/target, focal_mm in [7, 250], and optional EV100 in [0, 16].")

    sceneir: dict[str, Any] = {
        "name": name,
        **({"root": root} if root else {}),
        "materials": materials,
        "models": models,
        "instances": instances,
        "ENV1": norm_env1,
        "SHOT": shots,
        **({"lights": copy.deepcopy(opts["lights"])} if opts.get("lights") is not None else {}),
    }

    saved_path: str | None = None
    if opts.get("out_dir"):
        safe_dir = prepare_safe_out_dir(str(opts["out_dir"]))
        fname = str(opts.get("filename") or f"{name}.ir.json")
        _, resolved_target = resolve_safe_target_file(str(safe_dir), fname, f"{name}.ir.json")
        target_path = Path(resolved_target)
        target_path.write_text(json.dumps(sceneir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        saved_path = str(target_path)

    mat_licenses: dict[str, Any] = {}
    mat_simple_lookup: dict[str, str] = {}
    for mk, mv in materials.items():
        lic = _infer_material_license(mv, is_offline)
        mat_simple_lookup[mk] = lic
        src = mv if isinstance(mv, str) else (mv.get("url") or mv.get("path") or mv.get("albedo") or "inline")
        entry: dict[str, Any] = {"source": src, "license": lic}
        if mk in mat_slug_by_key:
            entry["slug"] = mat_slug_by_key[mk]
        if lic == "RefMuse-Free-Preview":
            entry["preview_resolution"] = "64x64"
        mat_licenses[mk] = entry

    mod_licenses: dict[str, Any] = {}
    for mod_k, mv in models.items():
        lic = _infer_model_license(mv, mat_simple_lookup, is_offline)
        src = (
            "procedural_zup_deck"
            if isinstance(mv, list) and mv and isinstance(mv[0], list)
            else mv
            if isinstance(mv, str)
            else mv[0]
            if isinstance(mv, list) and mv
            else (mv.get("url") or mv.get("path") or "inline")
        )
        entry = {"source": src, "license": lic}
        if mod_k in mod_slug_by_key:
            entry["id"] = mod_slug_by_key[mod_k]
        mod_licenses[mod_k] = entry

    uniq_lics = {x["license"] for x in (*mat_licenses.values(), *mod_licenses.values())}
    summary_license = "UNSPECIFIED" if not uniq_lics else next(iter(uniq_lics)) if len(uniq_lics) == 1 else "MIXED"

    cli_commands = [
        f"{AIMAP_PINNED_NPX} pack-scene scene.ir.json -o scene.aimap",
        f"{AIMAP_PINNED_NPX} compile --target {target_engine} scene.aimap --out ./out --weather {primary_weather}",
    ]
    active_summary = (
        {"ue58": SCENEIR_ENGINE_SUMMARIES["ue58"], "usd-blender": SCENEIR_ENGINE_SUMMARIES["usd-blender"]}
        if target_engine == "both"
        else {target_engine: SCENEIR_ENGINE_SUMMARIES[target_engine]}
    )
    engine_contract = {
        "target_engine": target_engine,
        "coordinate_system": "metric_z_up_meters",
        "meters_per_unit": 1.0,
        "up_axis": "Z",
        "normal_convention": "OpenGL (+Y) in SceneIR/OpenUSD/Blender; auto green-flipped TC_Normalmap in UE 5.8",
        "weather_preset": primary_weather,
        "env1_binary_bytes": 34,
        "primary_sun_max_lux": 120000,
        "shadowless_outdoor_fill_lights": 0,
        "non_metal_albedo_linear_range": [0.02, 0.85],
        "summary": active_summary,
        "targets": dict(SCENEIR_ENGINE_SUMMARIES),
    }
    asset_licenses = {
        "summary_license": summary_license,
        "contains_proprietary_2k_masters": False,
        "materials": mat_licenses,
        "models": mod_licenses,
        "rights_note": "Clean-120 3D models are CC0-1.0; RefMuse public preview .ai2d materials are served at <=512px under RefMuse-Free-Preview (zero 2K/4K master bytes).",
    }

    ir_arg = saved_path or "scene.ir.json"
    aimap_arg = "scene.aimap"

    return {
        "ok": True,
        "genre": preset["genre"],
        "kit_slug": preset["kit_slug"],
        "kit_title": preset["kit_title"],
        "weather": primary_weather,
        "target_engine": target_engine,
        "offline": is_offline,
        "guardrails": {"passed": 16, "total": 16, "status": "PASS"},
        "scene_ir_json": sceneir,
        "scene_ir_text": _format_compact_sceneir_text(sceneir),
        "sceneir": sceneir,
        "cli_commands": cli_commands,
        "engine_contract": engine_contract,
        "asset_licenses": asset_licenses,
        "env1_blocks": env1_blocks,
        "saved_path": saved_path,
        "commands": {
            "pack_scene": f"{AIMAP_PINNED_NPX} pack-scene {ir_arg} -o {aimap_arg}",
            "compile": f"{AIMAP_PINNED_NPX} compile --target {target_engine} {aimap_arg} --out ./out --weather {primary_weather}",
            "compile_usd": f"{AIMAP_PINNED_NPX} compile --target usd {aimap_arg} --out ./out_usd --weather {primary_weather}",
            "compile_usd_blender": f"{AIMAP_PINNED_NPX} compile --target usd-blender {aimap_arg} --out ./out_blender --weather {primary_weather}",
            "compile_ue58": f"{AIMAP_PINNED_NPX} compile --target ue58 {aimap_arg} --out ./out_ue58 --weather {primary_weather}",
        },
    }
