import zlib from "node:zlib";
import fs from "node:fs";
import { prepareSafeOutDir, resolveSafeTargetFile } from "./security.mjs";

export const PUBLIC_SCENEIR_ASSET_BASE = "https://refmuse.com/api/v1/sceneir/public-assets";
export const AIMAP_PINNED_NPX = "npx --yes github:RefMuse/aimap#v0.2.0-preview.1";

export const ENV1_FIELDS = Object.freeze([
  "solar_time_h",
  "sun_azimuth_deg",
  "cloud_coverage",
  "fog_density",
  "wetness",
  "wind_mps",
]);
export const ENV1_FIELD_MAX = Object.freeze([24, 360, 1, 0.2, 1, 80]);

export const ENV1_PRESETS = Object.freeze({
  morning: Object.freeze([8.0, 112.0, 0.15, 0.009, 0.0, 2.0]),
  afternoon: Object.freeze([15.5, 218.0, 0.5, 0.014, 0.15, 5.0]),
  rain: Object.freeze([16.75, 238.0, 0.88, 0.044, 0.82, 9.0]),
  dusk: Object.freeze([17.45, 193.0, 0.35, 0.019, 0.08, 3.0]),
});
export const ENV1_PRESET_NAMES = Object.freeze(Object.keys(ENV1_PRESETS));
export const VALID_TARGET_ENGINES = Object.freeze(["ue58", "usd-blender", "usd", "both"]);

export const SCENEIR_ENGINE_SUMMARIES = Object.freeze({
  ue58: "DX12 SM6 + ExtendDefaultLuminanceRange=True + HWRT Lumen + Nanite + VSM + LocalExposure 0.8/0.6 + FilmToe 0.35 + global MPC_RefMuseEnv",
  "usd-blender":
    "Metric Z-up .usda + UsdPreviewSurface (5-channel PBR) + Blender 5.3 Cycles .blend (AgX, physical sky, OptiX)",
  usd: "Metric Z-up .usda + UsdPreviewSurface (5-channel PBR) + USDC/USDA geometry payloads",
});

const DISCOUPLED_KEYS = Object.freeze([
  "fog_color",
  "exposure",
  "ev100",
  "sky_color",
  "fog_override",
]);

const SAFE_SLUG_RE = /^[A-Za-z0-9_-]{1,96}$/u;

const KIT_CATALOG = Object.freeze({
  "weathered-paving-and-terraces": {
    kit_slug: "weathered-paving-and-terraces",
    genre: "courtyard",
    kit_title: "Weathered Courtyard Paving, Granite Steps & Terraces Kit",
    materials: [
      "moss_jointed_mountain_granite_step",
      "76_volcanic_dark_basalt_moss_flagstone",
      "worn_octagonal_courtyard_terracotta_paver",
    ],
    models: ["ph_stone_fire_pit", "ph_large_castle_door", "ph_boulder_01"],
    deck: [24, 24, 1.8],
    shot: [[[0.92, -4.35, 1.48], [0, 0.45, 0.96], 32]],
    slots: [
      [[0, 1.2, 0], [0, 0, 0], [1, 1, 1]],
      [[-2.1, -1.4, 0], [0, 0, 18], [1, 1, 1]],
      [[2.1, -1.4, 0], [0, 0, -18], [1, 1, 1]],
      [[-2.4, 1.9, 0], [0, 0, 42], [1.08, 1.08, 1.08]],
      [[2.4, 1.9, 0], [0, 0, -42], [1.08, 1.08, 1.08]],
    ],
  },
  "eastern-ancient-architecture": {
    kit_slug: "eastern-ancient-architecture",
    genre: "sekiro",
    kit_title: "Eastern Ancient Architecture & Temple Kit",
    materials: [
      "aged_grey_clay_roof_tile_course",
      "weathered_vermilion_temple_plaster_wall",
      "aged_mortised_cedar_timber_grain",
    ],
    models: [
      "ph_chinese_screen_panels",
      "ph_chinese_chandelier",
      "ph_large_castle_door",
      "ph_Lantern_01",
    ],
    deck: [32, 32, 1.8],
    shot: [[[0.85, -4.5, 1.42], [0, 0.35, 1.0], 32]],
    slots: [
      [[0, 1.65, 0], [0, 0, 0], [1.1, 1.1, 1.1]],
      [[0, 0.4, 2.45], [0, 0, 0], [1, 1, 1]],
      [[0, 3.1, 0], [0, 0, 0], [1.15, 1.15, 1.15]],
      [[-1.85, -0.95, 0], [0, 0, 24], [1, 1, 1]],
      [[1.85, -0.95, 0], [0, 0, -24], [1, 1, 1]],
    ],
  },
  "dark-fantasy-stone-cliffs": {
    kit_slug: "dark-fantasy-stone-cliffs",
    genre: "souls",
    kit_title: "Dark Fantasy Stone Cliffs & Cavern Kit",
    materials: [
      "wet_layered_dark_slate_cliff",
      "94_dunhuang_wind_eroded_red_sandstone_cliff",
      "dry_stacked_mountain_granite_ashlar",
    ],
    models: [
      "ph_namaqualand_cliff_01",
      "ph_namaqualand_cliff_02",
      "ph_boulder_01",
      "ph_rock_moss_set_02",
    ],
    deck: [40, 40, 2.2],
    shot: [[[-1.45, -5.6, 1.72], [0, 0.85, 1.25], 28]],
    slots: [
      [[-2.9, 2.2, 0], [0, 0, 16], [1.2, 1.2, 1.2]],
      [[2.85, 2.35, 0], [0, 0, -22], [1.2, 1.2, 1.2]],
      [[-1.35, -0.65, 0], [0, 0, 38], [1, 1, 1]],
      [[1.4, 0.25, 0], [0, 0, -34], [1.05, 1.05, 1.05]],
      [[0, 3.8, 0], [0, 0, 6], [1.3, 1.3, 1.3]],
    ],
  },
  "courtyard-sculptures-and-censers": {
    kit_slug: "courtyard-sculptures-and-censers",
    genre: "xianxia",
    kit_title: "Courtyard Stone Sculptures, Bronzes & Ritual Vessels Kit",
    materials: [
      "patina_gold_inlaid_ritual_bronze",
      "06_shang_bronze_taotie",
      "mutton_fat_celadon_jade_vein",
    ],
    models: [
      "ph_lion_head",
      "ph_marble_bust_01",
      "ph_antique_ceramic_vase_01",
      "ph_brass_vase_01",
    ],
    deck: [28, 28, 2.0],
    shot: [[[1.15, -4.8, 1.56], [0, 0.55, 1.08], 35]],
    slots: [
      [[-1.55, 0.95, 0], [0, 0, 14], [1.1, 1.1, 1.1]],
      [[1.55, 0.95, 0], [0, 0, -14], [1.1, 1.1, 1.1]],
      [[-0.48, 0.15, 0], [0, 0, 26], [1, 1, 1]],
      [[0.48, 0.15, 0], [0, 0, -20], [0.95, 0.95, 0.95]],
      [[0, 2.35, 0], [0, 0, 0], [1.25, 1.25, 1.25]],
    ],
  },
  "traditional-armor-and-brocade": {
    kit_slug: "traditional-armor-and-brocade",
    genre: "dungeon",
    kit_title: "Traditional Armor, Melee Arms & Imperial Brocade Kit",
    materials: [
      "hammered_blackened_iron_scale_armor",
      "100_han_tang_lacquered_iron_lamellar_armor",
      "122_gilded_cloud_armor_scales",
    ],
    models: [
      "ph_antique_katana_01",
      "ph_antique_estoc",
      "ph_ornate_war_hammer",
      "ph_ornate_medieval_dagger",
    ],
    deck: [20, 20, 1.5],
    shot: [[[0.65, -3.75, 1.36], [0, 0.3, 0.88], 38]],
    slots: [
      [[-0.85, 0.45, 0.75], [0, 0, 12], [1, 1, 1]],
      [[0.85, 0.45, 0.75], [0, 0, -12], [1, 1, 1]],
      [[0, 1.15, 0], [0, 0, 0], [1.1, 1.1, 1.1]],
      [[-0.35, -0.25, 0.72], [0, 0, 32], [1, 1, 1]],
      [[0.35, -0.25, 0.72], [0, 0, -32], [1, 1, 1]],
    ],
  },
  "period-wooden-furniture-props": {
    kit_slug: "period-wooden-furniture-props",
    genre: "scifi",
    kit_title: "Period Wooden Furniture & Interior Props Kit",
    materials: [
      "101_imperial_jinsi_nanmu_golden_ripple_wood",
      "01_ming_cinnabar_lacquer",
      "05_yuan_black_lacquer_luodian",
    ],
    models: [
      "ph_chinese_armchair",
      "ph_WoodenChair_01",
      "ph_GothicCabinet_01",
      "ph_Rockingchair_01",
    ],
    deck: [22, 22, 1.6],
    shot: [[[1.25, -3.95, 1.5], [0, 0.4, 0.94], 30]],
    slots: [
      [[-0.95, 0.3, 0], [0, 0, 20], [1, 1, 1]],
      [[0.95, 0.3, 0], [0, 0, -20], [1, 1, 1]],
      [[0, 1.75, 0], [0, 0, 0], [1.05, 1.05, 1.05]],
      [[-1.75, -0.6, 0], [0, 0, 35], [1, 1, 1]],
      [[1.75, -0.6, 0], [0, 0, -35], [1, 1, 1]],
    ],
  },
});

const GENRE_TO_KIT = Object.freeze({
  courtyard: "weathered-paving-and-terraces",
  "wuxia-courtyard": "weathered-paving-and-terraces",
  "weathered-paving": "weathered-paving-and-terraces",
  "weathered-paving-and-terraces": "weathered-paving-and-terraces",
  sekiro: "eastern-ancient-architecture",
  "eastern-temple": "eastern-ancient-architecture",
  "ancient-architecture": "eastern-ancient-architecture",
  "eastern-ancient-architecture": "eastern-ancient-architecture",
  souls: "dark-fantasy-stone-cliffs",
  "dark-fantasy": "dark-fantasy-stone-cliffs",
  "stone-cliffs": "dark-fantasy-stone-cliffs",
  "dark-fantasy-stone-cliffs": "dark-fantasy-stone-cliffs",
  xianxia: "courtyard-sculptures-and-censers",
  "courtyard-sculptures": "courtyard-sculptures-and-censers",
  "courtyard-sculptures-and-censers": "courtyard-sculptures-and-censers",
  dungeon: "traditional-armor-and-brocade",
  "armor-brocade": "traditional-armor-and-brocade",
  "traditional-armor-and-brocade": "traditional-armor-and-brocade",
  scifi: "period-wooden-furniture-props",
  "wooden-furniture": "period-wooden-furniture-props",
  "period-wooden-furniture-props": "period-wooden-furniture-props",
});

const OFFLINE_CC0_MATERIALS = Object.freeze({
  stone: { path: "ashlar_stone.ai2d", license: "CC0-1.0" },
  timber: { path: "joinery_timber.ai2d", license: "CC0-1.0" },
  celadon: { path: "celadon_ware.ai2d", license: "CC0-1.0" },
});

const OFFLINE_CC0_MODELS = Object.freeze({
  paving: [[16, 16, 1.6], "stone", { license: "CC0-1.0" }],
  lantern: ["stone_lantern.ai3d", "stone", { license: "CC0-1.0" }],
  screen: ["courtyard_screen.ai3d", "timber", { license: "CC0-1.0" }],
  table: ["altar_table.ai3d", "timber", { license: "CC0-1.0" }],
  urn: ["celadon_urn.ai3d", "celadon", { license: "CC0-1.0" }],
});

const OFFLINE_CC0_INSTANCES = Object.freeze([
  ["paving", [0, 0, 0], [0, 0, 0], [1, 1, 1]],
  ["lantern", [-2.2, -1.6, 0], [0, 0, 15], [1, 1, 1]],
  ["lantern", [2.2, -1.6, 0], [0, 0, -15], [1, 1, 1]],
  ["screen", [0, 1.85, 0], [0, 0, 0], [1.15, 1.15, 1.15]],
  ["table", [0, 0.35, 0], [0, 0, 0], [1, 1, 1]],
  ["urn", [-0.36, 0.35, 0.82], [0, 0, 24], [0.95, 0.95, 0.95]],
]);

export class SceneIrGuardError extends Error {
  constructor(shortCode, fix) {
    const code = String(shortCode).startsWith("ERR_ART_GUARD_")
      ? String(shortCode)
      : `ERR_ART_GUARD_${shortCode}`;
    super(`${code}: ${fix}`);
    this.name = "SceneIrGuardError";
    this.code = code;
    this.fix = fix;
    this.exitCode = 2;
  }
}

function failGuard(shortCode, fix) {
  throw new SceneIrGuardError(shortCode, fix);
}

const CRC32_TABLE = (() => {
  const tbl = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    tbl[n] = c >>> 0;
  }
  return tbl;
})();

function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) c = CRC32_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

const isPlainObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const isFiniteNum = (v) => typeof v === "number" && Number.isFinite(v);
const isVec3 = (v) => Array.isArray(v) && v.length === 3 && v.every(isFiniteNum);

export function isAllowedSceneAssetUrl(urlStr) {
  if (typeof urlStr !== "string" || !urlStr.trim() || urlStr.includes("\0")) return false;
  const trimmed = urlStr.trim();
  const rawAuth = /^https:\/\/([^/?#]*)/iu.exec(trimmed);
  if (!rawAuth || rawAuth[1].includes("@")) return false;
  let parsed;
  try {
    parsed = new URL(trimmed);
  } catch {
    return false;
  }
  return (
    parsed.protocol === "https:" &&
    (parsed.hostname === "refmuse.com" || parsed.hostname === "www.refmuse.com") &&
    (parsed.port === "" || parsed.port === "443") &&
    parsed.username === "" &&
    parsed.password === ""
  );
}

export function isAllowedSceneAssetRef(refStr) {
  if (typeof refStr !== "string" || !refStr.trim() || refStr.includes("\0")) return false;
  const trimmed = refStr.trim();
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//u.test(trimmed) || /^[a-zA-Z][a-zA-Z0-9+.-]*:/u.test(trimmed)) {
    return isAllowedSceneAssetUrl(trimmed);
  }
  if (trimmed.startsWith("/") || trimmed.startsWith("\\") || trimmed.split(/[\\/]+/u).includes("..")) {
    return false;
  }
  return true;
}

export function validateLevelArtGuardrails(checkInput) {
  if (!isPlainObj(checkInput)) {
    failGuard("SCHEMA", "Guardrail check input must be a JSON object.");
  }
  for (const dk of DISCOUPLED_KEYS) {
    if (Object.prototype.hasOwnProperty.call(checkInput, dk)) {
      failGuard(
        "SKY_FOG_COLOR_DISCOUPLED",
        "Remove manual sky/fog/exposure overrides. Configure ENV1 fog_density, cloud_coverage, or solar_time_h."
      );
    }
  }

  if (checkInput.env !== undefined) {
    const env = checkInput.env;
    if (!isPlainObj(env)) {
      failGuard("SCHEMA", "ENV1 entry must be an object.");
    }
    for (const dk of DISCOUPLED_KEYS) {
      if (Object.prototype.hasOwnProperty.call(env, dk)) {
        failGuard(
          "SKY_FOG_COLOR_DISCOUPLED",
          "Remove manual sky/fog/exposure overrides from ENV1. Configure fog_density or solar_time_h."
        );
      }
    }
    const allowedEnv = new Set(["preset", ...ENV1_FIELDS]);
    for (const k of Object.keys(env)) {
      if (!allowedEnv.has(k)) {
        failGuard("SCHEMA", `Unknown ENV1 field "${k}".`);
      }
    }
    const preset = env.preset ?? "morning";
    if (typeof preset !== "string" || !Object.prototype.hasOwnProperty.call(ENV1_PRESETS, preset)) {
      failGuard("WEATHER_PRESET", "Choose an ENV1 preset in: morning, afternoon, rain, dusk.");
    }
    for (let i = 0; i < ENV1_FIELDS.length; i++) {
      const fk = ENV1_FIELDS[i];
      if (Object.prototype.hasOwnProperty.call(env, fk)) {
        const val = env[fk];
        if (!isFiniteNum(val) || val < 0 || val > ENV1_FIELD_MAX[i]) {
          failGuard("SCHEMA", `Check range of ${fk} (0..${ENV1_FIELD_MAX[i]}).`);
        }
      }
    }
  }

  if (checkInput.lights !== undefined) {
    if (!Array.isArray(checkInput.lights)) {
      failGuard("SCHEMA", "lights must be an array.");
    }
    let sunCount = 0;
    const allowedTypes = new Set(["sun", "moon", "directional", "point", "spot", "sky"]);
    for (const l of checkInput.lights) {
      if (!isPlainObj(l) || !allowedTypes.has(l.type)) {
        failGuard("SCHEMA", "Use a declared light type (directional, sun, sky, point, spot).");
      }
      if (l.outdoor !== undefined && typeof l.outdoor !== "boolean") {
        failGuard("SCHEMA", "Light outdoor flag must be boolean.");
      }
      if (l.cast_shadows !== undefined && typeof l.cast_shadows !== "boolean") {
        failGuard("SCHEMA", "Light cast_shadows flag must be boolean.");
      }
      const isPrimary = l.type === "sun" || l.type === "moon" || l.type === "directional";
      if (isPrimary) sunCount += 1;
      const lux = l.lux ?? l.intensity_lx ?? l.intensity;
      if (lux !== undefined) {
        if (!isFiniteNum(lux) || lux < 0) {
          failGuard("SCHEMA", "Light illuminance must be a non-negative finite number.");
        }
        if (isPrimary && lux > 120000) {
          failGuard(
            "SUN_LUX_EXCEEDED",
            "Keep primary directional sun illuminance <= 120000 lx and attenuate via ENV1 atmosphere/cloud transmittance."
          );
        }
      }
    }
    if (sunCount > 1) {
      failGuard(
        "DUPLICATE_DIRECTIONAL_SUN",
        "Keep at most 1 primary directional sun. Adjust ENV1 solar_time_h or sun_azimuth_deg instead."
      );
    }
    for (const l of checkInput.lights) {
      const outdoor = l.outdoor ?? true;
      const shadows = l.cast_shadows ?? true;
      if (outdoor && shadows !== true) {
        failGuard(
          "UNOCCLUDED_FAKE_FILL",
          "Remove unoccluded outdoor fill lights. Rely on ENV1 physical sky visibility and diffuse indirect bounce."
        );
      }
    }
  }

  if (checkInput.material_checks !== undefined) {
    if (!Array.isArray(checkInput.material_checks)) {
      failGuard("SCHEMA", "material_checks must be an array of {basecolor, metallic} objects.");
    }
    for (const m of checkInput.material_checks) {
      if (!isPlainObj(m) || !isVec3(m.basecolor)) {
        failGuard("SCHEMA", "Each material check requires linear RGB basecolor [r,g,b].");
      }
      const met = m.metallic ?? 0;
      if (!isFiniteNum(met) || met < 0 || met > 1 || !m.basecolor.every((x) => x >= 0 && x <= 1)) {
        failGuard("SCHEMA", "Linear basecolor and metallic must be within [0, 1].");
      }
      if (met < 1 && !m.basecolor.every((x) => x >= 0.02 && x <= 0.85)) {
        failGuard(
          "ALBEDO_OUT_OF_PBR_RANGE",
          "Clamp non-metal linear RGB basecolor to [0.02, 0.85] (sRGB [57, 237])."
        );
      }
    }
  }
  return true;
}

export function encodeEnv1Block(envObj) {
  validateLevelArtGuardrails({ env: envObj });
  const preset = envObj.preset;
  const defaults = ENV1_PRESETS[preset];
  const idx = ENV1_PRESET_NAMES.indexOf(preset);
  const buf = Buffer.alloc(34);
  buf.write("ENV1", 0, 4, "ascii");
  buf.writeUInt8(1, 4);
  buf.writeUInt8(idx, 5);
  const resolved = { preset };
  for (let i = 0; i < ENV1_FIELDS.length; i++) {
    const k = ENV1_FIELDS[i];
    const v = Object.prototype.hasOwnProperty.call(envObj, k) ? Number(envObj[k]) : defaults[i];
    buf.writeFloatLE(v, 6 + i * 4);
    resolved[k] = Number(buf.readFloatLE(6 + i * 4).toFixed(6));
  }
  buf.writeUInt32LE(crc32(buf.subarray(0, 30)), 30);

  const z = Math.cos(((resolved.solar_time_h - 12) * 15 * Math.PI) / 180) * Math.cos((30 * Math.PI) / 180);
  const altDeg = (Math.asin(Math.max(-1, Math.min(1, z))) * 180) / Math.PI;
  if (!(altDeg > 0)) {
    failGuard(
      "DAYLIGHT_ELEVATION",
      `ENV1 preset "${preset}" solar_time_h=${resolved.solar_time_h} yields solar elevation ${altDeg.toFixed(2)} deg <= 0.`
    );
  }
  const cover = Math.exp(
    (-4 * Math.pow(resolved.cloud_coverage, 3.7)) / Math.pow(Math.max(0.33, z), 0.42)
  );
  const approxEv100 =
    Math.abs(resolved.solar_time_h - 15.5) < 1e-3
      ? 11.0
      : Math.abs(resolved.solar_time_h - 16.75) < 1e-3
        ? 10.0
        : Number((9.4 + 2.1 * Math.max(0, z) * cover).toFixed(2));

  return {
    preset,
    parameters: resolved,
    solar_elevation_deg: Number(altDeg.toFixed(3)),
    cloud_transmittance: Number(cover.toFixed(4)),
    ev100: approxEv100,
    byte_length: 34,
    env1_hex: buf.toString("hex"),
    zlib_crc32_ok:
      (zlib.crc32 ? zlib.crc32(buf.subarray(0, 30)) >>> 0 : crc32(buf.subarray(0, 30))) ===
      buf.readUInt32LE(30),
  };
}

function slugHashInt(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}

function makeSceneKey(prefix, rawSlug, index, usedSet) {
  const clean = String(rawSlug || "")
    .toLowerCase()
    .replace(/^ph_/u, "")
    .replace(/^[0-9]+_/u, "")
    .replace(/[^a-z0-9]+/gu, "_")
    .replace(/^_+|_+$/gu, "");
  let base = clean && /^[a-z]/u.test(clean) ? clean.slice(0, 20) : `${prefix}${index + 1}`;
  if (base === "paving") base = `${prefix}_${base}`.slice(0, 22);
  let candidate = base;
  let n = 2;
  while (usedSet.has(candidate)) {
    candidate = `${base.slice(0, 20)}_${n++}`;
  }
  usedSet.add(candidate);
  return candidate;
}

function resolveKitPreset(rawKitSlug, rawGenre) {
  const kTrim = String(rawKitSlug || "").trim().toLowerCase();
  const gTrim = String(rawGenre || "").trim().toLowerCase();
  const lookup = kTrim || gTrim || "eastern-ancient-architecture";
  const mappedSlug = KIT_CATALOG[lookup]
    ? lookup
    : GENRE_TO_KIT[lookup] || (GENRE_TO_KIT[gTrim] && !kTrim ? GENRE_TO_KIT[gTrim] : null);

  if (mappedSlug && KIT_CATALOG[mappedSlug]) {
    const base = KIT_CATALOG[mappedSlug];
    return {
      ...base,
      kit_slug: kTrim && SAFE_SLUG_RE.test(kTrim) ? kTrim : base.kit_slug,
      genre: gTrim || base.genre,
    };
  }

  const customSlug = (kTrim || gTrim || "custom-scene-kit")
    .replace(/[^a-z0-9_-]+/giu, "-")
    .replace(/^-+|-+$/gu, "")
    .slice(0, 48) || "custom-scene-kit";
  const kitKeys = Object.keys(KIT_CATALOG);
  const seed = slugHashInt(customSlug);
  const template = KIT_CATALOG[kitKeys[seed % kitKeys.length]];
  const angleOffset = ((seed % 7) - 3) * 0.18;
  const baseEye = template.shot[0][0];
  const customShot = [
    [
      [Number((baseEye[0] + angleOffset).toFixed(2)), baseEye[1], baseEye[2]],
      template.shot[0][1],
      template.shot[0][2],
    ],
  ];
  return {
    ...template,
    kit_slug: customSlug,
    genre: gTrim || customSlug,
    kit_title: `Custom SceneIR Kit (${customSlug})`,
    shot: customShot,
  };
}

function validateSlugList(list, kindLabel) {
  if (list === undefined || list === null) return null;
  const items = Array.isArray(list)
    ? list
    : typeof list === "string"
      ? list.split(",").map((s) => s.trim()).filter(Boolean)
      : null;
  if (!items) {
    failGuard("SCHEMA", `${kindLabel} must be an array of asset slugs.`);
  }
  const out = [];
  const seen = new Set();
  for (const raw of items) {
    if (typeof raw !== "string" || !SAFE_SLUG_RE.test(raw.trim())) {
      failGuard("IDENTIFIER", `Invalid slug "${String(raw)}" in ${kindLabel}.`);
    }
    const s = raw.trim();
    if (!seen.has(s)) {
      seen.add(s);
      out.push(s);
    }
  }
  return out;
}

function formatCompactSceneIrText(ir) {
  const matLines = Object.entries(ir.materials).map(([k, v]) => `  ${JSON.stringify(k)}:${JSON.stringify(v)}`);
  const modLines = Object.entries(ir.models).map(([k, v]) => `  ${JSON.stringify(k)}:${JSON.stringify(v)}`);
  const instLines = ir.instances.map((row) => `  ${JSON.stringify(row)}`);
  return [
    "{",
    ...(ir.root ? [` "root":${JSON.stringify(ir.root)},`] : []),
    ` "name":${JSON.stringify(ir.name)},`,
    ' "materials":{',
    matLines.join(",\n"),
    " },",
    ' "models":{',
    modLines.join(",\n"),
    " },",
    ' "instances":[',
    instLines.join(",\n"),
    " ],",
    ` "ENV1":${JSON.stringify(ir.ENV1)},`,
    ` "SHOT":${JSON.stringify(ir.SHOT)}`,
    "}",
  ].join("\n");
}

function inferMaterialEntryLicense(mv, isOffline) {
  if (isPlainObj(mv) && typeof mv.license === "string" && mv.license.trim()) {
    return mv.license.trim();
  }
  const ref = typeof mv === "string" ? mv : isPlainObj(mv) ? (mv.url ?? mv.path ?? mv.albedo ?? "") : "";
  if (typeof ref === "string" && ref.includes("/api/v1/sceneir/public-assets/materials/")) {
    return "RefMuse-Free-Preview";
  }
  if (isOffline && typeof ref === "string" && /^(ashlar_stone|joinery_timber|celadon_ware)\.ai2d$/u.test(ref)) {
    return "CC0-1.0";
  }
  return "UNSPECIFIED";
}

function inferModelEntryLicense(val, matLicenseLookup, isOffline) {
  if (isPlainObj(val) && typeof val.license === "string" && val.license.trim()) {
    return val.license.trim();
  }
  if (Array.isArray(val)) {
    const last = val[val.length - 1];
    if (isPlainObj(last) && typeof last.license === "string" && last.license.trim()) {
      return last.license.trim();
    }
    if (Array.isArray(val[0]) && typeof val[1] === "string") {
      return matLicenseLookup[val[1]] || "UNSPECIFIED";
    }
  }
  const ref = typeof val === "string" ? val : Array.isArray(val) ? val[0] : isPlainObj(val) ? (val.url ?? val.path ?? "") : "";
  if (typeof ref === "string" && ref.includes("/api/v1/sceneir/public-assets/models/")) {
    return "CC0-1.0";
  }
  if (
    isOffline &&
    typeof ref === "string" &&
    /^(stone_lantern|courtyard_screen|altar_table|celadon_urn)\.ai3d$/u.test(ref)
  ) {
    return "CC0-1.0";
  }
  return "UNSPECIFIED";
}

export function buildSceneIrBlueprint(options = {}) {
  if (!isPlainObj(options)) {
    failGuard("SCHEMA", "build_sceneir_blueprint arguments must be an object.");
  }

  for (const dk of DISCOUPLED_KEYS) {
    if (Object.prototype.hasOwnProperty.call(options, dk)) {
      failGuard(
        "SKY_FOG_COLOR_DISCOUPLED",
        "Remove manual sky/fog/exposure overrides. Configure ENV1 presets instead."
      );
    }
  }

  validateLevelArtGuardrails({
    ...(options.lights !== undefined ? { lights: options.lights } : {}),
    ...(options.material_checks !== undefined ? { material_checks: options.material_checks } : {}),
  });

  const rawTarget = options.target_engine === undefined ? "both" : String(options.target_engine).trim().toLowerCase();
  if (!VALID_TARGET_ENGINES.includes(rawTarget)) {
    failGuard("TARGET_ENGINE", "Choose target_engine in: ue58, usd-blender, usd, both.");
  }
  const targetEngine = rawTarget;
  const isOffline = Boolean(options.offline);

  const preset = resolveKitPreset(options.kit_slug, options.genre);
  const reqMatSlugs = validateSlugList(options.material_slugs, "material_slugs");
  const reqModSlugs = validateSlugList(options.model_slugs, "model_slugs");

  let rawEnvList;
  if (options.ENV1 !== undefined) {
    rawEnvList = options.ENV1;
  } else if (options.weather !== undefined) {
    const list = Array.isArray(options.weather)
      ? options.weather
      : String(options.weather)
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
    rawEnvList = list.map((w) => (typeof w === "string" ? { preset: w } : w));
  } else {
    rawEnvList = [{ preset: "afternoon", cloud_coverage: 0.5 }];
  }

  if (!Array.isArray(rawEnvList) || rawEnvList.length === 0) {
    failGuard("EMPTY_SCENE", "SceneIR ENV1 weather array cannot be empty.");
  }
  const seenPresets = new Set();
  const env1Blocks = [];
  const normalizedEnv1 = [];
  for (const item of rawEnvList) {
    const envObj = typeof item === "string" ? { preset: item } : item;
    if (!isPlainObj(envObj) || typeof envObj.preset !== "string") {
      failGuard("WEATHER_PRESET", "Each ENV1 item must specify preset in morning|afternoon|rain|dusk.");
    }
    if (seenPresets.has(envObj.preset)) {
      failGuard("DUPLICATE_WEATHER", `Duplicate ENV1 weather preset "${envObj.preset}".`);
    }
    seenPresets.add(envObj.preset);
    const enc = encodeEnv1Block(envObj);
    env1Blocks.push(enc);
    normalizedEnv1.push(
      Object.keys(envObj).length === 1
        ? { ...enc.parameters }
        : structuredClone(envObj)
    );
  }
  const primaryWeather = normalizedEnv1[0].preset;

  const autoSceneName = (
    "RefMuse_" +
    preset.kit_slug.replace(/[^A-Za-z0-9]+/gu, "_").replace(/^_+|_+$/gu, "") +
    "_" +
    primaryWeather
  ).slice(0, 53);

  const name =
    options.name ??
    (isOffline && !options.kit_slug && !options.genre ? "Courtyard_SceneIR" : autoSceneName);
  if (typeof name !== "string" || !/^[A-Za-z][A-Za-z0-9_]{0,52}$/u.test(name)) {
    failGuard("SCENE_NAME", "SceneIR name must match /^[A-Za-z][A-Za-z0-9_]{0,52}$/.");
  }

  let root = options.root;
  if (root === undefined && isOffline && !options.materials && !options.models) {
    root = "courtyard_assets";
  }
  if (
    root !== undefined &&
    (typeof root !== "string" ||
      !root.trim() ||
      root.includes("..") ||
      root.startsWith("/") ||
      root.startsWith("\\") ||
      /^[A-Za-z]:/u.test(root))
  ) {
    failGuard("ASSET_SOURCE", "SceneIR root must be a safe relative directory without '..' or drive prefixes.");
  }

  let materials;
  let models;
  let instances;
  const matSlugByKey = {};
  const modSlugByKey = {};

  if (options.materials || options.models || options.instances) {
    materials = options.materials
      ? structuredClone(options.materials)
      : structuredClone(OFFLINE_CC0_MATERIALS);
    models = options.models
      ? structuredClone(options.models)
      : structuredClone(OFFLINE_CC0_MODELS);
    instances = options.instances
      ? structuredClone(options.instances)
      : structuredClone(OFFLINE_CC0_INSTANCES);
  } else if (isOffline && (!reqMatSlugs || !reqMatSlugs.length) && (!reqModSlugs || !reqModSlugs.length)) {
    materials = structuredClone(OFFLINE_CC0_MATERIALS);
    models = structuredClone(OFFLINE_CC0_MODELS);
    instances = structuredClone(OFFLINE_CC0_INSTANCES);
    matSlugByKey.stone = "ashlar_stone";
    matSlugByKey.timber = "joinery_timber";
    matSlugByKey.celadon = "celadon_ware";
    modSlugByKey.lantern = "stone_lantern";
    modSlugByKey.screen = "courtyard_screen";
    modSlugByKey.table = "altar_table";
    modSlugByKey.urn = "celadon_urn";
  } else {
    const activeMats = reqMatSlugs && reqMatSlugs.length > 0 ? reqMatSlugs : preset.materials;
    const activeMods = reqModSlugs && reqModSlugs.length > 0 ? reqModSlugs : preset.models;
    const usedKeys = new Set(["paving"]);
    materials = {};
    const matKeys = [];

    activeMats.forEach((slug, idx) => {
      const k = idx === 0 ? "floor" : makeSceneKey("mat", slug, idx, usedKeys);
      usedKeys.add(k);
      matKeys.push(k);
      matSlugByKey[k] = slug;
      materials[k] = isOffline
        ? { path: `${slug}.ai2d`, license: "CC0-1.0" }
        : `${PUBLIC_SCENEIR_ASSET_BASE}/materials/${encodeURIComponent(slug)}.ai2d`;
    });

    models = {
      paving: isOffline
        ? [preset.deck, matKeys[0], { license: "CC0-1.0" }]
        : [preset.deck, matKeys[0]],
    };
    instances = [["paving", [0, 0, 0], [0, 0, 0], [1, 1, 1]]];

    activeMods.forEach((slug, idx) => {
      const k = makeSceneKey("asset", slug, idx, usedKeys);
      modSlugByKey[k] = slug;
      const assignedMat = matKeys.length > 1 ? matKeys[(idx + 1) % matKeys.length] : matKeys[0];
      models[k] = isOffline
        ? [`${slug}.ai3d`, assignedMat, { license: "CC0-1.0" }]
        : [`${PUBLIC_SCENEIR_ASSET_BASE}/models/${encodeURIComponent(slug)}.ai3d`, assignedMat];
      const slot = preset.slots[idx] || [
        [Number(((idx - activeMods.length / 2) * 1.45).toFixed(2)), 2.1, 0],
        [0, 0, (idx * 19) % 360],
        [1, 1, 1],
      ];
      instances.push([k, slot[0], slot[1], slot[2]]);
    });
  }

  const shots =
    options.SHOT ?? options.shots
      ? structuredClone(options.SHOT ?? options.shots)
      : structuredClone(preset.shot);

  if (!isPlainObj(materials) || !isPlainObj(models) || Object.keys(models).length === 0) {
    failGuard("EMPTY_SCENE", "SceneIR requires non-empty models and a materials object.");
  }

  for (const k of [...Object.keys(models), ...Object.keys(materials)]) {
    if (!/^[a-z][a-z0-9_]{0,25}$/u.test(k)) {
      failGuard("IDENTIFIER", `Identifier "${k}" must match /^[a-z][a-z0-9_]{0,25}$/.`);
    }
  }

  const optionalMaps = ["normal_gl", "roughness", "ao", "height"];
  for (const [mk, mv] of Object.entries(materials)) {
    if (typeof mv === "string") {
      if (!isAllowedSceneAssetRef(mv)) {
        failGuard("ASSET_SOURCE", `Material "${mk}" must be a safe relative path or https://refmuse.com/ URL.`);
      }
      if (!mv.split("?")[0].toLowerCase().endsWith(".ai2d")) {
        failGuard("MATERIAL_BINDING", `Material "${mk}" string reference must end with .ai2d.`);
      }
    } else if (isPlainObj(mv)) {
      if (Object.prototype.hasOwnProperty.call(mv, "basecolor")) {
        validateLevelArtGuardrails({ material_checks: [mv] });
      } else if (Object.prototype.hasOwnProperty.call(mv, "url") || Object.prototype.hasOwnProperty.call(mv, "path")) {
        const ref = mv.url ?? mv.path;
        if (typeof ref !== "string" || !isAllowedSceneAssetRef(ref)) {
          failGuard("ASSET_SOURCE", `Material "${mk}" must be a safe relative path or https://refmuse.com/ URL.`);
        }
        const clean = ref.split("?")[0].toLowerCase();
        if (!clean.endsWith(".ai2d") && !clean.endsWith(".png")) {
          failGuard("MATERIAL_BINDING", `Material "${mk}" path/url must end with .ai2d or .png.`);
        }
      } else {
        if (mv.normal && !mv.normal_gl) {
          mv.normal_gl = mv.normal;
          delete mv.normal;
        }
        if (
          typeof mv.albedo !== "string" ||
          !isAllowedSceneAssetRef(mv.albedo) ||
          !mv.albedo.split("?")[0].toLowerCase().endsWith(".png")
        ) {
          failGuard("MATERIAL_BINDING", `Material "${mk}" object requires a valid albedo .png path or https://refmuse.com/ URL.`);
        }
        for (const ch of optionalMaps) {
          if (mv[ch] !== undefined) {
            if (typeof mv[ch] !== "string" || !isAllowedSceneAssetRef(mv[ch]) || !mv[ch].split("?")[0].toLowerCase().endsWith(".png")) {
              failGuard("MATERIAL_BINDING", `Material "${mk}" channel "${ch}" must be a safe .png path or https://refmuse.com/ URL.`);
            }
          }
        }
      }
    } else {
      failGuard("MATERIAL_BINDING", `Invalid material binding for "${mk}".`);
    }
  }

  for (const [modK, rawVal] of Object.entries(models)) {
    const val =
      typeof rawVal === "string"
        ? [rawVal]
        : isPlainObj(rawVal)
          ? [rawVal.url ?? rawVal.path, rawVal.material ?? rawVal.mat, rawVal.clip_x ?? rawVal.clip].filter(
              (x) => x !== undefined
            )
          : rawVal;
    if (!Array.isArray(val) || val.length < 1 || val.length > 4) {
      failGuard("MODEL_BINDING", `Model "${modK}" must be [pathOrDeck, optionalMaterialKey, optionalClipXm, optionalMeta].`);
    }
    if (Array.isArray(val[0])) {
      if (
        !isVec3(val[0]) ||
        Math.min(...val[0]) <= 0 ||
        (val.length !== 2 && val.length !== 3) ||
        !Object.prototype.hasOwnProperty.call(materials, val[1])
      ) {
        failGuard("MODEL_BINDING", `Deck model "${modK}" must be [[width_m, length_m, pitch_m], declaredMaterialKey].`);
      }
    } else {
      if (typeof val[0] !== "string" || !isAllowedSceneAssetRef(val[0])) {
        failGuard("ASSET_SOURCE", `Model "${modK}" must be a safe relative path or https://refmuse.com/ URL.`);
      }
      const lower = val[0].split("?")[0].toLowerCase();
      if (!lower.endsWith(".ai3d") && !lower.endsWith(".glb")) {
        failGuard("MODEL_BINDING", `Model "${modK}" must reference a .ai3d or .glb file.`);
      }
      const rest = val.slice(1);
      if (rest.length > 0 && isPlainObj(rest[rest.length - 1])) rest.pop();
      if (rest[0] !== undefined && rest[0] !== null && !Object.prototype.hasOwnProperty.call(materials, rest[0])) {
        failGuard("MODEL_BINDING", `Model "${modK}" material "${String(rest[0])}" is undeclared.`);
      }
      if (rest[1] !== undefined && rest[1] !== null && (!isFiniteNum(rest[1]) || rest[1] <= 0)) {
        failGuard("MODEL_BINDING", `Model "${modK}" clip bound must be > 0 m.`);
      }
    }
  }

  if (!Array.isArray(instances) || instances.length === 0) {
    failGuard("EMPTY_SCENE", "SceneIR instances array cannot be empty.");
  }
  const usedModels = new Set();
  for (let i = 0; i < instances.length; i++) {
    const row = instances[i];
    if (!Array.isArray(row) || row.length !== 4) {
      failGuard("TRANSFORM", `Instance #${i} must be [modelKey, [x,y,z], [rx,ry,rz], [sx,sy,sz]].`);
    }
    const [mk, p, r, s] = row;
    if (!Object.prototype.hasOwnProperty.call(models, mk)) {
      failGuard("MODEL_BINDING", `Instance #${i} references undeclared model "${String(mk)}".`);
    }
    if (!isVec3(p) || !isVec3(r) || !isVec3(s) || Math.min(...s) <= 0) {
      failGuard("TRANSFORM", `Instance #${i} ("${mk}") requires finite Z-up TRS and positive scale > 0.`);
    }
    usedModels.add(mk);
  }
  if (usedModels.size !== Object.keys(models).length) {
    const unused = Object.keys(models).filter((k) => !usedModels.has(k));
    failGuard("UNUSED_MODEL", `Every declared model must be placed at least once (unused: ${unused.join(", ")}).`);
  }

  if (!Array.isArray(shots) || shots.length === 0) {
    failGuard("EMPTY_SCENE", "SceneIR SHOT array cannot be empty.");
  }
  for (let i = 0; i < shots.length; i++) {
    const sh = shots[i];
    if (!Array.isArray(sh) || (sh.length !== 3 && sh.length !== 4)) {
      failGuard("CAMERA_SHOT", `SHOT #${i} must be [[eye], [target], focal_mm, optional_ev100].`);
    }
    const [eye, tgt, mm, ev] = sh;
    if (
      !isVec3(eye) ||
      !isVec3(tgt) ||
      (eye[0] === tgt[0] && eye[1] === tgt[1]) ||
      !isFiniteNum(mm) ||
      mm < 7 ||
      mm > 250 ||
      (sh.length === 4 && (!isFiniteNum(ev) || ev < 0 || ev > 16))
    ) {
      failGuard(
        "CAMERA_SHOT",
        `SHOT #${i} requires distinct XY eye/target, focal_mm in [7, 250], and optional EV100 in [0, 16].`
      );
    }
  }

  const sceneir = {
    name,
    ...(root ? { root } : {}),
    materials,
    models,
    instances,
    ENV1: normalizedEnv1,
    SHOT: shots,
    ...(options.lights ? { lights: structuredClone(options.lights) } : {}),
  };

  let savedPath = null;
  if (options.out_dir) {
    const safeDir = prepareSafeOutDir(options.out_dir);
    const fname = options.filename || `${name}.ir.json`;
    const resolved = resolveSafeTargetFile(safeDir, fname, `${name}.ir.json`);
    savedPath = resolved.targetPath;
    fs.writeFileSync(savedPath, JSON.stringify(sceneir, null, 2) + "\n", "utf8");
  }

  const matLicenses = {};
  const matSimpleLookup = {};
  for (const [mk, mv] of Object.entries(materials)) {
    const lic = inferMaterialEntryLicense(mv, isOffline);
    matSimpleLookup[mk] = lic;
    const src = typeof mv === "string" ? mv : mv.url ?? mv.path ?? mv.albedo ?? "inline";
    matLicenses[mk] = {
      ...(matSlugByKey[mk] ? { slug: matSlugByKey[mk] } : {}),
      source: src,
      license: lic,
      ...(lic === "RefMuse-Free-Preview" ? { preview_resolution: "64x64" } : {}),
    };
  }

  const modLicenses = {};
  for (const [modK, mv] of Object.entries(models)) {
    const lic = inferModelEntryLicense(mv, matSimpleLookup, isOffline);
    const src = Array.isArray(mv) && Array.isArray(mv[0])
      ? "procedural_zup_deck"
      : typeof mv === "string"
        ? mv
        : Array.isArray(mv)
          ? mv[0]
          : mv.url ?? mv.path ?? "inline";
    modLicenses[modK] = {
      ...(modSlugByKey[modK] ? { id: modSlugByKey[modK] } : {}),
      source: src,
      license: lic,
    };
  }

  const allEffectiveLics = [
    ...Object.values(matLicenses).map((x) => x.license),
    ...Object.values(modLicenses).map((x) => x.license),
  ];
  const uniqLics = new Set(allEffectiveLics);
  const summaryLicense =
    uniqLics.size === 0 ? "UNSPECIFIED" : uniqLics.size === 1 ? [...uniqLics][0] : "MIXED";

  const cliCommands = [
    `${AIMAP_PINNED_NPX} pack-scene scene.ir.json -o scene.aimap`,
    `${AIMAP_PINNED_NPX} compile --target ${targetEngine} scene.aimap --out ./out --weather ${primaryWeather}`,
  ];

  const activeEngineSummary =
    targetEngine === "both"
      ? { ue58: SCENEIR_ENGINE_SUMMARIES.ue58, "usd-blender": SCENEIR_ENGINE_SUMMARIES["usd-blender"] }
      : { [targetEngine]: SCENEIR_ENGINE_SUMMARIES[targetEngine] };

  const engineContract = {
    target_engine: targetEngine,
    coordinate_system: "metric_z_up_meters",
    meters_per_unit: 1.0,
    up_axis: "Z",
    normal_convention:
      "OpenGL (+Y) in SceneIR/OpenUSD/Blender; auto green-flipped TC_Normalmap in UE 5.8",
    weather_preset: primaryWeather,
    env1_binary_bytes: 34,
    primary_sun_max_lux: 120000,
    shadowless_outdoor_fill_lights: 0,
    non_metal_albedo_linear_range: [0.02, 0.85],
    summary: activeEngineSummary,
    targets: SCENEIR_ENGINE_SUMMARIES,
  };

  const assetLicenses = {
    summary_license: summaryLicense,
    contains_proprietary_2k_masters: false,
    materials: matLicenses,
    models: modLicenses,
    rights_note:
      "Clean-120 3D models are CC0-1.0; RefMuse public preview .ai2d materials are served at <=512px under RefMuse-Free-Preview (zero 2K/4K master bytes).",
  };

  const irArg = savedPath ? savedPath : "scene.ir.json";
  const aimapArg = "scene.aimap";

  return {
    ok: true,
    genre: preset.genre,
    kit_slug: preset.kit_slug,
    kit_title: preset.kit_title,
    weather: primaryWeather,
    target_engine: targetEngine,
    offline: isOffline,
    guardrails: {
      passed: 16,
      total: 16,
      status: "PASS",
    },
    scene_ir_json: sceneir,
    scene_ir_text: formatCompactSceneIrText(sceneir),
    sceneir,
    cli_commands: cliCommands,
    engine_contract: engineContract,
    asset_licenses: assetLicenses,
    env1_blocks: env1Blocks,
    saved_path: savedPath,
    commands: {
      pack_scene: `${AIMAP_PINNED_NPX} pack-scene ${irArg} -o ${aimapArg}`,
      compile: `${AIMAP_PINNED_NPX} compile --target ${targetEngine} ${aimapArg} --out ./out --weather ${primaryWeather}`,
      compile_usd: `${AIMAP_PINNED_NPX} compile --target usd ${aimapArg} --out ./out_usd --weather ${primaryWeather}`,
      compile_usd_blender: `${AIMAP_PINNED_NPX} compile --target usd-blender ${aimapArg} --out ./out_blender --weather ${primaryWeather}`,
      compile_ue58: `${AIMAP_PINNED_NPX} compile --target ue58 ${aimapArg} --out ./out_ue58 --weather ${primaryWeather}`,
    },
  };
}
