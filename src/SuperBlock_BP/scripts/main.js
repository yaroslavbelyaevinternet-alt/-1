import { world, system, ItemStack } from "@minecraft/server";
import {
  SUPER_BLOCK_ID,
  STATE_S0,
  STATE_S1,
  STATE_S2,
  STATE_AXIS,
  SKIN_BASE,
  SKIN_BY_TYPE,
  AXIS_TYPES,
  DOOR_IDS,
  TRAPDOOR_IDS,
  DOOR_RS_ITEM,
  TRAPDOOR_RS_ITEM,
  CAMO_BASES,
  STATE_OPEN,
  STATE_VARIANT,
  STATE_LOCK,
  STATE_CARDINAL,
  camoIndexOf,
  camoInfo,
  GRASS_BASE_SKIN,
  grassVariantIndex,
  grassVariantSkin,
  grassSkinCanonical,
  GLASS_BLOCK_IDS,
  skinKind,
  SCAFFOLD_SKIN,
  FRONT_UP_TYPES,
  doorSkinOk,
  trapdoorSkinOk,
  glassSkinOk,
  superSkinOk,
} from "./skin_table.js";

function on(signal, handler, name) {
  try {
    if (!signal || typeof signal.subscribe !== "function") {
      console.warn(`[super_block] event ${name} unavailable in this @minecraft/server runtime - skipping`);
      return undefined;
    }
    return signal.subscribe(handler);
  } catch (e) {
    console.warn(`[super_block] failed to subscribe to ${name}: ${e}`);
    return undefined;
  }
}



const MAX_PLACE_DELAY_TICKS = 5;

let debugPlace = false;
const round3 = (p) => (p && Number.isFinite(p.x) ? { x: +p.x.toFixed(3), y: +p.y.toFixed(3), z: +p.z.toFixed(3) } : p);

const SKINS = new Map(Object.entries(SKIN_BY_TYPE));
const AXIS = new Set(AXIS_TYPES);

const GLASS_IDS = new Set(GLASS_BLOCK_IDS);

const GLASS_FACE_ID = { north: 0, south: 1, east: 2, west: 3, up: 4, down: 5 };
const CAMO_IDS = new Set([...DOOR_IDS, ...TRAPDOOR_IDS]);
const CAMO_ITEM_IDS = new Set([...CAMO_IDS, DOOR_RS_ITEM, TRAPDOOR_RS_ITEM]);
const RS_ITEM_IDS = new Set([DOOR_RS_ITEM, TRAPDOOR_RS_ITEM]);

// ---- shelf orientation --------------------------------------------------------
// Vanilla convention: minecraft:cardinal_direction of a shelf = direction its open FRONT faces,
// the back plate is on the opposite side. If in-game testing shows the opposite, flip this flag.
const SHELF_FRONT_IS_CD = true;
// ghost-block axis values (rotation): north 0, west 3, south 4, east 5 (front direction of the model)
const CARDINAL_AXIS = { north: 0, west: 3, south: 4, east: 5 };
const AXIS_FRONT = { 0: "north", 3: "west", 4: "south", 5: "east" };
const OPPOSITE_DIR = { north: "south", south: "north", east: "west", west: "east" };
const shelfAxisOfCd = (cd) => CARDINAL_AXIS[SHELF_FRONT_IS_CD ? cd : OPPOSITE_DIR[cd]];
const shelfAxisOfBack = (back) => CARDINAL_AXIS[OPPOSITE_DIR[back]];
// facing / orientation -> ghost axis. Skins are normalised so that their FRONT is on the north face.
const FRONT_AXIS = { north: 0, west: 3, south: 4, east: 5, up: 6, down: 7 };
const PISTON_AXIS = { up: 0, north: 8, south: 9, west: 10, east: 11, down: 12 }; // front originally points up
// The piston models rotate their top toward the opposite horizontal side in-game.
// Keep the barrel's existing mapping separate; it has not been verified as a piston.
const FIXED_PISTON_AXIS = { up: 0, north: 9, south: 8, west: 11, east: 10, down: 12 };
const FACING_NAMES = ["down", "up", "north", "south", "west", "east"];
const SCAFFOLD_UNSTABLE_AXIS = 13;
const shelfBackOfAxis = (axis) => (AXIS_FRONT[axis] ? OPPOSITE_DIR[AXIS_FRONT[axis]] : undefined);

const NORMALS = {
  Up: { x: 0, y: 1, z: 0 },
  Down: { x: 0, y: -1, z: 0 },
  North: { x: 0, y: 0, z: -1 },
  South: { x: 0, y: 0, z: 1 },
  East: { x: 1, y: 0, z: 0 },
  West: { x: -1, y: 0, z: 0 },
};

const FACE_TO_DIR = { North: "north", South: "south", East: "east", West: "west" };

const FACE_AXIS = { Up: "y", Down: "y", North: "z", South: "z", East: "x", West: "x" };

const pending = new Map();
const MAX_PENDING_PER_PLAYER = 8;

// Retain historical visuals in saved worlds, but do not propagate removed
// non-full-block skins from old decoys to newly placed ones.
const RETIRED_SOURCE_SKINS = new Set([374, 375, 448, 459]);

/**
 * Skin slot for a visual state that shares its parent's art.
 * Returns undefined when the block's current state needs no special textures.
 */
function variantSkinOf(typeId, perm) {
  if (typeId === "minecraft:barrel") {
    return safe(() => perm.getState("open_bit")) === true ? 370 : undefined;
  }
  if (typeId === "minecraft:frosted_ice") {
    const age = safe(() => perm.getState("age"));
    if (!Number.isInteger(age) || age <= 0) return undefined;
    return age >= 3 ? 448 : age === 2 ? 375 : 374;
  }
  if (typeId === "minecraft:suspicious_sand" || typeId === "minecraft:suspicious_gravel") {
    const base = typeId === "minecraft:suspicious_sand" ? 412 : 415;
    const p = safe(() => perm.getState("brushed_progress"));
    if (!Number.isInteger(p) || p <= 0) return undefined;
    return base + Math.min(p, 3) - 1;
  }
  if (typeId === "minecraft:sculk_catalyst") {
    return safe(() => perm.getState("bloom")) === true ? 371 : undefined;
  }
  if (typeId === "minecraft:creaking_heart") {
    const st = safe(() => perm.getState("creaking_heart_state"));
    return st === "dormant" ? 418 : st === "active" || st === "awake" ? 419 : st === "inactive" ? 420 : undefined;
  }
  if (typeId === "minecraft:structure_block") {
    const mode = safe(() => perm.getState("structure_block_type"));
    return { save: 421, load: 422, corner: 423, data: 424, export: 425 }[mode];
  }
  if (typeId === "minecraft:trial_spawner") {
    const st = safe(() => perm.getState("trial_spawner_state"));
    const ominous = safe(() => perm.getState("ominous")) === true;
    if (ominous) return st === "active" || st === "waiting_for_players" ? 429 : undefined;
    if (st === "active" || st === "waiting_for_players") return 426;
    if (st === "inactive" || st === "cooldown") return 427;
    if (st === "ejecting_reward") return 428;
    return undefined;
  }
  if (typeId === "minecraft:command_block") {
    return safe(() => perm.getState("conditional_bit")) === true ? 482 : undefined;
  }
  return undefined;
}

function describeBlock(block) {
  if (!block) return null;
  const typeId = block.typeId;

  if (typeId === SUPER_BLOCK_ID) {
    const perm = block.permutation;
    const s0 = perm.getState(STATE_S0) ?? 0;
    const s1 = perm.getState(STATE_S1) ?? 0;
    const s2 = perm.getState(STATE_S2) ?? 0;
    const skin = s0 + s1 * SKIN_BASE + s2 * SKIN_BASE * SKIN_BASE;
    if (skin === 0 || RETIRED_SOURCE_SKINS.has(skin)) return null;
    return { skin, axis: perm.getState(STATE_AXIS) ?? 0 };
  }

  if (GLASS_IDS.has(typeId)) {
    const info = glassInfoOf(typeId, block.permutation);
    return info && !RETIRED_SOURCE_SKINS.has(info.skin) ? info : null;
  }

  if (CAMO_IDS.has(typeId)) {
    const perm = block.permutation;
    const info = camoInfo(decodeCamoSkin(perm));
    if (info.skin === 0 || RETIRED_SOURCE_SKINS.has(info.skin)) return null;
    if (DOOR_IDS.includes(typeId) && skinKind(info.skin) === "shelf") {
      // a door disguised as a shelf: its back plate sits on the panel wall
      info.axis = shelfAxisOfBack(shapeOf(perm.getState(STATE_VARIANT) ?? 0).panel);
    }
    return info;
  }

  let skin = SKINS.get(typeId);
  if (skin === undefined) return null;

  let axis = 0;
  if (AXIS.has(typeId)) {
    const a = block.permutation.getState("pillar_axis");
    axis = a === "x" ? 1 : a === "z" ? 2 : 0;
  }
  if (axis === 0) {

    const st = (k) => {
      try {
        return block.permutation.getState(k);
      } catch (e) {
        return undefined;
      }
    };
    let cd = st("minecraft:cardinal_direction");
    if (cd === undefined) {
      const f = st("minecraft:facing_direction");
      if (typeof f === "string") cd = f;
    }
    if (cd === undefined) {
      const d = st("direction");
      if (typeof d === "number") cd = ["south", "west", "north", "east"][d];
    }
    if (cd === undefined) {
      const f = st("facing_direction");
      if (typeof f === "number") cd = FACING_NAMES[f];
    }
    if (cd === undefined) {
      const o = st("orientation");
      if (typeof o === "string") cd = o.split("_")[0];
    }

    if (cd !== undefined) {
      if (skinKind(skin) === "shelf") {
        if (CARDINAL_AXIS[cd] !== undefined) axis = shelfAxisOfCd(cd);
      } else if (skinKind(skin) === "normal") {
        const isPiston = typeId === "minecraft:piston" || typeId === "minecraft:sticky_piston";
        const isShulker = typeId.endsWith("_shulker_box");
        axis = (isPiston || isShulker ? FIXED_PISTON_AXIS : FRONT_UP_TYPES.has(typeId) ? PISTON_AXIS : FRONT_AXIS)[cd] ?? 0;
      }
    }
  }
  // A bulb has four static visual states. Encode them in the existing axis field;
  // its corresponding material permutations cancel the generic rotation.
  if (typeId.endsWith("copper_bulb")) {
    const lit = safe(() => block.permutation.getState("lit")) === true;
    const powered = safe(() => block.permutation.getState("powered_bit")) === true;
    axis = lit ? (powered ? 5 : 3) : (powered ? 4 : 0);
  }
  // Mushroom state is a face-pattern, not a block rotation. Old axis=0
  // continues to represent the common six-sided cap/stem variant.
  if (typeId === "minecraft:brown_mushroom_block" || typeId === "minecraft:red_mushroom_block") {
    const bits = safe(() => block.permutation.getState("huge_mushroom_bits"));
    if (Number.isInteger(bits) && bits >= 0 && bits <= 15)
      axis = bits <= 9 ? bits + 1 : bits === 10 ? 11 : bits <= 13 ? 1 : bits === 15 ? 12 : 0;
  } else if (typeId === "minecraft:mushroom_stem") {
    axis = safe(() => block.permutation.getState("huge_mushroom_bits")) === 10 ? 1 : 0;
  }
  // Preserve the observer's powered output texture in addition to facing.
  // 8..13 are reserved for the six powered snapshots of this skin only.
  if (typeId === "minecraft:observer" && safe(() => block.permutation.getState("powered_bit")) === true) {
    const poweredAxis = {0: 8, 3: 9, 4: 10, 5: 11, 6: 12, 7: 13};
    axis = poweredAxis[axis] ?? 8;
  }
  // Honey is visible at level five; other levels share the normal textures.
  if ((typeId === "minecraft:bee_nest" || typeId === "minecraft:beehive") && safe(() => block.permutation.getState("honey_level")) === 5) {
    const honeyAxis = {0: 8, 3: 9, 4: 10, 5: 11};
    axis = honeyAxis[axis] ?? 8;
  }
  // Crafter's 12 orientations and 3 visible variants are snapshots.
  // These internal skin IDs are not additional vanilla block types.
  if (typeId === "minecraft:crafter") {
    const orientations = ["down_east", "down_north", "down_south", "down_west", "up_east", "up_north", "up_south", "up_west", "west_up", "east_up", "north_up", "south_up"];
    const oi = orientations.indexOf(safe(() => block.permutation.getState("orientation")));
    if (oi >= 0) {
      const crafting = safe(() => block.permutation.getState("crafting")) === true;
      const triggered = safe(() => block.permutation.getState("triggered_bit")) === true;
      skin = 600 + (crafting ? 2 : triggered ? 1 : 0);
      axis = oi;
    }
  }
  // A charge snapshot (not a functional or automatically updating respawn anchor).
  if (typeId === "minecraft:respawn_anchor") {
    const charge = safe(() => block.permutation.getState("respawn_anchor_charge"));
    if (Number.isInteger(charge) && charge >= 0 && charge <= 4) axis = 8 + charge;
  }
  // Chiseled-bookshelf content snapshot. Slot/bit correspondence and visual
  // orientation must still be checked in Bedrock 26.60.
  if (typeId === "minecraft:chiseled_bookshelf") {
    const mask = safe(() => block.permutation.getState("books_stored"));
    const face = {0: 0, 3: 1, 4: 2, 5: 3}[axis];
    if (Number.isInteger(mask) && mask > 0 && mask <= 63 && face !== undefined) {
      skin = 610 + Math.floor((mask - 1) / 3);
      axis = ((mask - 1) % 3) * 4 + face;
    }
  }
  // Snapshot of the exterior; the vault interior is not yet reproduced.
  if (typeId === "minecraft:vault") {
    const state = ["inactive", "active", "unlocking", "ejecting"].indexOf(safe(() => block.permutation.getState("vault_state")));
    const ominous = safe(() => block.permutation.getState("ominous")) === true;
    if (state >= 0) skin = 632 + state + (ominous ? 4 : 0);
  }
  // States that only change the textures a block shows (an open barrel lid, the
  // crack stages of frosted ice, brushing progress). They reuse the parent art
  // through a dedicated skin slot, so the state still has to be resolved here.
  const variant = variantSkinOf(typeId, block.permutation);
  if (variant) skin = variant;
  // Glazed terracotta only has four placed horizontal orientations.
  if (typeId.endsWith("_glazed_terracotta") && (axis === 6 || axis === 7)) axis = 0;
  // Bedrock snowy grass is caused by an actual snow cover, not cold biome alone.
  let grassSnow = false;
  if (typeId === "minecraft:grass_block") {
    const above = safe(() => block.above());
    const aboveId = safe(() => above.typeId, "");
    grassSnow = ["minecraft:snow_layer", "minecraft:snow", "minecraft:snow_block", "minecraft:powder_snow"].includes(aboveId);
  }
  return { skin, axis, grassSnow };
}

/** Skin + axis stored in a glass block (camo index = s0 + 8*s1 + 64*s2, 0 = none; identical for all glass kinds). */
function glassInfoOf(typeId, perm) {
  const s0 = perm.getState(STATE_S0) ?? 0;
  const s1 = perm.getState(STATE_S1) ?? 0;
  const raw = s0 + s1 * CAMO_BASES[0] + (perm.getState(STATE_S2) ?? 0) * CAMO_BASES[0] * CAMO_BASES[1] + (safe(() => perm.getState("gg:camo_rot"), 0) ?? 0) * 576;
  if (raw === 0) return null;
  const grass = grassSkinCanonical(raw);
  if (grass !== raw) return { skin: grass, axis: 0, grassSnow: raw === 562 };
  const info = camoInfo(raw);
  return info.skin ? info : null;
}

function playerInsideCell(block) {
  const HALF = 0.3, TALL = 1.8, EPS = 1e-4;
  let players;
  try {
    players = block.dimension.getPlayers();
  } catch (e) {
    return false;
  }
  const x0 = block.location.x, y0 = block.location.y, z0 = block.location.z;
  for (const p of players) {
    let L;
    try {
      L = p.location;
    } catch (e) {
      continue;
    }
    if (
      L.x + HALF > x0 + EPS && L.x - HALF < x0 + 1 - EPS &&
      L.z + HALF > z0 + EPS && L.z - HALF < z0 + 1 - EPS &&
      L.y + TALL > y0 + EPS && L.y < y0 + 1 - EPS
    ) return true;
  }
  return false;
}

function refundItem(player, itemId) {
  let creative = false;
  try {
    creative = String(player.getGameMode?.() ?? "").toLowerCase().includes("creative");
  } catch (e) {
    creative = false;
  }
  if (creative) return;
  try {
    const container = player.getComponent("minecraft:inventory").container;
    const left = container.addItem(new ItemStack(itemId, 1));
    if (left) safe(() => player.dimension.spawnItem(left, player.location));
  } catch (e) {
    console.warn(`[super_block] failed to refund item: ${e}`);
    safe(() => player.dimension.spawnItem(new ItemStack(itemId, 1), player.location));
  }
}

function scaffoldSupported(block) {
  const below = safe(() => block.below());
  if (!below) return true;
  const id = safe(() => below.typeId);
  if (!id) return true;
  if (id === "minecraft:scaffolding") return true;
  if (id === SUPER_BLOCK_ID) {
    const p = safe(() => below.permutation);
    const sk = p ? (p.getState(STATE_S0) ?? 0) + (p.getState(STATE_S1) ?? 0) * SKIN_BASE + (p.getState(STATE_S2) ?? 0) * SKIN_BASE * SKIN_BASE : 0;
    if (sk === SCAFFOLD_SKIN) return true;
    // a decoy block looks (and for the player behaves) like the full block it copies, except shelves (no flat top)
    if (sk !== 0 && skinKind(sk) !== "shelf") return true;
  }
  if (isReplaceable(below)) return false;
  return safe(() => below.isSolid, true) !== false;
}

/** ghost scaffolding: stable (axis 0) when it stands on a solid block / other scaffolding, else the unstable model (axis 13) */
function refreshScaffold(block) {
  if (!block || safe(() => block.typeId) !== SUPER_BLOCK_ID) return;
  const p = safe(() => block.permutation);
  if (!p) return;
  const sk = (p.getState(STATE_S0) ?? 0) + (p.getState(STATE_S1) ?? 0) * SKIN_BASE + (p.getState(STATE_S2) ?? 0) * SKIN_BASE * SKIN_BASE;
  if (sk !== SCAFFOLD_SKIN) return;
  const want = scaffoldSupported(block) ? 0 : SCAFFOLD_UNSTABLE_AXIS;
  if ((p.getState(STATE_AXIS) ?? 0) === want) return;
  safe(() => block.setPermutation(p.withState(STATE_AXIS, want)));
  // the scaffolding above depends on this one
  refreshScaffold(safe(() => block.above()));
}

function applySkin(block, info) {
  // цветное стекло супер-блоку не разрешено - для цвета существуют отдельные блоки стекла
  if (!info || !superSkinOk(info.skin)) return;
  block.setPermutation(skinPermOf(block, block.permutation, info));
}

function skinPermOf(block, basePerm, info) {
  if (!info || !superSkinOk(info.skin)) return undefined;
  if (info.skin === SCAFFOLD_SKIN) info = { ...info, axis: scaffoldSupported(block) ? 0 : SCAFFOLD_UNSTABLE_AXIS };
  const base = SKIN_BASE;
  const s0 = info.skin % base;
  const s1 = Math.floor(info.skin / base) % base;
  const s2 = Math.floor(info.skin / (base * base));
  let perm = basePerm
    .withState(STATE_S0, s0)
    .withState(STATE_S1, s1)
    .withState(STATE_AXIS, info.axis);

  try {
    perm = perm.withState(STATE_S2, s2);
  } catch (e) {
    if (s2 !== 0) throw e;
  }
  return perm;
}

function glassSector(block, rec) {
  const pos = rec && rec.pos;
  if (!pos || !Number.isFinite(pos.x) || !Number.isFinite(pos.y) || !Number.isFinite(pos.z)) {
    const f = String(rec && rec.face).toLowerCase();
    return GLASS_FACE_ID[f] === undefined ? "north" : f;
  }
  const dx = pos.x - (block.x + 0.5);
  const dy = pos.y + 1.62 - (block.y + 0.5);
  const dz = pos.z - (block.z + 0.5);
  const ax = Math.abs(dx), ay = Math.abs(dy), az = Math.abs(dz);
  if (ay > ax && ay > az) return dy > 0 ? "up" : "down";
  if (ax >= az) return dx > 0 ? "east" : "west";
  return dz > 0 ? "south" : "north";
}

function biomeIdAt(block) {
  try {
    const dim = block && block.dimension;
    if (!dim || typeof dim.getBiome !== "function") return "";
    const b = dim.getBiome(block.location);
    return b && b.id ? String(b.id) : "";
  } catch (e) {
    return "";
  }
}

function glassSkinAt(block, skin) {
  if (skin !== GRASS_BASE_SKIN) return skin;
  return grassVariantSkin(grassVariantIndex(biomeIdAt(block)));
}

/** returns "ok" | "skip" (not disguisable as glass: left undisguised) */
function applyGlass(block, info, rec) {
  const perm = glassPermOf(block, block.permutation, info, rec);
  if (!perm) return "skip";
  block.setPermutation(perm);
  return "ok";
}

function glassPermOf(block, basePerm, info, rec) {
  if (info && !glassSkinOk(info.skin)) return undefined;
  let perm = basePerm;
  if (info) {
    const camo = info.skin === GRASS_BASE_SKIN ? (info.grassSnow ? 562 : glassSkinAt(block, info.skin)) : camoIndexOf(info.skin, info.axis);
    perm = withCamoSkin(perm, camo);
  }
  const faceId = GLASS_FACE_ID[glassSector(block, rec)];
  perm = perm
    .withState("gg:face", faceId === undefined ? 0 : faceId)
    .withState("gg:mode", rec && rec.sneaking ? 1 : 0);
  return perm;
}

// clicked source first, then X+, Z+, X-, Z-, Y+, Y-. Eligibility depends on the receiving block.
function chooseSingleCamo(block, kind, match) {
  const rec = match?.rec;
  const n = rec && NORMALS[rec.face];
  const target = rec && n && block.x === rec.x && block.y === rec.y && block.z === rec.z
    ? offsetBy(block, n) : block;
  const candidates = [];
  if (rec) candidates.push(rec.clicked);
  else if (match?.info) candidates.push(match.info);
  if (target) for (const dir of ["east", "south", "west", "north", "up", "down"]) {
    const b = offsetBy(target, VEC[dir]);
    candidates.push(b ? safe(() => describeBlock(b), null) : null);
  }
  const allowed = kind === "glass" ? glassSkinOk : superSkinOk;
  return candidates.find(info => info && allowed(info.skin)) ?? null;
}

/** ghost / glass: choose the disguise in the "before place" event, so the block appears with its final look at once */
function placeCamoInstant(ev, kind) {
  const block = ev.block;
  const pid = safe(() => ev.player.id);
  if (!block || !pid) return;
  if (kind === "ghost" && playerInsideCell(block)) {
    ev.cancel = true;
    return;
  }
  const m = takeMatching(pid, block);
  const info = chooseSingleCamo(block, kind, m);
  if (!info && kind !== "glass") return;
  try {
    const perm = kind === "glass"
      ? glassPermOf(block, ev.permutationToPlace, info, m.rec)
      : skinPermOf(block, ev.permutationToPlace, info);
    if (perm) ev.permutationToPlace = perm;
  } catch (e) {
    // fall back to the after-place handler
    remember(pid, m.rec);
    console.warn(`[super_block] instant disguise failed, falling back: ${e}`);
  }
}



function gameModeOf(entity) {
  try {
    const gm = typeof entity?.getGameMode === "function" ? entity.getGameMode() : undefined;
    if (gm === undefined || gm === null) return undefined;
    return String(gm).toLowerCase();
  } catch (e) {
    return undefined;
  }
}

function isCreative(entity) {
  return gameModeOf(entity) === "creative";
}

/** Every player-ish source a break event may expose (API differs per event + version). */
function breakSources(ev) {
  const out = [];
  const push = (v, typeHint) => {
    if (!v || out.includes(v)) return;
    if (typeof v.getGameMode === "function") out.push(v);
    else if (v === true) return;
    else if (typeHint && typeof v.typeId === "string") return;
  };
  push(ev?.player);
  push(ev?.entitySource);
  push(ev?.damagingEntity);
  push(ev?.source);
  return out;
}

/**
 * Creative players must never receive loot. A single break can reach us through
 * several handlers (custom component + global after-event), and some of those
 * expose only `entitySource`. We therefore accept *any* player source and treat
 * "one of them is creative" as "no loot".
 */
function onlyCreativeNearby(dim, x, y, z, radius = 6) {
  const players = safe(() => dim?.getPlayers(), []) ?? [];
  let any = false, creative = false, other = false;
  for (const p of players) {
    const L = safe(() => p.location);
    if (!L) continue;
    const dx = L.x - (x + 0.5), dy = L.y - (y + 0.5), dz = L.z - (z + 0.5);
    if (dx * dx + dy * dy + dz * dz > radius * radius) continue;
    any = true;
    if (isCreative(p)) creative = true; else other = true;
  }
  return any && creative && !other;
}

function shouldDropLoot(ev, dim, x, y, z) {
  const list = breakSources(ev);
  if (list.length > 0) return !list.some((p) => isCreative(p));
  // Some custom-component break events expose no player at all. Fall back to
  // "is only a creative player standing next to the block?" - never loot then.
  if (typeof x === "number") return !onlyCreativeNearby(dim, x, y, z);
  return true;
}

function remember(playerId, record) {
  const now = system.currentTick;
  let list = pending.get(playerId);
  if (!list) {
    list = [];
    pending.set(playerId, list);
  }
  while (list.length > 0 && now - list[0].tick > MAX_PLACE_DELAY_TICKS) list.shift();
  list.push(record);
  while (list.length > MAX_PENDING_PER_PLAYER) list.shift();
  if (pending.size > 64) {
    for (const [id, l] of pending) if (l.length === 0 || now - l[l.length - 1].tick > MAX_PLACE_DELAY_TICKS) pending.delete(id);
  }
}

function takeMatching(playerId, block) {
  const list = pending.get(playerId);
  if (!list || list.length === 0) return { found: false, info: null, rec: null };
  const now = system.currentTick;
  const dimensionId = block.dimension.id;
  for (let i = list.length - 1; i >= 0; i--) {
    const p = list[i];
    if (now - p.tick > MAX_PLACE_DELAY_TICKS || p.dimension !== dimensionId) continue;
    const n = NORMALS[p.face];
    if (block.x === p.x + n.x && block.y === p.y + n.y && block.z === p.z + n.z) {
      list.splice(i, 1);
      return { found: true, info: p.clicked, rec: p };
    }
    if (block.x === p.x && block.y === p.y && block.z === p.z) {
      list.splice(i, 1);
      return { found: true, info: p.behind, rec: p };
    }
  }
  return { found: false, info: null, rec: null };
}

on(world.beforeEvents.playerInteractWithBlock, (ev) => {
  const item = ev.itemStack;
  if (!item) return;

  if (CAMO_ITEM_IDS.has(item.typeId)) {
    rememberClick(ev);
    return;
  }

  if (item.typeId !== SUPER_BLOCK_ID && !GLASS_IDS.has(item.typeId)) return;

  try {
    const n = NORMALS[ev.blockFace];
    if (!n) return;
    const clicked = ev.block;

    let behind = null;
    try {
      behind = describeBlock(clicked.offset({ x: -n.x, y: -n.y, z: -n.z }));
    } catch (e) {
      behind = null;
    }

    remember(ev.player.id, {
      tick: system.currentTick,
      dimension: clicked.dimension.id,
      x: clicked.x,
      y: clicked.y,
      z: clicked.z,
      face: ev.blockFace,
      sneaking: safe(() => ev.player.isSneaking) === true,
      pos: safe(() => ev.player.location) || null,
      clicked: describeBlock(clicked),
      behind,
    });
  } catch (e) {

  }
}, "world.beforeEvents.playerInteractWithBlock");

on(world.afterEvents.playerPlaceBlock, (ev) => {
  const block = ev.block;
  let typeId;
  try {
    typeId = block.typeId;
  } catch (e) {
    return;
  }
  refreshScaffold(safe(() => block.above()));    // a block placed under a hanging scaffolding stabilises it
  if (typeId !== SUPER_BLOCK_ID && !GLASS_IDS.has(typeId)) return;

  if (typeId === SUPER_BLOCK_ID && playerInsideCell(block)) {
    try {
      block.setType("minecraft:air");
      refundItem(ev.player, SUPER_BLOCK_ID);
    } catch (e) {
      console.warn(`[super_block] failed to revert placement inside player: ${e}`);
    }
    return;
  }

  const match = takeMatching(ev.player.id, block);
  if (!match.found) return; // do not overwrite the choice already applied before placement
  const rec = match.rec;
  const info = chooseSingleCamo(block, GLASS_IDS.has(typeId) ? "glass" : "ghost", match);
  if (!info) return;

  try {
    if (GLASS_IDS.has(typeId)) {
      applyGlass(block, info, rec);
    } else {
      applySkin(block, info);
      refreshScaffold(safe(() => block.above()));
    }
  } catch (e) {
    console.warn(`[super_block] failed to apply disguise skin: ${e}`);
  }
}, "world.afterEvents.playerPlaceBlock");



const DIRS = ["north", "east", "south", "west"];
const OPPOSITE = { north: "south", south: "north", east: "west", west: "east" };

const LEFT_OF = { north: "west", east: "north", south: "east", west: "south" };
const RIGHT_OF = { north: "east", east: "south", south: "west", west: "north" };
const VEC = {
  north: { x: 0, y: 0, z: -1 },
  south: { x: 0, y: 0, z: 1 },
  east: { x: 1, y: 0, z: 0 },
  west: { x: -1, y: 0, z: 0 },
  up: { x: 0, y: 1, z: 0 },
  down: { x: 0, y: -1, z: 0 },
};

const DIR_FACE = { north: "North", south: "South", east: "East", west: "West", up: "Up", down: "Down" };

const SECTORS = ["north", "east", "south", "west"];
const SECTOR_OF = { north: 0, east: 1, south: 2, west: 3 };

const HALF_CELL = 0.5;

const PLAYER_HEIGHT = 1.8;

// 8 canonical variants (panel always on the "facing" side). A leaf placed with the panel on the far
// side is stored as the equivalent variant of the opposite sector with the mirrored hinge: the shape
// (closed panel side + open swing side) is identical, so the 16 variants of 2.1.5 collapse to 8.
const VARIANTS = [];
for (let s = 0; s < 4; s++)
  for (let h = 0; h < 2; h++)
    VARIANTS.push({ variant: s * 2 + h, sector: SECTORS[s], facing: OPPOSITE[SECTORS[s]], hinge: h, back: 1 });

const variantOf = (sector, back, hinge) => {
  let s = SECTOR_OF[sector];
  let h = hinge ? 1 : 0;
  if (!back) {
    s = (s + 2) % 4;
    h = 1 - h;
  }
  return s * 2 + h;
};

const SECTOR_FACES = {

  north: { left: "East", right: "West", front: "North", back: "South", top: "Up", bottom: "Down" },

  east: { left: "South", right: "North", front: "East", back: "West", top: "Up", bottom: "Down" },

  south: { left: "West", right: "East", front: "South", back: "North", top: "Up", bottom: "Down" },

  west: { left: "North", right: "South", front: "West", back: "East", top: "Up", bottom: "Down" },
};

const HINGE_INVERT = new Set([
  "west|South", "west|North", "north|Up", "north|North",
  "east|North", "east|South", "south|Up", "south|South",
]);

function faceRole(sector, face) {
  const roles = SECTOR_FACES[sector];
  if (!roles) return undefined;
  for (const role of ["left", "right", "front", "back", "top", "bottom"]) if (roles[role] === face) return role;
  return undefined;
}

const DEPTH_TABLE = {

  north: {
    Up: { axis: "z", far: ">=" },
    Down: { axis: "z", far: ">=" },
    North: { fixed: 1 },
    South: { fixed: 0 },
    East: { axis: "z", far: ">=" },
    West: { axis: "z", far: ">=" },
  },

  east: {
    Up: { axis: "x", far: "<=" },
    Down: { axis: "x", far: "<=" },
    North: { axis: "x", far: "<=" },
    South: { axis: "x", far: "<=" },
    East: { fixed: 1 },
    West: { fixed: 0 },
  },

  south: {
    Up: { axis: "z", far: "<=" },
    Down: { axis: "z", far: "<=" },
    North: { fixed: 0 },
    South: { fixed: 1 },
    East: { axis: "z", far: "<=" },
    West: { axis: "z", far: "<=" },
  },

  west: {
    Up: { axis: "x", far: ">=" },
    Down: { axis: "x", far: ">=" },
    North: { axis: "x", far: ">=" },
    South: { axis: "x", far: ">=" },
    East: { fixed: 0 },
    West: { fixed: 1 },
  },
};

const tieLog = [];
function tiePick(first, second, tag) {
  tieLog.push(`${tag}:${first}`);
  return first;
}

function depthByTable(sector, face, f) {
  const row = (DEPTH_TABLE[sector] || {})[face];
  if (!row) return 0;
  if (row.fixed !== undefined) return row.fixed;
  const v = f ? f[row.axis] : undefined;
  if (!Number.isFinite(v)) return 0;
  if (v === 0.5) return tiePick(1, 0, "glubina");
  return row.far === "<=" ? (v <= 0.5 ? 1 : 0) : v >= 0.5 ? 1 : 0;
}

function safe(fn, fallback = undefined) {
  try {
    const v = fn();
    return v === undefined ? fallback : v;
  } catch (e) {
    return fallback;
  }
}

function decodeCamoSkin(perm) {
  const s0 = perm.getState(STATE_S0) ?? 0;
  const s1 = perm.getState(STATE_S1) ?? 0;
  const s2 = perm.getState(STATE_S2) ?? 0;
  const marker = safe(() => perm.getState("gg:camo_rot"), 0) ?? 0;
  return s0 + s1 * CAMO_BASES[0] + s2 * CAMO_BASES[0] * CAMO_BASES[1] + marker * 576;
}

function withCamoSkin(perm, camo) {
  const marker = camo >= 576 ? 1 : 0;
  camo = marker ? camo - 576 : camo;
  perm = perm.withState("gg:camo_rot", marker);
  const s0 = camo % CAMO_BASES[0];
  const s1 = Math.floor(camo / CAMO_BASES[0]) % CAMO_BASES[1];
  const s2 = Math.floor(camo / (CAMO_BASES[0] * CAMO_BASES[1]));
  return perm.withState(STATE_S0, s0).withState(STATE_S1, s1).withState(STATE_S2, s2);
}

function offsetBy(block, vec) {
  return block ? safe(() => block.offset(vec)) : undefined;
}

const centerOf = (b) => ({ x: b.x + 0.5, y: b.y + 0.5, z: b.z + 0.5 });
const minus = (a, b) => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z });
const neg = (v) => ({ x: -v.x, y: -v.y, z: -v.z });

function quantize4(x, z) {
  if (!Number.isFinite(x) || !Number.isFinite(z) || (x === 0 && z === 0)) return undefined;
  if (Math.abs(x) === Math.abs(z)) {

    const pair = x > 0 ? (z > 0 ? ["east", "south"] : ["north", "east"])
                       : (z > 0 ? ["south", "west"] : ["west", "north"]);
    return tiePick(pair[0], pair[1], "sektor");
  }
  const s = Math.round(((Math.atan2(x, z) * 180) / Math.PI) / 90);
  return s === 0 ? "south" : s === 1 ? "east" : s === -1 ? "west" : "north";
}

function dirBetween(a, b) {
  if (!a || !b) return undefined;
  const d = minus(centerOf(b), centerOf(a));
  if (d.y === 1 && d.x === 0 && d.z === 0) return "up";
  if (d.y === -1 && d.x === 0 && d.z === 0) return "down";
  if (d.y !== 0) return undefined;
  return quantize4(d.x, d.z);
}

function clickFractions(face, fl, support) {
  if (!fl) return undefined;
  const { x, y, z } = fl;
  if (![x, y, z].every(Number.isFinite)) return undefined;
  const axis = FACE_AXIS[face];
  const n = NORMALS[face];
  if (!axis || !n) return undefined;

  const out = { x, y, z };
  for (const a of ["x", "y", "z"]) {
    if (a === axis) continue;
    const c = support ? support[a] : undefined;
    if (Number.isFinite(c) && c < 0) out[a] = 1 - out[a];
  }

  if (n[axis] > 0 && out[axis] < 0.5) out[axis] = 1;
  else if (n[axis] < 0 && out[axis] > 0.5) out[axis] = 0;
  return out;
}

const pendingClicks = new Map();

function rememberClick(ev) {
  const id = safe(() => ev.player.id);
  const block = ev.block;
  const face = ev.blockFace ?? ev.face;
  if (!id || !block || !NORMALS[face]) return;
  const rec = {
    tick: system.currentTick,
    playerId: id,
    dimension: safe(() => block.dimension.id),
    bx: block.x,
    by: block.y,
    bz: block.z,
    face,

    faceLocation: safe(() => ev.faceLocation),
    pos: safe(() => ev.player.location),
    sneaking: safe(() => ev.player.isSneaking) === true,
  };
  let list = pendingClicks.get(id);
  if (!list) pendingClicks.set(id, (list = []));
  while (list.length > 0 && rec.tick - list[0].tick > MAX_PLACE_DELAY_TICKS) list.shift();
  list.push(rec);
  while (list.length > MAX_PENDING_PER_PLAYER) list.shift();
  if (pendingClicks.size > 64)
    for (const [k, l] of pendingClicks)
      if (l.length === 0 || rec.tick - l[l.length - 1].tick > MAX_PLACE_DELAY_TICKS) pendingClicks.delete(k);
}

function clickMatches(r, block) {
  const n = NORMALS[r.face];
  if (!n) return false;
  return (
    (block.x === r.bx + n.x && block.y === r.by + n.y && block.z === r.bz + n.z) ||
    (block.x === r.bx && block.y === r.by && block.z === r.bz)
  );
}

let lastTaken = null;

function takeClick(playerId, block) {
  if (!block) return undefined;
  const now = system.currentTick;

  if (lastTaken && lastTaken.tick === now && clickMatches(lastTaken.rec, block)) return lastTaken.rec;
  const dim = safe(() => block.dimension.id);

  const lists = playerId && pendingClicks.has(playerId) ? [[playerId, pendingClicks.get(playerId)]]
    : [...pendingClicks.entries()];
  for (const [, list] of lists) {
    for (let i = list.length - 1; i >= 0; i--) {
      const r = list[i];
      if (now - r.tick > MAX_PLACE_DELAY_TICKS || r.dimension !== dim) continue;
      if (clickMatches(r, block)) {
        list.splice(i, 1);
        lastTaken = { rec: r, tick: now };
        return r;
      }
    }
  }
  return undefined;
}

function resolveSupport(ev) {
  if (!ev || !ev.block) return undefined;
  const rec = takeClick(safe(() => ev.player.id), ev.block);
  let cell;
  let support;
  let face;

  if (rec) {
    const n = NORMALS[rec.face];
    const atCell =
      ev.block.x === rec.bx + n.x && ev.block.y === rec.by + n.y && ev.block.z === rec.bz + n.z;
    const atSupport = ev.block.x === rec.bx && ev.block.y === rec.by && ev.block.z === rec.bz;
    if (atCell || atSupport) {
      support = atCell ? offsetBy(ev.block, neg(n)) : ev.block;
      cell = offsetBy(support, n);
      face = rec.face;
    }
  }

  if (!cell || !support) {
    const n0 = NORMALS[ev.face];
    if (!n0) return undefined;
    cell = ev.block;
    if (!isReplaceable(cell)) {
      const alt = offsetBy(cell, n0);
      if (alt && isReplaceable(alt)) cell = alt;
    }
    support = offsetBy(cell, neg(n0));
    if (!support || isReplaceable(support)) {
      const alt = offsetBy(cell, n0);
      if (alt && !isReplaceable(alt)) support = alt;
    }
    if (!support) return undefined;
    face = DIR_FACE[dirBetween(support, cell)] ?? ev.face;
  }
  if (!cell || !support || !NORMALS[face]) return undefined;
  return { cell, support, face, n: NORMALS[face], rec };
}

function insideCell(pos, cell) {
  if (!pos || !cell || !Number.isFinite(pos.x)) return false;
  if (Math.abs(pos.x - (cell.x + 0.5)) >= HALF_CELL) return false;
  if (Math.abs(pos.z - (cell.z + 0.5)) >= HALF_CELL) return false;
  const feet = Number.isFinite(pos.y) ? pos.y : cell.y;
  return feet < cell.y + 1 && feet + PLAYER_HEIGHT > cell.y;
}

function installerSector(pos, anchorCenter, face) {
  if (pos && Number.isFinite(pos.x) && Number.isFinite(pos.z)) {
    const sec = quantize4(pos.x - anchorCenter.x, pos.z - anchorCenter.z);
    if (sec) return sec;
  }
  const fd = FACE_TO_DIR[face];
  if (fd) return fd;
  console.warn("[super_door] failed to resolve sector: missing player position and side face");
  return "north";
}

function planDoor(ev, kind) {
  tieLog.length = 0;
  const rp = resolveSupport(ev);
  if (!rp) return undefined;
  const { support, face, rec } = rp;
  // Clicking the underside targets the upper door half. Its lower half is the cell below.
  const placedCell = rp.cell;
  const belowTarget = safe(() => placedCell.below());
  const lowerFooting = safe(() => belowTarget.below());
  // A side click on the upper block of a column can target the upper door half.
  // Only relocate if the cell below is free and has a non-replaceable footing;
  // the normal precise doorFootingOk check still runs later for the selected panel.
  const moveDown = face === "Down" || (!!FACE_TO_DIR[face] && isReplaceable(belowTarget) && !!lowerFooting && !isReplaceable(lowerFooting));
  const cell = moveDown ? belowTarget : placedCell;
  if (!cell || (moveDown && !isReplaceable(cell))) return { cancel: true, why: "lower_cell_not_free" };
  // Sector is defined around the lower door cell, not around the clicked support.
  const Sc = centerOf(cell);
  const pos = (rec && rec.pos) || safe(() => ev.player.location);

  if (insideCell(pos, cell) || (moveDown && insideCell(pos, placedCell))) return { cancel: true, cell, support, face, rec, pos, why: "player_inside_cell" };

  const sector = installerSector(pos, Sc, face);
  if (!sector) return undefined;
  const facing = OPPOSITE[sector];

  const role = faceRole(sector, face);
  if (!role) return undefined;

  // For a single door the hinge is on the player's left, independent of clicked face.
  const hingeInv = false;
  const hinge = 0;

  const fractions = clickFractions(face, rec ? rec.faceLocation : undefined, support);
  let back = depthByTable(sector, face, fractions);
  const sneaking = rec ? rec.sneaking : safe(() => ev.player.isSneaking) === true;
  if (sneaking) back = 1 - back;

  return { cell, placedCell, moveDown, support, face, sector, facing, role, hinge, hingeInv, back, fractions, rec, pos, sneaking };
}

function debugPlan(player, ev, plan, chosen) {
  if (!debugPlace) return;
  const rec = plan.rec;
  const row = (DEPTH_TABLE[plan.sector] || {})[plan.face] ?? {};
  const Cc = centerOf(plan.cell);
  const line = {
    sektor: plan.sector,
    sektorPoKletke: plan.pos ? quantize4(plan.pos.x - Cc.x, plan.pos.z - Cc.z) : undefined,
    centrSektora: "door_cell_center",
    gran: plan.face,
    rolGrani: plan.role,
    opora: rec ? [rec.bx, rec.by, rec.bz] : undefined,
    kletka: [plan.cell.x, plan.cell.y, plan.cell.z],
    poziciya: round3(plan.pos),
    faceLocation: round3(rec && rec.faceLocation),
    doli: round3(plan.fractions),
    promezhutok: row.fixed !== undefined ? `fixed ${row.fixed}` : `${row.axis} ${row.far} 0.5`,
    glubina: chosen.back,
    glubinaBezPriseda: plan.back,
    prised: plan.sneaking === true,
    invertPetli: plan.hingeInv === true,
    sluchayno: tieLog.length ? tieLog.slice() : undefined,
    paraRol: chosen && chosen.paraRole,
    paraPravilo: chosen && chosen.paraRule,
    paraVariant: chosen && chosen.paraVariant,
    sektorPary: chosen && chosen.mateFacing ? OPPOSITE[chosen.mateFacing] : undefined,
    petli: chosen.hinge,
    para: chosen.pair === true,
    variant: variantOf(plan.sector, chosen.back, chosen.hinge),
    evBlock: ev.block ? [ev.block.x, ev.block.y, ev.block.z] : undefined,
    evFace: ev.face,
    snimokKlika: !!rec,
    inside: plan.cancel === true,
  };
  const text = `[super_door] ${JSON.stringify(line)}`;
  console.warn(text);
  safe(() => player.sendMessage(text));
}

on(system.afterEvents.scriptEventReceive, (ev) => {
  if (ev.id !== "gg:door") return;
  if (String(ev.message ?? "").trim().toLowerCase() !== "debug") return;
  debugPlace = !debugPlace;
  console.warn(`[super_door] placement debug ${debugPlace ? "enabled" : "disabled"}`);
  const src = ev.sourceEntity;
  const dbgKey = debugPlace ? "gg.msg.debug.on" : "gg.msg.debug.off";
  safe(() => (src && src.sendMessage ? src.sendMessage({ rawtext: [{ translate: dbgKey }] }) : undefined));
}, "system.afterEvents.scriptEventReceive");

function bestCamo(blocks) {
  const votes = new Map();
  let order = 0;
  for (const b of blocks) {
    const camo = camoOfBlock(b);
    if (!camo) continue;
    const v = votes.get(camo);
    if (v) v.n++;
    else votes.set(camo, { n: 1, first: order++ });
  }
  let best = null;
  for (const [camo, v] of votes) {
    if (!best || v.n > best.n || (v.n === best.n && v.first < best.first)) best = { camo, n: v.n, first: v.first };
  }
  return best ? best.camo : 0;
}

function clickedCamo(block, face) {
  const n = NORMALS[face];
  if (!n) return 0;
  return camoOfBlock(offsetBy(block, { x: -n.x, y: -n.y, z: -n.z }));
}

function pickTrapdoorCamo(block, face, support) {
  const order = [support, ...["east", "south", "west", "north", "up", "down"].map(d => offsetBy(block, VEC[d]))];
  for (const b of order) { const camo = camoOfBlock(b); if (camo) return camo; }
  return 0;
}

// What is being placed (set around CamoPlace): { kind: "door", panel } | { kind: "trapdoor" }
let camoCtx = null;

function camoOfBlock(b, ctx = camoCtx) {
  const info = b ? safe(() => describeBlock(b), null) : null;
  if (!info || !info.skin) return 0;
  const kind = skinKind(info.skin);
  if (ctx && ctx.kind === "trapdoor") {
    if (!trapdoorSkinOk(info.skin)) return 0;
  } else if (ctx && ctx.kind === "door") {
    if (!doorSkinOk(info.skin) || kind === "scaffold") return 0;
    // shelf: only if the shelf's back plate is on the same wall as the closed door panel
    if (kind === "shelf" && shelfBackOfAxis(info.axis) !== ctx.panel) return 0;
  }
  return camoIndexOf(info.skin, info.axis);
}

function hingeDirOf(facing, hinge) {
  const left = LEFT_OF[facing];
  return hinge === 1 ? OPPOSITE[left] : left;
}

function slabTop(perm) {
  return safe(() => perm.getState("top_slot_bit")) === true ||
    safe(() => perm.getState("minecraft:vertical_half")) === "top" ||
    safe(() => perm.getState("vertical_half")) === "top";
}
function isDoubleSlab(id) { return /(^|[:_])double_.*slab$|_double_slab$/.test(id); }
function doorSourceCamo(block, lower, panel, source) {
  if (!block) return 0;
  const id = safe(() => block.typeId, "");
  if (id.endsWith("_slab") && !isDoubleSlab(id)) {
    // Single slabs are allowed only immediately above the door, or as its top-half footing.
    if (source === "side") return 0;
    const above = block.x === lower.x && block.z === lower.z && block.y === lower.y + 2;
    const footing = block.x === lower.x && block.z === lower.z && block.y === lower.y - 1 && slabTop(safe(() => block.permutation));
    if (!above && !footing) return 0;
  }
  const dx = block.x - lower.x, dz = block.z - lower.z;
  const lateral = Math.abs(dx) + Math.abs(dz) === 1 && (block.y === lower.y || block.y === lower.y + 1);
  if (id.endsWith("_stairs") && (source === "side" || lateral)) {
    // Use the very same world-side high-face calculation as the footing test.
    // Case one: the high side occupies the door's actual depth; case two: the
    // stair's high face is flush against the adjacent door (a solid wall).
    const highSides = stairHighSides(safe(() => block.permutation));
    const sideFromDoor = dirBetween(lower, { x: block.x, y: lower.y, z: block.z });
    const towardDoor = sideFromDoor && OPPOSITE[sideFromDoor];
    if (!highSides.includes(panel) && !highSides.includes(towardDoor)) return 0;
  }
  return camoOfBlock(block);
}
function doorSideCandidates(cell, lower, panel, hingeDir, mate) {
  const result = [];
  for (const dir of [hingeDir, OPPOSITE[hingeDir]]) {
    const n = offsetBy(cell, VEC[dir]);
    if (!n) continue;
    if (mate && n.x === mate.x && n.z === mate.z) continue;
    const c = doorSourceCamo(n, lower, panel, "side");
    if (c) result.push(c);
  }
  return result;
}
function isShelfCamo(c) { return !!c && skinKind(camoInfo(c).skin) === "shelf"; }
function chooseDoorCamos(lower, upper, panel, hingeDir, mate, clicked, footing) {
  const a = doorSideCandidates(lower, lower, panel, hingeDir, mate);
  const b = doorSideCandidates(upper, lower, panel, hingeDir, mate);
  let lo = a[0] || 0, hi = b[0] || 0;
  if (lo || hi) {
    if (isShelfCamo(lo) || isShelfCamo(hi)) {
      const shelf = isShelfCamo(lo) ? lo : hi;
      lo = a.find(isShelfCamo) || shelf;
      hi = b.find(isShelfCamo) || shelf;
    } else {
      lo = lo || hi; hi = hi || lo;
    }
    return { lower: lo, upper: hi };
  }
  // Only if neither half has a side camouflage: clicked support, then actual footing.
  const fallback = doorSourceCamo(clicked, lower, panel, "support") || doorSourceCamo(footing, lower, panel, "footing");
  return { lower: fallback, upper: fallback };
}

const halfOf = (b) => {
  const t = safe(() => b.typeId);
  if (!t || !DOOR_IDS.includes(t)) return 0;
  const below = safe(() => b.below());
  return !!below && safe(() => below.typeId) === t ? 1 : 0;
};

const panelSideOf = (info) => (info.back === 1 ? info.facing : OPPOSITE[info.facing]);

const shapeOf = (variant) => {
  const info = VARIANTS[variant] ?? VARIANTS[0];
  return { panel: panelSideOf(info), swing: hingeDirOf(info.facing, info.hinge), facing: info.facing, info };
};

const lockOfBlock = (b) => safe(() => b.permutation.getState(STATE_LOCK), 0) ?? 0;

function leafVariant(other, typeId) {
  if (!other || safe(() => other.typeId) !== typeId) return undefined;
  if (halfOf(other) !== 0) return undefined;
  const perm = safe(() => other.permutation);
  return perm ? perm.getState(STATE_VARIANT) ?? 0 : undefined;
}

function chooseHinge(cell, typeId, sector, back, tableHinge, lock = 0) {
  // Explicit coordinate convention requested: player south of the door, new x=old x+1.
  // Thus, from the NEW cell the old neighbour is west for the south sector.
  const d = SECTOR_FACES[sector].left.toLowerCase();
  const other = offsetBy(cell, VEC[d]);
  const v = leafVariant(other, typeId);
  if (v !== undefined && lockOfBlock(other) === lock && !pairedDoor(other)) {
    const mate = shapeOf(v);
    const facing = OPPOSITE[sector];
    const panel = back === 1 ? facing : OPPOSITE[facing];
    // Never change the selected depth to manufacture a pair.
    if (mate.panel === panel && (mate.swing === d || mate.swing === OPPOSITE[d])) {
      return {
        hingeSide: OPPOSITE[d], panel, pair: true,
        flip: mate.swing === OPPOSITE[d], mateBlock: other,
        mateFacing: mate.facing, paraRole: "right", paraRule: "second_left_same_depth", paraVariant: v,
      };
    }
  }
  // Existing mutually facing handles are still detected by candidateOf/pairedDoor,
  // even when the second door was not placed on the left. No hinge is changed.
  return { hinge: tableHinge, back, pair: false };
}

const REPLACEABLE = new Set([
  "minecraft:air", "minecraft:cave_air", "minecraft:void_air",
  "minecraft:short_grass", "minecraft:tallgrass", "minecraft:fern", "minecraft:deadbush", "minecraft:snow_layer", "minecraft:vine",
  "minecraft:water", "minecraft:flowing_water", "minecraft:lava", "minecraft:flowing_lava",
]);

// Blocks of the catalogue that are "full" in the registry but have no flat 16/16 top face.
const NOT_FULL_TOP = new Set([
  "minecraft:soul_sand", "minecraft:azalea", "minecraft:chorus_flower", "minecraft:scaffolding",
]);
// full 16/16 tops that are not disguise sources (excluded from the registry for other reasons)
const FULL_TOP_EXTRA = new Set(["minecraft:slime", "minecraft:beacon", "minecraft:barrier"]);
// 2.6.3: сверено с официальной вики (Stairs/BS, Bedrock): weirdo_direction = «the direction the
// stairs' full-block side faces»: 0 = East, 1 = West, 2 = South, 3 = North. Таблица детерминирована.
const STAIRS_ASCEND = { 0: "east", 1: "west", 2: "south", 3: "north" }; // weirdo_direction -> side of the high (back) part

/** Sides (north/east/south/west) of an upright stair cell whose half-strip is entirely over the high part. */
function stairHighSidesTable(perm) {
  const st = (k) => safe(() => perm.getState(k));
  const wd = st("weirdo_direction");
  const high = STAIRS_ASCEND[wd];
  if (!high) return [];
  const corner = st("minecraft:corner") ?? "none";
  if (corner === "inner_left") return [high, LEFT_OF[high]];
  if (corner === "inner_right") return [high, RIGHT_OF[high]];
  if (corner === "outer_left" || corner === "outer_right") return [];
  return [high];
}

/**
 * 2.6.3: high sides are decided by the stair STATE TABLE only (stairHighSidesTable).
 * The 2.6.0-2.6.2 world-raycast measurement (strip sampling + dimension ray) is removed:
 * it reported the X sides mirrored ("by X reversed, by Z correct") and made the placement
 * adaptation flip doors the wrong way on X-aligned stairs. The table mapping STAIRS_ASCEND
 * is verified 1:1 against the official wiki (weirdo_direction: 0 East, 1 West, 2 South,
 * 3 North = the side the full-block/high part faces), so it cannot mirror by construction.
 */
function stairHighSides(perm) {
  return stairHighSidesTable(perm);
}

/**
 * Door support rule: the block under a door must offer a full flat top where the closed panel strip
 * (3/16 on side `panel`) stands: full blocks, double slabs, top slabs, upside-down stairs and upright
 * stairs only where that strip lies over the high part. Bottom slabs, fences, panes... are rejected.
 */
function doorFootingOk(b, panel) {
  if (!b) return false;
  const id = safe(() => b.typeId);
  if (!id || isReplaceable(b)) return false;
  if (DOOR_IDS.includes(id) || TRAPDOOR_IDS.includes(id) || TORCH_IDS.includes(id)) return false;
  if (id === SUPER_BLOCK_ID || GLASS_IDS.has(id)) return true;
  const perm = safe(() => b.permutation);
  if (/(^|[:_])double_.*slab$|_double_slab$/.test(id)) return true;
  if (id.endsWith("_slab")) return slabTop(perm);
  if (id.endsWith("_stairs")) {
    if (safe(() => perm.getState("upside_down_bit")) === true) return true;
    // 2.6.3: детерминированный табличный тест (без рейкаста) — стороны по X больше не зеркалятся.
    return stairHighSides(perm).includes(panel);
  }
  if (NOT_FULL_TOP.has(id) || id.endsWith("_shelf")) return false;
  return SKINS.has(id) || FULL_TOP_EXTRA.has(id);
}

function isSolidSupport(b) {
  if (!b) return false;
  const id = safe(() => b.typeId);
  if (!id || isReplaceable(b) || DOOR_IDS.includes(id) || TRAPDOOR_IDS.includes(id) || TORCH_IDS.includes(id)) return false;
  if (id === SUPER_BLOCK_ID || GLASS_IDS.has(id)) return true;
  const solid = safe(() => b.isSolid);
  return typeof solid === "boolean" ? solid : true;
}

function isReplaceable(b) {
  const id = b ? safe(() => b.typeId) : undefined;
  return !!id && (REPLACEABLE.has(id) || safe(() => b.isAir, false) === true);
}

const posKey = (b) => `${b.dimension.id}|${b.x}|${b.y}|${b.z}`;

const pendingDoors = new Map();

function rememberDoor(cell, info) {
  const now = system.currentTick;
  for (const [k, v] of pendingDoors) if (now - v.tick > 40) pendingDoors.delete(k);
  pendingDoors.set(posKey(cell), { tick: now, ...info });
}
function takeDoorInfo(cell) {
  const k = posKey(cell);
  const v = pendingDoors.get(k);
  pendingDoors.delete(k);
  return v && system.currentTick - v.tick <= 40 ? v : undefined;
}

function placeUpperHalf(lower, info) {
  const typeId = safe(() => lower.typeId);
  if (!DOOR_IDS.includes(typeId)) return;
  const lp = lower.permutation;
  if (halfOf(lower) !== 0) return;
  const upper = safe(() => lower.above());
  if (!upper) return;
  if (safe(() => upper.typeId) === typeId) return;
  if (!isReplaceable(upper)) return;

  let perm = lp;
  perm = withCamoSkin(perm, info ? info.skinUpper : decodeCamoSkin(lp));
  upper.setPermutation(perm);
}

const suppressedDoorRemovals = new Set();
const recentDoorDrops = new Map();

function clearDoorBlockSilently(b) {
  if (!b) return;
  const k = posKey(b);
  suppressedDoorRemovals.add(k);
  try {
    b.setType("minecraft:air");
  } finally {
    suppressedDoorRemovals.delete(k);
  }
}

const DOOR_DROP_WINDOW = 20;

/**
 * One door = one drop, no matter how many handlers observe the break.
 * The claim is taken *before* the game-mode check so that a creative break also
 * consumes the slot and blocks the duplicate drop from the other handler.
 */
function claimDoorOnce(dim, x, lowerY, z) {
  const now = system.currentTick;
  const dId = safe(() => dim?.id, "overworld");
  const k = `${dId}:${x},${lowerY},${z}`;
  const prev = recentDoorDrops.get(k);
  if (prev !== undefined && now - prev <= DOOR_DROP_WINDOW) return false;
  recentDoorDrops.set(k, now);
  if (recentDoorDrops.size > 512) {
    for (const [rk, rt] of recentDoorDrops) {
      if (now - rt > DOOR_DROP_WINDOW * 4) recentDoorDrops.delete(rk);
    }
  }
  return true;
}

function heldRsItem(player) {
  const item = safe(() => player.getComponent("minecraft:inventory")?.container?.getItem(player.selectedSlotIndex));
  return !!item && RS_ITEM_IDS.has(item.typeId);
}

/** Item dropped by a door/trapdoor permutation (redstone-only variant when locked). */
function dropItemFor(typeId, perm) {
  const locked = (safe(() => perm.getState(STATE_LOCK), 0) ?? 0) === 1;
  if (!locked) return typeId;
  return DOOR_IDS.includes(typeId) ? DOOR_RS_ITEM : TRAPDOOR_RS_ITEM;
}

/** True when the broken door block was the upper half (lower half still stands underneath). */
function wasUpperHalf(dim, x, y, z, typeId) {
  const below = safe(() => dim.getBlock({ x, y: y - 1, z }));
  return !!below && safe(() => below.typeId) === typeId;
}

// Open-leaf side of a placed trapdoor. The geometry maps minecraft:cardinal_direction == side of the open leaf (identity), the
// script decides the value so that it no longer depends on how the engine fills the trait: vanilla rule - hinged on the wall that
// was clicked, otherwise on the side away from the player.
const plannedLeaf = new Map();
function trapLeafSide(ev, rp) {
  const f = rp ? rp.face : ev.face;
  const horizontal = FACE_TO_DIR[f];
  if (horizontal) return OPPOSITE[horizontal];
  const v = safe(() => ev.player.getViewDirection());
  if (!v || !Number.isFinite(v.x) || !Number.isFinite(v.z)) return undefined;
  if (Math.abs(v.x) >= Math.abs(v.z)) return v.x > 0 ? "east" : "west";
  return v.z > 0 ? "south" : "north";
}

const CamoPlace = {
  beforeOnPlayerPlace(ev, arg) {
    const kind0 = arg?.params?.kind;
    if (kind0 === "ghost" || kind0 === "glass") {
      try { placeCamoInstant(ev, kind0); } catch (e) { console.warn(`[super_block] ${e}`); }
      return;
    }
    try {
      let perm = ev.permutationToPlace;
      if (heldRsItem(ev.player)) perm = perm.withState(STATE_LOCK, 1);
      if (arg?.params?.kind === "trapdoor") {
        const rp = resolveSupport(ev);
        camoCtx = { kind: "trapdoor" };
        const leaf = trapLeafSide(ev, rp);
        if (leaf) {
          perm = perm.withState(STATE_CARDINAL, leaf);
          plannedLeaf.set(posKey(rp ? rp.cell : ev.block), { leaf, tick: system.currentTick });
        }
        const camo = pickTrapdoorCamo(rp ? rp.cell : ev.block, rp ? rp.face : ev.face, rp ? rp.support : undefined);
        if (camo > 0) perm = withCamoSkin(perm, camo);
      } else {
        const plan = planDoor(ev, arg?.params?.kind ?? "door");
        if (!plan) return;
        if (plan.cancel) {

          ev.cancel = true;
          return;
        }
        const lowerCell = plan.cell;
        const upperCell = safe(() => lowerCell.above());
        if (!isReplaceable(upperCell)) {
          ev.cancel = true;
          return;
        }

        const typeId =
          arg?.params?.id ??
          safe(() => perm.blockType?.id) ??
          safe(() => perm.type?.id) ??
          safe(() => lowerCell.typeId);
        const chosen = chooseHinge(lowerCell, typeId, plan.sector, plan.back, plan.hinge, heldRsItem(ev.player) ? 1 : 0);

        let facing = chosen.mateFacing ?? plan.facing;
        let sector = OPPOSITE[facing];

        const hinge = chosen.pair ? (hingeDirOf(facing, 1) === chosen.hingeSide ? 1 : 0) : chosen.hinge;
        let back = chosen.pair ? (chosen.panel === facing ? 1 : 0) : chosen.back;
        const lowerBelow = safe(() => lowerCell.below());
        let panelDir = back === 1 ? facing : OPPOSITE[facing];
        if (!chosen.pair && !doorFootingOk(lowerBelow, panelDir)) {
          // adapt to the footing: the opposite wall of the same cell, then any wall that is supported (stairs)
          const alt = OPPOSITE[panelDir];
          if (doorFootingOk(lowerBelow, alt)) {
            back = 1 - back;
            panelDir = alt;
          } else {
            const other = DIRS.find((d) => doorFootingOk(lowerBelow, d));
            if (other) {
              facing = other;
              sector = OPPOSITE[facing];
              back = 1;
              panelDir = other;
            }
          }
        }
        const hingeDir = hingeDirOf(facing, hinge);
        if (!doorFootingOk(lowerBelow, panelDir)) {
          ev.cancel = true;
          const who = ev.player;
          system.run(() => actionBar(who, "gg.msg.door_footing"));
          return;
        }
        camoCtx = { kind: "door", panel: panelDir };
        const mateLeaf = chosen.pair ? chosen.mateBlock : undefined;
        const camos = chooseDoorCamos(lowerCell, upperCell, panelDir, hingeDir, mateLeaf, plan.support, lowerBelow);
        const camoLower = camos.lower;
        const camoUpper = camos.upper;
        perm = perm
          .withState(STATE_VARIANT, variantOf(sector, back, hinge))
          .withState(STATE_OPEN, 0);
        perm = withCamoSkin(perm, camoLower);
        rememberDoor(plan.placedCell, { skinUpper: camoUpper, moveDown: plan.moveDown, player: ev.player, itemId: heldRsItem(ev.player) ? DOOR_RS_ITEM : typeId,
          lowerPos: plan.moveDown ? { x: lowerCell.x, y: lowerCell.y, z: lowerCell.z } : undefined,
          flip: chosen.flip ? { x: chosen.mateBlock.x, y: chosen.mateBlock.y, z: chosen.mateBlock.z } : undefined });
        debugPlan(ev.player, ev, plan, chosen);
      }
      ev.permutationToPlace = perm;
    } catch (e) {
      console.warn(`[super_door] failed to select orientation/disguise: ${e}`);
    } finally {
      camoCtx = null;
    }
  },

  onPlace(ev) {
    try {
      const block = ev.block;
      powerSeen.delete(posKey(block));
      if (TRAPDOOR_IDS.includes(safe(() => block.typeId))) {
        // make sure the planned leaf side survived the engine's own trait handling
        const key = posKey(block);
        const plan = plannedLeaf.get(key);
        plannedLeaf.delete(key);
        if (plan && system.currentTick - plan.tick <= 20 && block.permutation.getState(STATE_CARDINAL) !== plan.leaf) {
          safe(() => block.setPermutation(block.permutation.withState(STATE_CARDINAL, plan.leaf)));
        }
      }
      if (!BINDABLE_IDS.has(safe(() => block.typeId))) return;
      setPowered(posKey(block), false);
      if (TRAPDOOR_IDS.includes(safe(() => block.typeId))) return;
      if (halfOf(block) !== 0) return;
      const info = takeDoorInfo(block);
      const { x, y, z } = block;
      if (info && info.flip) {
        // the neighbour's hinge faced the new leaf: mirror it (both halves), then both leaves form a double door
        const fl = info.flip;
        const run = () => {
          const mate = safe(() => block.dimension.getBlock(fl));
          if (!mate || !DOOR_IDS.includes(safe(() => mate.typeId))) return;
          for (const p of partsOf(mate)) {
            const v = safe(() => p.permutation.getState(STATE_VARIANT));
            if (v === undefined) continue;
            safe(() => p.setPermutation(p.permutation.withState(STATE_VARIANT, v ^ 1)));
          }
          syncPair(lowerOf(partsOf(mate)) ?? mate);
        };
        try { run(); } catch (e) { /* retried below */ }
        // Do not repeat the XOR on the next tick: that would undo an already applied flip.
      }
      try {
        if (info?.moveDown) {
          const lower = safe(() => block.dimension.getBlock(info.lowerPos));
          if (!lower || !isReplaceable(lower)) {
            // The lower space changed between the before/on-place events. Do not overwrite it.
            clearDoorBlockSilently(block);
            if (info.player && info.itemId) refundItem(info.player, info.itemId);
            console.warn("[super_door] lower space changed while placing from ceiling");
            return;
          }
          const lowerPerm = block.permutation;
          block.setPermutation(withCamoSkin(lowerPerm, info.skinUpper));
          lower.setPermutation(lowerPerm);
        } else placeUpperHalf(block, info);
      } catch (e) {
        system.run(() => {
          try {
            if (info?.moveDown) { console.warn("[super_door] ceiling placement failed; manual cleanup may be needed"); return; }
            const fresh = safe(() => block.dimension.getBlock({ x, y, z }));
            placeUpperHalf(fresh ?? block, info);
          } catch (e2) {
            console.warn(`[super_door] failed to place upper door half: ${e2}`);
          }
        });
      }
    } catch (e) {

    }
  },

  onPlayerBreak(ev) {
    try {
      const old = ev.brokenBlockPermutation;
      const typeId = safe(() => old.blockType?.id) ?? safe(() => old.type?.id);
      if (!typeId || !DOOR_IDS.includes(typeId)) return;
      const block = ev.block;
      const dim = ev.dimension ?? safe(() => block.dimension);
      const upper = wasUpperHalf(dim, block.x, block.y, block.z, typeId) ? 1 : 0;
      const lowerY = upper === 1 ? block.y - 1 : block.y;
      const handled = claimDoorOnce(dim, block.x, lowerY, block.z);
      const otherY = upper === 1 ? block.y - 1 : block.y + 1;
      const other = safe(() => dim.getBlock({ x: block.x, y: otherY, z: block.z }));
      if (other && safe(() => other.typeId) === typeId) {
        clearDoorBlockSilently(other);
      }
      forgetPoweredAt(dim, block.x, lowerY, block.z);
      if (handled && shouldDropLoot(ev, dim, block.x, lowerY, block.z)) {
        safe(() => dim.spawnItem(new ItemStack(dropItemFor(typeId, old), 1), { x: block.x + 0.5, y: lowerY + 0.5, z: block.z + 0.5 }));
      }
    } catch (e) {
      console.warn(`[super_door] onPlayerBreak failed: ${e}`);
    }
  },

  onBreak(ev) {
    try {
      const old = ev.brokenBlockPermutation;
      const typeId = safe(() => old.blockType?.id) ?? safe(() => old.type?.id);
      if (!typeId || !DOOR_IDS.includes(typeId)) return;
      const block = ev.block;
      const bKey = posKey(block);
      if (suppressedDoorRemovals.delete(bKey)) return;
      if (safe(() => block.typeId) === typeId) return;
      const dim = ev.dimension ?? safe(() => block.dimension);
      const upper = wasUpperHalf(dim, block.x, block.y, block.z, typeId) ? 1 : 0;
      const lowerY = upper === 1 ? block.y - 1 : block.y;
      const otherY = upper === 1 ? block.y - 1 : block.y + 1;
      const other = safe(() => dim.getBlock({ x: block.x, y: otherY, z: block.z }));
      if (other && safe(() => other.typeId) === typeId) {
        clearDoorBlockSilently(other);
      }
      forgetPoweredAt(dim, block.x, lowerY, block.z);
      if (!claimDoorOnce(dim, block.x, lowerY, block.z)) return;
      if (!shouldDropLoot(ev, dim, block.x, lowerY, block.z)) return;
      safe(() => dim.spawnItem(new ItemStack(dropItemFor(typeId, old), 1), { x: block.x + 0.5, y: lowerY + 0.5, z: block.z + 0.5 }));
    } catch (e) {
      console.warn(`[super_door] failed to remove opposite door half: ${e}`);
    }
  },
};

function partsOf(block) {
  const typeId = safe(() => block.typeId);
  if (!typeId) return [];
  if (!DOOR_IDS.includes(typeId)) return [block];

  const sameType = (b) => (!!b && safe(() => b.typeId) === typeId ? b : undefined);
  const other = sameType(safe(() => block.above())) ?? sameType(safe(() => block.below()));
  const parts = other ? [block, other] : [block];
  parts.sort((a, b) => a.y - b.y);
  return parts;
}

const lastToggle = new Map();

function playOpenSound(block, opened, params) {
  const id = opened ? params?.open_sound : params?.close_sound;
  if (!id) return;
  const isDoor = DOOR_IDS.includes(safe(() => block.typeId));
  safe(() => block.dimension.playSound(id, { x: block.x + 0.5, y: block.y + (isDoor ? 1 : 0.5), z: block.z + 0.5 }));
}

function setOpen(block, desired, params) {
  const parts = partsOf(block);
  if (parts.length === 0) return false;

  if (DOOR_IDS.includes(safe(() => block.typeId)) && parts.length !== 2) {
    // A half was destroyed by an explosion or another player: keep the remaining
    // half usable instead of leaving an unopenable door behind.
    if (parts.length === 1) console.warn("[super_door] opposite door half missing - toggling the remaining half");
    else return false;
  }
  const current = (safe(() => block.permutation.getState(STATE_OPEN), 0) ?? 0) === 1;
  const target = desired === undefined ? !current : desired;
  const lower = parts[0];
  if (desired === undefined) {
    const key = posKey(lower);
    if (lastToggle.get(key) === system.currentTick) return false;
    lastToggle.set(key, system.currentTick);
    if (lastToggle.size > 256) lastToggle.clear();
  }
  const wanted = target ? 1 : 0;
  const same = parts.every((p) => (safe(() => p.permutation.getState(STATE_OPEN), 0) ?? 0) === wanted);
  if (same) return false;
  for (const p of parts) p.setPermutation(p.permutation.withState(STATE_OPEN, wanted));
  if (target !== current) playOpenSound(lower, target, params);
  return true;
}

const lowerOf = (parts) => parts.find((p) => halfOf(p) === 0 && DOOR_IDS.includes(safe(() => p.typeId)));

function candidateOf(lower) {
  const perm = safe(() => lower.permutation);
  if (!perm) return undefined;
  const me = shapeOf(safe(() => perm.getState(STATE_VARIANT), 0) ?? 0);
  const handle = OPPOSITE[me.swing];

  // partner: the neighbour on my handle side, same wall, same lock mode, hinged on its own outer edge
  const n = offsetBy(lower, VEC[handle]);
  const v = leafVariant(n, safe(() => lower.typeId));
  if (v === undefined) return undefined;
  if (lockOfBlock(n) !== lockOfBlock(lower)) return undefined;
  const mate = shapeOf(v);
  return mate.panel === me.panel && mate.swing === handle ? n : undefined;
}

function pairedDoor(lower) {
  const c = candidateOf(lower);
  if (!c) return undefined;
  const back = candidateOf(c);
  if (!back || back.x !== lower.x || back.y !== lower.y || back.z !== lower.z) return undefined;
  return c;
}

function syncPair(lower) {
  if (!lower) return;
  const pair = pairedDoor(lower);
  if (!pair) return;
  const opened = (safe(() => lower.permutation.getState(STATE_OPEN), 0) ?? 0) === 1;
  setOpen(pair, opened, undefined);
}

const isLocked = (b) => (safe(() => b.permutation.getState(STATE_LOCK), 0) ?? 0) === 1;

const hintAt = new Map();
/** Redstone-only (locked) door/trapdoor clicked by hand: short rate-limited hint. */
function lockedHint(player) {
  if (!player) return;
  if (safe(() => player.isSneaking) === true) return;
  const held = safe(() => player.getComponent("minecraft:inventory")?.container?.getItem(player.selectedSlotIndex));
  if (held && String(held.typeId).startsWith("gg:")) return;
  const now = system.currentTick;
  const last = hintAt.get(player.id);
  if (last !== undefined && now - last < 60) return;
  hintAt.set(player.id, now);
  if (hintAt.size > 128) hintAt.clear();
  actionBar(player, "gg.msg.locked");
}

const handToggledAt = new Map();
const markHandToggle = (b) => {
  const lw = lowerOf(partsOf(b)) ?? b;
  handToggledAt.set(posKey(lw), system.currentTick);
  if (handToggledAt.size > 256) handToggledAt.clear();
};

const ToggleByHand = {
  onPlayerInteract(ev, arg) {
    try {
      markHandToggle(ev.block);
      if (holdingRemoteTorch(ev.player) && safe(() => ev.player.isSneaking) === true) return;
      if (isLocked(ev.block)) {
        lockedHint(ev.player);
        return;
      }
      if (!setOpen(ev.block, undefined, arg?.params)) return;
      const isDoor = DOOR_IDS.includes(safe(() => ev.block.typeId));
      if (isDoor) syncPair(lowerOf(partsOf(ev.block)) ?? ev.block);
      // Opening by hand never touches torches: wireless torches are one-way (torch -> door).
    } catch (e) {
      console.warn(`[super_door] failed to toggle state: ${e}`);
    }
  },
};

// 2.6.0 insurance: whatever the disguise, an unlocked door / trapdoor must open by hand. If the block component did not
// toggle it within a tick after the interaction, the script does it (the component marks every toggle it handles).
on(world.beforeEvents.playerInteractWithBlock, (ev) => {
  try {
    if (ev.isFirstEvent === false) return;
    const target = ev.block;
    const id = target && safe(() => target.typeId);
    if (!id || !(DOOR_IDS.includes(id) || TRAPDOOR_IDS.includes(id))) return;
    const player = ev.player;
    const sneaking = safe(() => player.isSneaking) === true;
    const item = ev.itemStack;
    if (sneaking && (item || holdingRemoteTorch(player))) return;
    const dim = target.dimension; const loc = { x: target.x, y: target.y, z: target.z };
    const t0 = system.currentTick;
    system.run(() => {
      try {
        const fresh = dim.getBlock(loc);
        if (!fresh || safe(() => fresh.typeId) !== id) return;
        if (isLocked(fresh)) return;
        const at = handToggledAt.get(posKey(lowerOf(partsOf(fresh)) ?? fresh));
        if (at !== undefined && at >= t0 - 1) return;
        if (!setOpen(fresh, undefined, defaultDoorSounds(fresh))) return;
        if (DOOR_IDS.includes(id)) syncPair(lowerOf(partsOf(fresh)) ?? fresh);
      } catch (e) { console.warn(`[super_door] hand fallback failed: ${e}`); }
    });
  } catch (e) { /* ignore */ }
}, "world.beforeEvents.playerInteractWithBlock(hand fallback)");

const powerSeen = new Map();

// Remembered power state of every door leaf (key = posKey of the lower half). Persistent, so a reload
// does not produce a phantom "power appeared" edge.
const WDP_POWERED = "gg:powered_doors";
let _poweredCache = null;
function poweredSet() {
  if (_poweredCache === null) _poweredCache = new Set(readShardedList(WDP_POWERED));
  return _poweredCache;
}
const isPowered = (key) => poweredSet().has(key);
function setPowered(key, on) {
  const set = poweredSet();
  if (set.has(key) === !!on) return;
  if (on) set.add(key); else set.delete(key);
  writeShardedList(WDP_POWERED, [...set]);
}
function forgetPoweredAt(dim, x, y, z) {
  const id = safe(() => dim.id);
  if (id) setPowered(`${id}|${x}|${y}|${z}`, false);
}

const ALL_6_VECS = [
  { x: 0, y: 1, z: 0 },
  { x: 0, y: -1, z: 0 },
  { x: 0, y: 0, z: -1 },
  { x: 0, y: 0, z: 1 },
  { x: 1, y: 0, z: 0 },
  { x: -1, y: 0, z: 0 },
];

/** Sounds of a door/trapdoor block: iron when locked (redstone-only), wooden otherwise. */
function defaultDoorSounds(block) {
  const isDoor = DOOR_IDS.includes(safe(() => block.typeId));
  const locked = isLocked(block);
  const m = locked ? "iron" : "wooden";
  return isDoor ? { open_sound: `open.${m}_door`, close_sound: `close.${m}_door` }
    : { open_sound: `open.${m}_trapdoor`, close_sound: `close.${m}_trapdoor` };
}

function isPoweredByTorchLever(target) {
  if (!target) return false;
  for (const v of ALL_6_VECS) {
    const nb = offsetBy(target, v);
    if (!nb) continue;
    const nbId = safe(() => nb.typeId);
    if (!nbId) continue;
    if (REDSTONE_TORCH_IDS.has(nbId)) {
      const on = (safe(() => nb.permutation.getState(STATE_ON), 0) ?? 0) === 1;
      if (on) return true;
      continue;
    }
    if (isSolidSupport(nb)) {
      for (const tv of ALL_6_VECS) {
        const tb = offsetBy(nb, tv);
        if (!tb) continue;
        const tbId = safe(() => tb.typeId);
        if (!tbId || !REDSTONE_TORCH_IDS.has(tbId)) continue;
        const on = (safe(() => tb.permutation.getState(STATE_ON), 0) ?? 0) === 1;
        if (!on) continue;
        const f = safe(() => tb.permutation.getState(STATE_FACE), 0) ?? 0;
        const attachDir = TORCH_ATTACH_DIR[f];
        const supVec = attachDir ? VEC[attachDir] : undefined;
        if (supVec && tb.x + supVec.x === nb.x && tb.y + supVec.y === nb.y && tb.z + supVec.z === nb.z) {
          return true;
        }
      }
    }
  }
  return false;
}

function evaluateDoorGroupRedstone(block, explicitBlock, explicitPower, soundParams) {
  const parts = partsOf(block);
  if (parts.length === 0) return;
  const now = system.currentTick;
  const lower = lowerOf(parts);
  const pair = lower ? pairedDoor(lower) : undefined;
  const group = pair ? [...parts, ...partsOf(pair)] : parts;
  let on = false;
  for (const p of group) {
    const isExplicit = explicitBlock && p.x === explicitBlock.x && p.y === explicitBlock.y && p.z === explicitBlock.z;
    let level = 0;
    if (isExplicit && typeof explicitPower === "number") {
      level = explicitPower;
    } else {
      const seen = powerSeen.get(posKey(p));
      const seenLevel = seen && (now - seen.tick <= 2) ? seen.level : undefined;
      const liveLevel = safe(() => p.getRedstonePower(), 0) ?? 0;
      level = Math.max(seenLevel ?? 0, liveLevel);
    }
    if (level > 0 || isPoweredByTorchLever(p)) {
      on = true;
      break;
    }
  }
  // Edge-triggered: only a change of the power state moves the door. Hand-opening a door never
  // flips the remembered power state, so the next (unpowered) redstone update leaves it alone.
  const leaves = pair ? [lower ?? block, pair] : [lower ?? block];
  const keys = leaves.map((l) => posKey(l));
  if (keys.every((k) => isPowered(k) === on)) return;
  for (const k of keys) setPowered(k, on);
  const sParams = defaultDoorSounds(block);
  setOpen(block, on, sParams);
  if (pair) setOpen(pair, on, undefined);
}

function syncAdjacentRedstoneDoors(torchBlock, faceOverride) {
  if (!torchBlock) return;
  const f = faceOverride ?? (safe(() => torchBlock.permutation.getState(STATE_FACE), 0) ?? 0);
  const attachDir = TORCH_ATTACH_DIR[f];
  const supVec = attachDir ? VEC[attachDir] : undefined;
  const support = supVec ? offsetBy(torchBlock, supVec) : undefined;
  const visited = new Set();
  const checkAnchor = (anchor) => {
    if (!anchor) return;
    for (const v of ALL_6_VECS) {
      const nb = offsetBy(anchor, v);
      if (!nb) continue;
      const id = safe(() => nb.typeId);
      if (!id || !BINDABLE_IDS.has(id)) continue;
      const parts = partsOf(nb);
      const canonical = lowerOf(parts) ?? nb;
      const k = posKey(canonical);
      if (visited.has(k)) continue;
      visited.add(k);
      evaluateDoorGroupRedstone(canonical, undefined, undefined, defaultDoorSounds(canonical));
    }
  };
  checkAnchor(torchBlock);
  if (support && isSolidSupport(support)) checkAnchor(support);
}

const ToggleByRedstone = {
  onRedstoneUpdate(ev, arg) {
    try {
      const block = ev.block;
      const parts = partsOf(block);
      if (parts.length === 0) return;
      powerSeen.set(posKey(block), { level: ev.powerLevel, tick: system.currentTick });
      if (powerSeen.size > 4096) powerSeen.clear();
      evaluateDoorGroupRedstone(block, block, ev.powerLevel, arg?.params);
      system.run(() => {
        try { evaluateDoorGroupRedstone(block, undefined, undefined, arg?.params); } catch (e) {}
      });
    } catch (e) {
      console.warn(`[super_door] redstone update failed: ${e}`);
    }
  },
};

const TORCH_IDS = ["gg:torch_lever", "gg:torch_lever_remote", "gg:soul_torch_lever", "gg:soul_torch_lever_remote"];
const REDSTONE_TORCH_IDS = new Set(["gg:torch_lever", "gg:soul_torch_lever"]);
const REMOTE_TORCH_IDS = new Set(["gg:torch_lever_remote", "gg:soul_torch_lever_remote"]);
const SOUL_TORCH_IDS = new Set(["gg:soul_torch_lever", "gg:soul_torch_lever_remote"]);
const BINDABLE_IDS = new Set([...DOOR_IDS, ...TRAPDOOR_IDS]);
const STATE_ON = "gg:on";
const STATE_FACE = "gg:face";
const WDP_REGISTRY = "gg:torch_registry";
const WDP_DOORS = "gg:door_uids";
const WDP_SEQ   = "gg:door_seq";
const WDP_SALT  = "gg:door_salt";
const SHARD_CHAR_LIMIT = 20000;

const TORCH_ATTACH_DIR = { 0: "down", 1: "north", 2: "east", 3: "south", 4: "west" };

const TORCH_FACE_BY_CLICK = { Up: 0, North: 3, South: 1, East: 4, West: 2 };
const TORCH_FX = "minecraft:basic_flame_particle";

const SOUL_FX = "minecraft:blue_flame_particle";

const BIND_TTL_TICKS = 20 * 60;

function holdingRemoteTorch(player) {
  if (!player) return false;
  const item = safe(() => player.getComponent("minecraft:inventory")?.container?.getItem(player.selectedSlotIndex));
  return !!item && REMOTE_TORCH_IDS.has(item.typeId);
}

function readJsonList(raw) {
  try {
    const v = JSON.parse(raw ?? "[]");
    return Array.isArray(v) ? v : [];
  } catch (e) { return []; }
}

function readShardedList(baseKey) {
  try {
    const count = safe(() => world.getDynamicProperty(`${baseKey}:chunks`));
    if (typeof count === "number" && count > 0) {
      let raw = "";
      for (let i = 0; i < count; i++) {
        const part = safe(() => world.getDynamicProperty(`${baseKey}:${i}`), "");
        if (typeof part === "string") raw += part;
      }
      return readJsonList(raw);
    }
    const legacy = safe(() => world.getDynamicProperty(baseKey));
    if (typeof legacy === "string" && legacy.length > 0) {
      return readJsonList(legacy);
    }
  } catch (e) {}
  return [];
}

function writeShardedList(baseKey, list) {
  try {
    const raw = JSON.stringify(list);
    if (raw.length <= SHARD_CHAR_LIMIT) {
      const prevCount = safe(() => world.getDynamicProperty(`${baseKey}:chunks`), 0) ?? 0;
      world.setDynamicProperty(baseKey, raw);
      if (prevCount > 0) {
        for (let i = 0; i < prevCount; i++) safe(() => world.setDynamicProperty(`${baseKey}:${i}`, undefined));
        safe(() => world.setDynamicProperty(`${baseKey}:chunks`, undefined));
      }
      return;
    }
    const prevCount = safe(() => world.getDynamicProperty(`${baseKey}:chunks`), 0) ?? 0;
    const chunks = Math.ceil(raw.length / SHARD_CHAR_LIMIT);
    for (let i = 0; i < chunks; i++) {
      world.setDynamicProperty(`${baseKey}:${i}`, raw.slice(i * SHARD_CHAR_LIMIT, (i + 1) * SHARD_CHAR_LIMIT));
    }
    for (let i = chunks; i < prevCount; i++) {
      safe(() => world.setDynamicProperty(`${baseKey}:${i}`, undefined));
    }
    world.setDynamicProperty(`${baseKey}:chunks`, chunks);
    safe(() => world.setDynamicProperty(baseKey, undefined));
  } catch (e) {
    console.warn(`[storage] failed to save ${baseKey} (${list.length} entries): ${e}`);
  }
}

let _registryCache = null;
let _doorsCache = null;

function readRegistry() {
  if (_registryCache === null) _registryCache = readShardedList(WDP_REGISTRY);
  return _registryCache;
}
function writeRegistry(list) {
  _registryCache = list;
  writeShardedList(WDP_REGISTRY, list);
}

const DIM_IDS = ["minecraft:overworld", "minecraft:nether", "minecraft:the_end"];
const dimIndex = (id) => Math.max(0, DIM_IDS.indexOf(String(id)));
const posOf = (b) => [b.x, b.y, b.z];
const samePos = (p, b) => !!p && p[0] === b.x && p[1] === b.y && p[2] === b.z;
const sameArr = (a, b) => (a === null || a === undefined) === (b === null || b === undefined) &&
  (!a || !b || (a[0] === b[0] && a[1] === b[1] && a[2] === b[2]));

function readDoors() {
  if (_doorsCache === null) _doorsCache = readShardedList(WDP_DOORS);
  return _doorsCache;
}
function writeDoors(list) {
  _doorsCache = list;
  writeShardedList(WDP_DOORS, list);
}
function doorSalt() {
  let s = safe(() => world.getDynamicProperty(WDP_SALT));
  if (typeof s !== "string" || s.length < 4) {
    const r = () => Math.floor(Math.random() * 0xFFFFFFFF).toString(36).padStart(7, "0");
    s = `${r()}${r()}`;
    safe(() => world.setDynamicProperty(WDP_SALT, s));
  }
  return s;
}

function doorUidText(seq) { return `gd-${doorSalt()}-${Number(seq).toString(36).padStart(6, "0")}`; }
function nextDoorSeq() {
  const n = (safe(() => world.getDynamicProperty(WDP_SEQ), 0) ?? 0) + 1;
  safe(() => world.setDynamicProperty(WDP_SEQ, n));
  return n;
}

function probeDoor(dim, p) {
  if (!p) return { state: "none" };
  const b = safe(() => dim.getBlock({ x: p[0], y: p[1], z: p[2] }));
  const t = b ? safe(() => b.typeId) : undefined;
  if (!t) return { state: "unloaded" };
  return BINDABLE_IDS.has(t) ? { state: "door", block: b } : { state: "gone" };
}
function doorRecordOf(list, lower) {
  const d = dimIndex(safe(() => lower.dimension.id));
  return list.find((e) => e && e.d === d && (samePos(e.p, lower) || samePos(e.m, lower)));
}

function doorSeqOf(lower, create) {
  if (!lower) return undefined;
  const list = readDoors();
  const mate = DOOR_IDS.includes(safe(() => lower.typeId)) ? pairedDoor(lower) : undefined;
  let rec = doorRecordOf(list, lower) ?? (mate ? doorRecordOf(list, mate) : undefined);
  if (!rec) {
    if (!create) return undefined;
    pruneDoors(list);
    rec = { u: nextDoorSeq(), d: dimIndex(safe(() => lower.dimension.id)), p: posOf(lower), m: mate ? posOf(mate) : null };
    list.push(rec);
    writeDoors(list);
    return rec.u;
  }
  const want = mate ? posOf(mate) : null;
  if (!samePos(rec.p, lower) || !sameArr(rec.m, want)) { rec.p = posOf(lower); rec.m = want; writeDoors(list); }
  return rec.u;
}

function pruneDoors(list) {
  for (let i = list.length - 1; i >= 0; i--) {
    const e = list[i];
    const dim = safe(() => world.getDimension(DIM_IDS[e?.d] ?? DIM_IDS[0]));
    if (!dim) continue;
    if (probeDoor(dim, e.p).state === "gone" && probeDoor(dim, e.m).state !== "door") list.splice(i, 1);
  }
  return list;
}

function doorLeavesBySeq(seq) {
  const list = readDoors();
  const rec = list.find((e) => e && e.u === seq);
  if (!rec) return { status: "gone", leaves: [] };
  const dim = safe(() => world.getDimension(DIM_IDS[rec.d] ?? DIM_IDS[0]));
  if (!dim) return { status: "unloaded", leaves: [] };
  let main = probeDoor(dim, rec.p);
  const mate = probeDoor(dim, rec.m);
  if (main.state === "gone" && mate.state === "door") {
    rec.p = posOf(mate.block); rec.m = null; writeDoors(list);
    main = mate;
  }
  if (main.state === "unloaded" || mate.state === "unloaded") return { status: "unloaded", leaves: [] };
  if (main.state !== "door") return { status: "gone", leaves: [] };
  const live = DOOR_IDS.includes(safe(() => main.block.typeId)) ? pairedDoor(main.block) : undefined;
  const liveP = live ? posOf(live) : null;
  if (!sameArr(rec.m, liveP)) { rec.m = liveP; writeDoors(list); }
  return { status: "ok", leaves: live ? [main.block, live] : [main.block] };
}

function doorLeavesOf(key, fallbackDim) {
  if (typeof key === "number") return doorLeavesBySeq(key);

  const dim = dimFromKey(key) ?? fallbackDim;
  const b = dim ? safe(() => blockFromKey(dim, key)) : undefined;
  const t = b ? safe(() => b.typeId) : undefined;
  if (!t) return { status: "unloaded", leaves: [] };
  if (!BINDABLE_IDS.has(t)) return { status: "gone", leaves: [] };
  const pair = DOOR_IDS.includes(t) ? pairedDoor(b) : undefined;
  return { status: "ok", leaves: pair ? [b, pair] : [b] };
}

function regEntry(list, key) {
  return list.find((e) => e && e.k === key);
}
function registerTorch(block, doorKey) {
  const list = readRegistry();
  const k = posKey(block);
  const soul = SOUL_TORCH_IDS.has(safe(() => block.typeId)) ? 1 : 0;
  const found = regEntry(list, k);
  if (found) {
    found.s = soul;
    if (doorKey !== undefined) found.d = doorKey || undefined;
  } else {
    const rec = { k, s: soul };
    if (doorKey) rec.d = doorKey;
    list.push(rec);
  }
  writeRegistry(list);
}
function unregisterTorch(block) {
  const k = posKey(block);
  const list = readRegistry();
  const next = list.filter((e) => e && e.k !== k);
  if (next.length !== list.length) writeRegistry(next);
}

function torchDoorKey(block) {
  const e = regEntry(readRegistry(), posKey(block));
  return e && e.d ? e.d : undefined;
}

function setTorchDoor(block, doorKey) {
  const list = readRegistry();
  const k = posKey(block);
  const e = regEntry(list, k);
  if (e) {
    if (doorKey) e.d = doorKey; else delete e.d;
  } else {
    const rec = { k, s: SOUL_TORCH_IDS.has(safe(() => block.typeId)) ? 1 : 0 };
    if (doorKey) rec.d = doorKey;
    list.push(rec);
  }
  writeRegistry(list);
}

function parsePosKey(key) {
  const parts = String(key).split("|");
  if (parts.length !== 4) return undefined;
  const x = +parts[1], y = +parts[2], z = +parts[3];
  if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) return undefined;
  return { dimId: parts[0], x, y, z };
}

function blockFromKey(dim, key) {
  const parsed = parsePosKey(key);
  if (!parsed) return undefined;
  return safe(() => dim.getBlock({ x: parsed.x, y: parsed.y, z: parsed.z }));
}

function dimFromKey(key) {
  const id = String(key).split("|")[0];
  return safe(() => world.getDimension(id));
}

function syncTorchesOfDoor(dim, doorKey, on) {
  if (doorKey === undefined || doorKey === null) return;
  const list = readRegistry();
  let changed = false;
  for (const e of list) {
    if (!e || e.d !== doorKey) continue;
    const d = dimFromKey(e.k) ?? dim;
    const tb = d ? blockFromKey(d, e.k) : undefined;
    if (!tb) continue;
    if (!TORCH_IDS.includes(safe(() => tb.typeId))) { e.dead = true; changed = true; continue; }
    const p = safe(() => tb.permutation);
    if (!p) continue;
    if ((safe(() => p.getState(STATE_ON), 0) ?? 0) !== (on ? 1 : 0)) {
      safe(() => tb.setPermutation(p.withState(STATE_ON, on ? 1 : 0)));
    }
  }
  if (changed) writeRegistry(list.filter((x) => x && !x.dead));
}

const soundsOf = (b) => defaultDoorSounds(b);

function applyTorchToDoor(torch, key, on, player) {
  const dim = safe(() => torch.dimension);
  const { status, leaves } = doorLeavesOf(key, dim);
  if (status === "gone") {
    setTorchDoor(torch, undefined);
    actionBar(player, "gg.msg.link.gone");
    if (player) unlinkChime(torch);
    return;
  }
  if (status !== "ok") return;

  let first = true;
  for (const leaf of leaves) {
    setOpen(leaf, !!on, first ? soundsOf(leaf) : undefined);
    first = false;
  }
  syncTorchesOfDoor(dim, key, !!on);
}

function bindTorchToDoor(torch, key) {
  const dim = safe(() => torch.dimension);
  const { status } = doorLeavesOf(key, dim);
  if (status === "gone") { setTorchDoor(torch, undefined); return; }
  setTorchDoor(torch, key);
  // One-way link (torch -> door): the torch never mirrors the door. It only joins the group of
  // torches already linked to this door and copies their state; the first torch starts OFF.
  const myKey = posKey(torch);
  let on = 0;
  for (const e of readRegistry()) {
    if (!e || e.d !== key || e.k === myKey) continue;
    const d = dimFromKey(e.k) ?? dim;
    const tb = d ? blockFromKey(d, e.k) : undefined;
    if (!tb || !TORCH_IDS.includes(safe(() => tb.typeId))) continue;
    on = (safe(() => tb.permutation.getState(STATE_ON), 0) ?? 0) === 1 ? 1 : 0;
    break;
  }
  const p = safe(() => torch.permutation);
  if (p && (safe(() => p.getState(STATE_ON), 0) ?? 0) !== on) {
    safe(() => torch.setPermutation(p.withState(STATE_ON, on)));
  }
}

function torchHasSupport(block, face) {
  const dir = TORCH_ATTACH_DIR[face];
  if (!dir) return true;
  const nb = offsetBy(block, VEC[dir]);
  if (!nb) return true;
  const nbType = safe(() => nb.typeId);
  if (!nbType) return true;
  return isSolidSupport(nb);
}

const TORCH_FLAME_OFF = {
  down: [0, 0], up: [0, 0],
  north: [0, -0.27], south: [0, 0.27], east: [0.27, 0], west: [-0.27, 0],
};
const TORCH_FLAME_ON = {
  down: [0, 0], up: [0, 0],
  north: [0, -0.13], south: [0, 0.13], east: [0.13, 0], west: [-0.13, 0],
};
function torchFlamePos(block, face, on = false) {
  const dir = TORCH_ATTACH_DIR[face];
  const table = on ? TORCH_FLAME_ON : TORCH_FLAME_OFF;
  const off = table[dir] ?? [0, 0];
  const yOff = face === 0 ? (on ? 0.50 : 0.68) : (on ? 0.70 : 0.79);
  return { x: block.x + 0.5 + off[0], y: block.y + yOff, z: block.z + 0.5 + off[1] };
}

const pendingBind = new Map();

/** Coloured action-bar / chat helper: keeps every message localisable. */
function actionBar(player, key, args) {
  if (!player || !key) return;
  const payload = args && args.length
    ? { rawtext: [{ translate: key, with: args.map((a) => String(a)) }] }
    : { rawtext: [{ translate: key }] };
  safe(() => player?.onScreenDisplay?.setActionBar(payload));
}

function chatLine(player, key, args) {
  if (!player || !key) return;
  const payload = args && args.length
    ? { rawtext: [{ translate: key, with: args.map((a) => String(a)) }] }
    : { rawtext: [{ translate: key }] };
  safe(() => player?.sendMessage?.(payload));
}

function chime(block, pitch) {
  const dim = safe(() => block?.dimension);
  if (!dim) return;
  safe(() => dim.playSound("random.orb", { x: block.x + 0.5, y: block.y + 0.5, z: block.z + 0.5 }, { pitch: pitch ?? 1.6, volume: 0.55 }));
}

function linkChime(block) {
  chime(block, 1.7);
  safe(() => block?.dimension?.spawnParticle("minecraft:villager_happy", { x: block.x + 0.5, y: block.y + 0.9, z: block.z + 0.5 }));
}

function unlinkChime(block) {
  chime(block, 0.7);
}

const coordsOf = (b) => `${b.x}, ${b.y}, ${b.z}`;

function takePendingBind(playerId) {
  if (!playerId) return undefined;
  const rec = pendingBind.get(playerId);
  if (!rec) return undefined;
  if (system.currentTick - rec.tick > BIND_TTL_TICKS) { pendingBind.delete(playerId); return undefined; }
  return rec;
}

function startBindMode(player, target) {
  if (!player || !target || !BINDABLE_IDS.has(safe(() => target.typeId))) return false;
  const parts = partsOf(target);
  const lower = DOOR_IDS.includes(safe(() => target.typeId)) ? (lowerOf(parts) ?? target) : target;
  const isDoorTarget = DOOR_IDS.includes(safe(() => lower.typeId));
  const isPair = isDoorTarget && !!pairedDoor(lower);

  const key = doorSeqOf(lower, true) ?? posKey(lower);
  const prev = pendingBind.get(player.id);
  if (prev && prev.key === key && system.currentTick - prev.tick < 10) return true;
  pendingBind.set(player.id, { key, tick: system.currentTick, pair: isPair });
  if (pendingBind.size > 64) {
    for (const [id, r] of pendingBind) if (system.currentTick - r.tick > BIND_TTL_TICKS) pendingBind.delete(id);
  }
  const idText = typeof key === "number" ? doorUidText(key) : String(key);
  const trKey = !isDoorTarget ? "gg.msg.bind.trapdoor" : (isPair ? "gg.msg.bind.pair" : "gg.msg.bind.door");
  const payload = {
    rawtext: [
      { translate: trKey, with: [coordsOf(lower)] },
      { text: "\n" },
      { translate: "gg.msg.bind.id", with: [idText] },
    ],
  };
  safe(() => player.sendMessage(payload));
  safe(() => player?.onScreenDisplay?.setActionBar({ rawtext: [{ translate: trKey, with: [coordsOf(lower)] }] }));
  linkChime(lower);
  return true;
}

/** Sneak + tap an already placed wireless torch while holding a torch = copy its link. */
function copyTorchLink(player, torchBlock) {
  if (!player || !torchBlock) return false;
  const key = torchDoorKey(torchBlock);
  if (key === undefined || key === null) {
    actionBar(player, "gg.msg.unlinked");
    return false;
  }
  pendingBind.set(player.id, { key, tick: system.currentTick, pair: false });
  if (pendingBind.size > 64) {
    for (const [id, r] of pendingBind) if (system.currentTick - r.tick > BIND_TTL_TICKS) pendingBind.delete(id);
  }
  chatLine(player, "gg.msg.bind.copy", [coordsOf(torchBlock)]);
  linkChime(torchBlock);
  return true;
}

/** Sneak + tap a placed wireless torch with an empty hand = drop the link. */
function unlinkTorch(player, torchBlock) {
  if (!player || !torchBlock) return false;
  const key = torchDoorKey(torchBlock);
  if (key === undefined || key === null) {
    actionBar(player, "gg.msg.unlinked");
    return false;
  }
  setTorchDoor(torchBlock, undefined);
  chatLine(player, "gg.msg.unbound", [coordsOf(torchBlock)]);
  unlinkChime(torchBlock);
  return true;
}

on(world.beforeEvents.playerInteractWithBlock, (ev) => {
  try {
    if (ev.isFirstEvent === false) return;
    const player = ev.player;
    const target = ev.block;
    if (!player || safe(() => player.isSneaking) !== true || !target) return;
    const targetId = safe(() => target.typeId);
    const item = ev.itemStack ?? ev.beforeItemStack;
    const holdingRemote = !!item && REMOTE_TORCH_IDS.has(item.typeId);

    if (holdingRemote && REMOTE_TORCH_IDS.has(targetId)) {
      ev.cancel = true;
      system.run(() => { try { copyTorchLink(player, target); } catch (e) { console.warn(`[torch] copy link failed: ${e}`); } });
      return;
    }

    if (!item && REMOTE_TORCH_IDS.has(targetId)) {
      ev.cancel = true;
      system.run(() => { try { unlinkTorch(player, target); } catch (e) { console.warn(`[torch] unlink failed: ${e}`); } });
      return;
    }

    if (!holdingRemote) return;
    if (!BINDABLE_IDS.has(targetId)) return;
    ev.cancel = true;
    system.run(() => {
      try { startBindMode(player, target); }
      catch (e) { console.warn(`[torch] failed to record pending torch binding: ${e}`); }
    });
  } catch (e) {
    console.warn(`[torch] pre-bind handler failed: ${e}`);
  }
}, "world.beforeEvents.playerInteractWithBlock");

on(world.afterEvents.playerInteractWithBlock, (ev) => {
  try {
    if (ev.isFirstEvent === false) return;
    if (safe(() => ev.player?.isSneaking) !== true) return;
    const item = ev.beforeItemStack ?? ev.itemStack;
    if (!item || !REMOTE_TORCH_IDS.has(item.typeId)) return;
    startBindMode(ev.player, ev.block);
  } catch (e) {
    console.warn(`[torch] failed to record pending torch binding: ${e}`);
  }
}, "world.afterEvents.playerInteractWithBlock");

const pendingTorches = new Map();
const TorchLever = {
  beforeOnPlayerPlace(ev, arg) {
    try {
      const face = ev.face;
      const f = TORCH_FACE_BY_CLICK[face];
      if (f === undefined) { ev.cancel = true; return; }

      const cell = ev.block;
      const n = NORMALS[face];
      const support = n ? offsetBy(cell, { x: -n.x, y: -n.y, z: -n.z }) : undefined;
      if (!isSolidSupport(support)) { ev.cancel = true; return; }
      if (!arg?.params?.remote) {
        const playerId = safe(() => ev.player.id);
        if (playerId) pendingBind.delete(playerId);
      }
      if (arg?.params?.remote) {
        const playerId = safe(() => ev.player.id);
        const bind = takePendingBind(playerId);
        if (cell && bind) {
          pendingTorches.set(posKey(cell), { door: bind.key, playerId, tick: system.currentTick });
          if (pendingTorches.size > 64) {
            const now = system.currentTick;
            for (const [k, v] of pendingTorches) if (now - (v.tick ?? 0) > BIND_TTL_TICKS) pendingTorches.delete(k);
          }
        }
      }
      ev.permutationToPlace = ev.permutationToPlace
        .withState(STATE_FACE, f)
        .withState(STATE_ON, 0);
    } catch (e) {
      console.warn(`[torch] failed to choose attachment face: ${e}`);
    }
  },
  onPlace(ev) {
    try {
      const block = ev.block;
      if (!TORCH_IDS.includes(safe(() => block.typeId))) return;
      const pt = pendingTorches.get(posKey(block));
      if (pt) {
        pendingTorches.delete(posKey(block));
        pendingBind.delete(pt.playerId);
        registerTorch(block, pt.door);
        bindTorchToDoor(block, pt.door);
        actionBar(ev.player, "gg.msg.linked");
        chatLine(ev.player, "gg.msg.linked.id", [coordsOf(block)]);
        linkChime(block);
      } else {
        registerTorch(block);
      }
    } catch (e) {
      console.warn(`[torch] placement handler failed: ${e}`);
    }
  },
  onPlayerInteract(ev, arg) {
    try {
      const block = ev.block;
      if (safe(() => ev.player?.isSneaking) === true) {
        const held = safe(() => ev.player.getComponent("minecraft:inventory")?.container?.getItem(ev.player.selectedSlotIndex));
        if (!held) return;
      }
      const perm = safe(() => block.permutation);
      if (!perm) return;
      const on = (safe(() => perm.getState(STATE_ON), 0) ?? 0) === 1;
      const f = safe(() => perm.getState(STATE_FACE), 0) ?? 0;
      const next = !on;
      safe(() => block.setPermutation(perm.withState(STATE_ON, next ? 1 : 0)));
      const at = { x: block.x + 0.5, y: block.y + 0.4, z: block.z + 0.5 };
      if (!safe(() => { block.dimension.playSound("random.lever_click", at); return true; }, false)) {
        safe(() => block.dimension.playSound("random.click", at));
      }
      if (arg?.params?.remote) {
        const key = torchDoorKey(block);
        if (key) applyTorchToDoor(block, key, next, ev.player);
        else actionBar(ev.player, "gg.msg.unlinked");
      } else {
        syncAdjacentRedstoneDoors(block, f);
        system.run(() => {
          try { syncAdjacentRedstoneDoors(block, f); } catch (e) {}
        });
      }
    } catch (e) {
      console.warn(`[torch] failed to toggle torch lever: ${e}`);
    }
  },
  onBreak(ev, arg) {
    try {
      const block = ev.block;
      const f = safe(() => ev.brokenBlockPermutation?.getState(STATE_FACE), undefined);
      unregisterTorch(block);
      if (!arg?.params?.remote) {
        syncAdjacentRedstoneDoors(block, f);
        system.run(() => {
          try { syncAdjacentRedstoneDoors(block, f); } catch (e) {}
        });
      }
    } catch (e) {   }
  },
};

let soulFxWorks = true;
const TORCH_ACTIVE_DIST_SQ = 64 * 64;

function checkAndDropTorchAt(dim, x, y, z, dropItem = true) {
  const b = safe(() => dim.getBlock({ x, y, z }));
  if (!b) return false;
  const id = safe(() => b.typeId);
  if (!id || !TORCH_IDS.includes(id)) return false;
  const face = safe(() => b.permutation.getState(STATE_FACE), 0) ?? 0;
  if (!torchHasSupport(b, face)) {
    if (dropItem) safe(() => dim.spawnItem(new ItemStack(id), { x: x + 0.5, y: y + 0.25, z: z + 0.5 }));
    safe(() => b.setType("minecraft:air"));
    unregisterTorch(b);
    if (REDSTONE_TORCH_IDS.has(id)) syncAdjacentRedstoneDoors(b, face);
    return true;
  }
  return false;
}

system.runInterval(() => {
  try {
    const list = readRegistry();
    if (list.length === 0) return;

    const playersByDim = new Map();
    const allPlayers = safe(() => world.getAllPlayers(), []) ?? [];
    for (const p of allPlayers) {
      const dId = safe(() => p.dimension.id);
      const loc = safe(() => p.location);
      if (!dId || !loc) continue;
      let arr = playersByDim.get(dId);
      if (!arr) playersByDim.set(dId, (arr = []));
      arr.push(loc);
    }
    if (playersByDim.size === 0) return;

    let changed = false;
    for (const e of list) {
      if (!e || typeof e.k !== "string") { e && (e.dead = true); changed = true; continue; }
      const parsed = parsePosKey(e.k);
      if (!parsed) { e.dead = true; changed = true; continue; }
      const pList = playersByDim.get(parsed.dimId);
      if (!pList || pList.length === 0) continue;

      let nearPlayer = false;
      for (const pl of pList) {
        const dx = pl.x - parsed.x, dy = pl.y - parsed.y, dz = pl.z - parsed.z;
        if (dx * dx + dy * dy + dz * dz <= TORCH_ACTIVE_DIST_SQ) { nearPlayer = true; break; }
      }
      if (!nearPlayer) continue;

      const dim = safe(() => world.getDimension(parsed.dimId));
      if (!dim) continue;

      const b = safe(() => dim.getBlock({ x: parsed.x, y: parsed.y, z: parsed.z }));
      if (!b) continue;
      const bType = safe(() => b.typeId);
      if (!bType) continue;
      if (!TORCH_IDS.includes(bType)) { if (!e.d) syncAdjacentRedstoneDoors(b); e.dead = true; changed = true; continue; }
      const perm = safe(() => b.permutation);
      const face = safe(() => perm.getState(STATE_FACE), 0) ?? 0;
      const isOn = (safe(() => perm.getState(STATE_ON), 0) ?? 0) === 1;
      const loc = torchFlamePos(b, face, isOn);
      if (e.s && soulFxWorks) {
        try { dim.spawnParticle(SOUL_FX, loc); }
        catch (err) { soulFxWorks = false; safe(() => dim.spawnParticle(TORCH_FX, loc)); }
      } else {
        safe(() => dim.spawnParticle(TORCH_FX, loc));
      }
      if (!torchHasSupport(b, face)) {
        safe(() => dim.spawnItem(new ItemStack(bType), { x: b.x + 0.5, y: b.y + 0.25, z: b.z + 0.5 }));
        safe(() => b.setType("minecraft:air"));
        if (REDSTONE_TORCH_IDS.has(bType)) syncAdjacentRedstoneDoors(b, face);
        e.dead = true; changed = true;
      }
    }
    if (changed) writeRegistry(list.filter((x) => x && !x.dead));
  } catch (e) {   }
}, 10);

function dropDoorIfUnsupported(dim, x, y, z, dropItem = true) {
  const b = safe(() => dim.getBlock({ x, y, z }));
  if (!b) return;
  const id = safe(() => b.typeId);
  if (!id || !DOOR_IDS.includes(id)) return;
  if (halfOf(b) !== 0) return;
  const panel = shapeOf(safe(() => b.permutation.getState(STATE_VARIANT), 0) ?? 0).panel;
  if (doorFootingOk(safe(() => b.below()), panel)) return;
  const parts = partsOf(b);
  const canDrop = claimDoorOnce(dim, x, y, z) && dropItem;
  const dropId = dropItemFor(id, safe(() => b.permutation));
  for (const part of parts) clearDoorBlockSilently(part);
  forgetPoweredAt(dim, x, y, z);
  if (canDrop) safe(() => dim.spawnItem(new ItemStack(dropId), { x: x + 0.5, y: y + 0.5, z: z + 0.5 }));
}

on(world.afterEvents.playerBreakBlock, (ev) => {
  const b = ev?.block;
  const dim = ev?.dimension ?? safe(() => b?.dimension);
  if (!dim || !b) return;
  const x = safe(() => b.x), y = safe(() => b.y), z = safe(() => b.z);
  if (typeof x !== "number") return;
  const brokenId = safe(() => ev.brokenBlockPermutation?.type?.id);
  refreshScaffold(safe(() => b.above()));        // scaffolding that stood on the broken block becomes unstable
  // Door halves are handled by the gg:camo_place component (onPlayerBreak); nothing else to do here.
  if (brokenId && (DOOR_IDS.includes(brokenId) || TRAPDOOR_IDS.includes(brokenId))) return;
  const shouldDrop = shouldDropLoot(ev, dim, x, y, z);
  dropDoorIfUnsupported(dim, x, y + 1, z, shouldDrop);
  cleanupOrphanDoorHalf(dim, x, y + 1, z);
  cleanupOrphanDoorHalf(dim, x, y + 2, z);
  for (const [dx, dy, dz] of [[0, 1, 0], [0, 0, -1], [0, 0, 1], [1, 0, 0], [-1, 0, 0]]) {
    checkAndDropTorchAt(dim, x + dx, y + dy, z + dz, shouldDrop);
  }
}, "world.afterEvents.playerBreakBlock");

on(world.afterEvents.blockExplode, (ev) => {
  const b = ev?.block;
  const dim = ev?.dimension ?? safe(() => b?.dimension);
  if (!dim || !b) return;
  const x = safe(() => b.x), y = safe(() => b.y), z = safe(() => b.z);
  if (typeof x !== "number") return;
  const brokenId = safe(() => ev.explodedBlockPermutation?.type?.id);
  if (brokenId && TORCH_IDS.includes(brokenId)) {
    unregisterTorch(b);
    const f = safe(() => ev.explodedBlockPermutation?.getState(STATE_FACE), undefined);
    if (REDSTONE_TORCH_IDS.has(brokenId)) syncAdjacentRedstoneDoors(b, f);
  }
  if (brokenId && DOOR_IDS.includes(brokenId)) {
    const upper = wasUpperHalf(dim, x, y, z, brokenId) ? 1 : 0;
    const lowerY = upper === 1 ? y - 1 : y;
    for (const dy of [1, -1]) {
      const o = safe(() => dim.getBlock({ x, y: y + dy, z }));
      if (o && safe(() => o.typeId) === brokenId) {
        clearDoorBlockSilently(o);
        break;
      }
    }
    forgetPoweredAt(dim, x, lowerY, z);
    if (claimDoorOnce(dim, x, lowerY, z)) {
      safe(() => dim.spawnItem(new ItemStack(dropItemFor(brokenId, ev.explodedBlockPermutation), 1), { x: x + 0.5, y: lowerY + 0.5, z: z + 0.5 }));
    }
  } else {
    dropDoorIfUnsupported(dim, x, y + 1, z, true);
  }
  for (const [dx, dy, dz] of [[0, 1, 0], [0, 0, -1], [0, 0, 1], [1, 0, 0], [-1, 0, 0]]) {
    checkAndDropTorchAt(dim, x + dx, y + dy, z + dz, true);
  }
}, "world.afterEvents.blockExplode");

/** Removes orphaned upper halves (lower half gone) and drops them politely. */
function cleanupOrphanDoorHalf(dim, x, y, z) {
  const b = safe(() => dim.getBlock({ x, y, z }));
  const id = b ? safe(() => b.typeId) : undefined;
  if (!id || !DOOR_IDS.includes(id)) return;
  if (halfOf(b) !== 0) return;
  const below = safe(() => b.below());
  const belowId = below ? safe(() => below.typeId) : undefined;
  if (belowId === id) return;
  const panel = shapeOf(safe(() => b.permutation.getState(STATE_VARIANT), 0) ?? 0).panel;
  if (doorFootingOk(below, panel)) return;
  clearDoorBlockSilently(b);
}

system.runInterval(() => {
  try {
    const now = system.currentTick;
    for (const [k, v] of pendingBind) if (now - v.tick > BIND_TTL_TICKS) pendingBind.delete(k);
    for (const [k, v] of pendingTorches) if (now - v.tick > BIND_TTL_TICKS) pendingTorches.delete(k);
    for (const [k, v] of pendingClicks) if (!v.length || now - v[v.length - 1].tick > 200) pendingClicks.delete(k);
    for (const [k, v] of pendingDoors) if (now - v.tick > 200) pendingDoors.delete(k);
    for (const [k, v] of hintAt) if (now - v > 400) hintAt.delete(k);
    if (recentDoorDrops.size > 256) {
      for (const [k, v] of recentDoorDrops) if (now - v > DOOR_DROP_WINDOW * 4) recentDoorDrops.delete(k);
    }
  } catch (e) { }
}, 100);

on(system.beforeEvents.startup, ({ blockComponentRegistry }) => {
  const reg = (id, impl) => {
    try {
      blockComponentRegistry.registerCustomComponent(id, impl);
    } catch (e) {
      console.warn(`[super_block] failed to register custom component ${id}: ${e}`);
    }
  };
  reg("gg:camo_place", CamoPlace);
  reg("gg:toggle_by_hand", ToggleByHand);
  reg("gg:toggle_by_redstone", ToggleByRedstone);
  reg("gg:torch_lever", TorchLever);
}, "system.beforeEvents.startup");

const WALL_GROUPS = [{"g":"G01","n":"full.cardinal.faced:front.opaque.ghost+door+trap+glass","b":[["minecraft:carved_pumpkin",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:smoker",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:furnace",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:blast_furnace",[["minecraft:cardinal_direction",["north","east","south","west"]]]]]},{"g":"G02","n":"full.cardinal.faced:front.opaque.ghost+door+trap+glass.light15","b":[["minecraft:lit_pumpkin",[["minecraft:cardinal_direction",["north","east","south","west"]]]]]},{"g":"G03","n":"full.cardinal.faced:front.opaque.ghost+door+trap+glass.light6","b":[["minecraft:vault",[["minecraft:cardinal_direction",["north","east","south","west"]]]]]},{"g":"G04","n":"full.cardinal.side+end.opaque.ghost+door+trap+glass","b":[["minecraft:pumpkin",[["minecraft:cardinal_direction",["north","east","south","west"]]]]]},{"g":"G05","n":"full.direction4.faced:front.opaque.ghost+door+trap+glass","b":[["minecraft:bee_nest",[["direction",[0,1,2,3]]]],["minecraft:chiseled_bookshelf",[["direction",[0,1,2,3]]]],["minecraft:loom",[["direction",[0,1,2,3]]]],["minecraft:beehive",[["direction",[0,1,2,3]]]]]},{"g":"G06","n":"full.facing6.faced:front.opaque.ghost+door+trap+glass.vertical_front_texture","b":[["minecraft:dropper",[["facing_direction",[0,1,2,3,4,5]]]],["minecraft:dispenser",[["facing_direction",[0,1,2,3,4,5]]]]]},{"g":"G07","n":"full.facing6.faced:multi.opaque.ghost+door+trap+glass","b":[["minecraft:jigsaw",[["facing_direction",[0,1,2,3,4,5]]]],["minecraft:command_block",[["facing_direction",[0,1,2,3,4,5]]]],["minecraft:observer",[["minecraft:facing_direction",["up","down","east","west","north","south"]]]],["minecraft:chain_command_block",[["facing_direction",[0,1,2,3,4,5]]]],["minecraft:repeating_command_block",[["facing_direction",[0,1,2,3,4,5]]]]]},{"g":"G08","n":"full.facing6_front_up.side+top+bottom.opaque.ghost+door+trap+glass","b":[["minecraft:barrel",[["facing_direction",[0,1,2,3,4,5]]]],["minecraft:sticky_piston",[["facing_direction",[0,1,2,3,4,5]]]],["minecraft:piston",[["facing_direction",[0,1,2,3,4,5]]]]]},{"g":"G09","n":"full.none.faced:multi.opaque.ghost+door+trap+glass","b":[["minecraft:dried_kelp_block",[]],["minecraft:crafting_table",[]],["minecraft:mushroom_stem",[]],["minecraft:cartography_table",[]],["minecraft:smithing_table",[]],["minecraft:fletching_table",[]]]},{"g":"G10","n":"full.none.side+end.alpha_test.ghost+door+trap+glass","b":[["minecraft:mangrove_roots",[]]]},{"g":"G11","n":"full.none.side+end.opaque.ghost+door+trap+glass","b":[["minecraft:melon_block",[]],["minecraft:ancient_debris",[]],["minecraft:bookshelf",[]],["minecraft:lodestone",[]],["minecraft:target",[]],["minecraft:chiseled_tuff_bricks",[]],["minecraft:chiseled_tuff",[]],["minecraft:blackstone",[]]]},{"g":"G12","n":"full.none.side+end+iso.opaque.ghost+door+trap+glass","b":[["minecraft:smooth_red_sandstone",[]],["minecraft:smooth_sandstone",[]],["minecraft:chiseled_sandstone",[]],["minecraft:chiseled_red_sandstone",[]],["minecraft:cut_red_sandstone",[]],["minecraft:cut_sandstone",[]]]},{"g":"G13","n":"full.none.side+top+bottom.alpha_test.ghost+door+trap+glass","b":[["minecraft:azalea",[]]]},{"g":"G14","n":"full.none.side+top+bottom.opaque.ghost+door+trap+glass","b":[["minecraft:tnt",[]],["minecraft:jukebox",[]],["minecraft:reinforced_deepslate",[]],["minecraft:respawn_anchor",[]]]},{"g":"G15","n":"full.none.side+top+bottom.opaque.ghost+door+trap+glass.light4","b":[["minecraft:trial_spawner",[]]]},{"g":"G16","n":"full.none.side+top+bottom.opaque.ghost+door+trap+glass.light6","b":[["minecraft:sculk_catalyst",[]]]},{"g":"G17","n":"full.none.side+top+bottom+iso.opaque.ghost+door+trap+glass","b":[["minecraft:crimson_nylium",[]],["minecraft:warped_nylium",[]],["minecraft:red_sandstone",[]],["minecraft:mycelium",[]],["minecraft:sandstone",[]],["minecraft:podzol",[]]]},{"g":"G18","n":"full.none.side+top+bottom+iso.opaque.ghost+door+trap+glass.biome_grass,tint","b":[["minecraft:grass_block",[]]]},{"g":"G19","n":"full.none.uniform.alpha_test.ghost+door+trap+glass","b":[["minecraft:waxed_copper_grate",[]],["minecraft:waxed_oxidized_copper_grate",[]],["minecraft:waxed_exposed_copper_grate",[]],["minecraft:waxed_weathered_copper_grate",[]],["minecraft:yellow_poplar_leaves",[]],["minecraft:red_poplar_leaves",[]],["minecraft:azalea_leaves",[]],["minecraft:pale_oak_leaves",[]],["minecraft:cherry_leaves",[]],["minecraft:azalea_leaves_flowered",[]],["minecraft:copper_grate",[]],["minecraft:oxidized_copper_grate",[]],["minecraft:orange_poplar_leaves",[]],["minecraft:weathered_copper_grate",[]],["minecraft:exposed_copper_grate",[]],["minecraft:mob_spawner",[]]]},{"g":"G20","n":"full.none.uniform.alpha_test.ghost+door+trap+glass.tint","b":[["minecraft:acacia_leaves",[]],["minecraft:birch_leaves",[]],["minecraft:oak_leaves",[]],["minecraft:mangrove_leaves",[]],["minecraft:dark_oak_leaves",[]],["minecraft:jungle_leaves",[]],["minecraft:spruce_leaves",[]]]},{"g":"G21","n":"full.none.uniform.blend.ghost+door+trap+glass.friction","b":[["minecraft:ice",[]]]},{"g":"G22.1","n":"full.none.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:potent_sulfur",[]],["minecraft:diamond_ore",[]],["minecraft:diamond_block",[]],["minecraft:amethyst_block",[]],["minecraft:andesite",[]],["minecraft:crimson_planks",[]],["minecraft:bamboo_mosaic",[]],["minecraft:bamboo_planks",[]],["minecraft:white_terracotta",[]],["minecraft:white_wool",[]],["minecraft:white_concrete",[]],["minecraft:white_concrete_powder",[]],["minecraft:white_shulker_box",[]],["minecraft:cyan_terracotta",[]],["minecraft:cyan_wool",[]],["minecraft:cyan_concrete",[]],["minecraft:cyan_concrete_powder",[]],["minecraft:cyan_shulker_box",[]],["minecraft:pale_moss_block",[]],["minecraft:warped_wart_block",[]],["minecraft:dripstone_block",[]],["minecraft:brain_coral_block",[]],["minecraft:brown_mushroom_block",[]],["minecraft:red_mushroom_block",[]],["minecraft:honeycomb_block",[]],["minecraft:dead_brain_coral_block",[]],["minecraft:dead_fire_coral_block",[]],["minecraft:dead_bubble_coral_block",[]],["minecraft:dead_horn_coral_block",[]],["minecraft:dead_tube_coral_block",[]],["minecraft:moss_block",[]],["minecraft:netherite_block",[]],["minecraft:nether_wart_block",[]],["minecraft:raw_iron_block",[]],["minecraft:raw_gold_block",[]],["minecraft:raw_copper_block",[]],["minecraft:fire_coral_block",[]],["minecraft:bubble_coral_block",[]],["minecraft:horn_coral_block",[]],["minecraft:tube_coral_block",[]]]},{"g":"G22.2","n":"full.none.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:cobblestone",[]],["minecraft:cherry_planks",[]],["minecraft:waxed_copper_bulb",[]],["minecraft:waxed_oxidized_copper_bulb",[]],["minecraft:waxed_oxidized_copper",[]],["minecraft:waxed_oxidized_cut_copper",[]],["minecraft:waxed_oxidized_chiseled_copper",[]],["minecraft:waxed_weathered_copper_bulb",[]],["minecraft:waxed_weathered_copper",[]],["minecraft:waxed_weathered_cut_copper",[]],["minecraft:waxed_weathered_chiseled_copper",[]],["minecraft:waxed_cut_copper",[]],["minecraft:waxed_exposed_copper_bulb",[]],["minecraft:waxed_exposed_copper",[]],["minecraft:waxed_exposed_cut_copper",[]],["minecraft:waxed_exposed_chiseled_copper",[]],["minecraft:waxed_chiseled_copper",[]],["minecraft:waxed_copper",[]],["minecraft:smooth_basalt",[]],["minecraft:smooth_stone",[]],["minecraft:mud_bricks",[]],["minecraft:deepslate_diamond_ore",[]],["minecraft:deepslate_iron_ore",[]],["minecraft:deepslate_gold_ore",[]],["minecraft:deepslate_emerald_ore",[]],["minecraft:deepslate_lapis_ore",[]],["minecraft:deepslate_copper_ore",[]],["minecraft:deepslate_redstone_ore",[]],["minecraft:deepslate_coal_ore",[]],["minecraft:light_blue_terracotta",[]],["minecraft:light_blue_wool",[]],["minecraft:light_blue_concrete",[]],["minecraft:light_blue_concrete_powder",[]],["minecraft:light_blue_shulker_box",[]],["minecraft:gravel",[]],["minecraft:granite",[]],["minecraft:diorite",[]],["minecraft:pale_oak_planks",[]],["minecraft:poplar_planks",[]],["minecraft:acacia_planks",[]]]},{"g":"G22.3","n":"full.none.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:birch_planks",[]],["minecraft:oak_planks",[]],["minecraft:spruce_planks",[]],["minecraft:dark_oak_planks",[]],["minecraft:jungle_planks",[]],["minecraft:cobbled_deepslate",[]],["minecraft:iron_ore",[]],["minecraft:iron_block",[]],["minecraft:yellow_terracotta",[]],["minecraft:yellow_wool",[]],["minecraft:yellow_concrete",[]],["minecraft:yellow_concrete_powder",[]],["minecraft:yellow_shulker_box",[]],["minecraft:mossy_stone_bricks",[]],["minecraft:mossy_cobblestone",[]],["minecraft:infested_stone_bricks",[]],["minecraft:infested_cobblestone",[]],["minecraft:infested_mossy_stone_bricks",[]],["minecraft:infested_stone",[]],["minecraft:infested_cracked_stone_bricks",[]],["minecraft:infested_chiseled_stone_bricks",[]],["minecraft:green_terracotta",[]],["minecraft:green_wool",[]],["minecraft:green_concrete",[]],["minecraft:green_concrete_powder",[]],["minecraft:green_shulker_box",[]],["minecraft:gold_ore",[]],["minecraft:gold_block",[]],["minecraft:emerald_ore",[]],["minecraft:emerald_block",[]],["minecraft:warped_planks",[]],["minecraft:calcite",[]],["minecraft:stone_bricks",[]],["minecraft:stone",[]],["minecraft:quartz_bricks",[]],["minecraft:cinnabar_bricks",[]],["minecraft:cinnabar",[]],["minecraft:polished_blackstone_bricks",[]],["minecraft:tuff_bricks",[]],["minecraft:nether_brick",[]]]},{"g":"G22.4","n":"full.none.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:brick_block",[]],["minecraft:deepslate_bricks",[]],["minecraft:bedrock",[]],["minecraft:brown_terracotta",[]],["minecraft:brown_wool",[]],["minecraft:brown_concrete",[]],["minecraft:brown_concrete_powder",[]],["minecraft:brown_shulker_box",[]],["minecraft:red_terracotta",[]],["minecraft:red_wool",[]],["minecraft:red_concrete",[]],["minecraft:red_nether_brick",[]],["minecraft:red_concrete_powder",[]],["minecraft:red_shulker_box",[]],["minecraft:lapis_ore",[]],["minecraft:lapis_block",[]],["minecraft:lime_terracotta",[]],["minecraft:lime_wool",[]],["minecraft:lime_concrete",[]],["minecraft:lime_concrete_powder",[]],["minecraft:lime_shulker_box",[]],["minecraft:mangrove_planks",[]],["minecraft:copper_bulb",[]],["minecraft:copper_ore",[]],["minecraft:copper_block",[]],["minecraft:noteblock",[]],["minecraft:nether_gold_ore",[]],["minecraft:oxidized_copper_bulb",[]],["minecraft:oxidized_copper",[]],["minecraft:oxidized_cut_copper",[]],["minecraft:oxidized_chiseled_copper",[]],["minecraft:orange_terracotta",[]],["minecraft:orange_wool",[]],["minecraft:orange_concrete",[]],["minecraft:orange_concrete_powder",[]],["minecraft:orange_shulker_box",[]],["minecraft:deepslate_tiles",[]],["minecraft:suspicious_gravel",[]],["minecraft:suspicious_sand",[]],["minecraft:gilded_blackstone",[]]]},{"g":"G22.5","n":"full.none.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:polished_cinnabar",[]],["minecraft:polished_sulfur",[]],["minecraft:polished_andesite",[]],["minecraft:polished_deepslate",[]],["minecraft:polished_granite",[]],["minecraft:polished_diorite",[]],["minecraft:polished_tuff",[]],["minecraft:polished_blackstone",[]],["minecraft:weathered_copper_bulb",[]],["minecraft:weathered_copper",[]],["minecraft:weathered_cut_copper",[]],["minecraft:weathered_chiseled_copper",[]],["minecraft:cracked_stone_bricks",[]],["minecraft:cracked_nether_bricks",[]],["minecraft:cracked_deepslate_tiles",[]],["minecraft:cracked_deepslate_bricks",[]],["minecraft:cracked_polished_blackstone_bricks",[]],["minecraft:soul_soil",[]],["minecraft:prismarine",[]],["minecraft:prismarine_bricks",[]],["minecraft:magenta_terracotta",[]],["minecraft:magenta_wool",[]],["minecraft:magenta_concrete",[]],["minecraft:magenta_concrete_powder",[]],["minecraft:magenta_shulker_box",[]],["minecraft:redstone_ore",[]],["minecraft:redstone_block",[]],["minecraft:redstone_lamp",[]],["minecraft:chiseled_cinnabar",[]],["minecraft:cut_copper",[]],["minecraft:chiseled_sulfur",[]],["minecraft:chiseled_deepslate",[]],["minecraft:chiseled_polished_blackstone",[]],["minecraft:chiseled_stone_bricks",[]],["minecraft:chiseled_nether_bricks",[]],["minecraft:pink_terracotta",[]],["minecraft:pink_wool",[]],["minecraft:pink_concrete",[]],["minecraft:pink_concrete_powder",[]],["minecraft:pink_shulker_box",[]]]},{"g":"G22.6","n":"full.none.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:quartz_ore",[]],["minecraft:light_gray_terracotta",[]],["minecraft:light_gray_wool",[]],["minecraft:light_gray_concrete",[]],["minecraft:light_gray_concrete_powder",[]],["minecraft:light_gray_shulker_box",[]],["minecraft:sulfur",[]],["minecraft:gray_terracotta",[]],["minecraft:gray_wool",[]],["minecraft:sulfur_bricks",[]],["minecraft:gray_concrete",[]],["minecraft:gray_concrete_powder",[]],["minecraft:gray_shulker_box",[]],["minecraft:blue_concrete",[]],["minecraft:blue_concrete_powder",[]],["minecraft:blue_shulker_box",[]],["minecraft:blue_terracotta",[]],["minecraft:blue_wool",[]],["minecraft:exposed_copper_bulb",[]],["minecraft:exposed_copper",[]],["minecraft:exposed_cut_copper",[]],["minecraft:exposed_chiseled_copper",[]],["minecraft:resin_block",[]],["minecraft:resin_bricks",[]],["minecraft:structure_block",[]],["minecraft:dark_prismarine",[]],["minecraft:chiseled_copper",[]],["minecraft:chiseled_resin_bricks",[]],["minecraft:tuff",[]],["minecraft:coal_ore",[]],["minecraft:coal_block",[]],["minecraft:packed_mud",[]],["minecraft:purple_terracotta",[]],["minecraft:purple_wool",[]],["minecraft:purple_concrete",[]],["minecraft:purple_concrete_powder",[]],["minecraft:purple_shulker_box",[]],["minecraft:chorus_flower",[]],["minecraft:budding_amethyst",[]],["minecraft:black_terracotta",[]]]},{"g":"G22.7","n":"full.none.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:black_wool",[]],["minecraft:black_concrete",[]],["minecraft:black_concrete_powder",[]],["minecraft:black_shulker_box",[]],["minecraft:end_stone",[]],["minecraft:end_bricks",[]],["minecraft:undyed_shulker_box",[]]]},{"g":"G23","n":"full.none.uniform.opaque.ghost+door+trap+glass.friction","b":[["minecraft:packed_ice",[]],["minecraft:blue_ice",[]]]},{"g":"G24","n":"full.none.uniform.opaque.ghost+door+trap+glass.glazed_uv_rotation","b":[["minecraft:white_glazed_terracotta",[]],["minecraft:cyan_glazed_terracotta",[]],["minecraft:light_blue_glazed_terracotta",[]],["minecraft:yellow_glazed_terracotta",[]],["minecraft:green_glazed_terracotta",[]],["minecraft:brown_glazed_terracotta",[]],["minecraft:red_glazed_terracotta",[]],["minecraft:lime_glazed_terracotta",[]],["minecraft:orange_glazed_terracotta",[]],["minecraft:magenta_glazed_terracotta",[]],["minecraft:pink_glazed_terracotta",[]],["minecraft:silver_glazed_terracotta",[]],["minecraft:gray_glazed_terracotta",[]],["minecraft:blue_glazed_terracotta",[]],["minecraft:purple_glazed_terracotta",[]],["minecraft:black_glazed_terracotta",[]]]},{"g":"G25","n":"full.none.uniform.opaque.ghost+door+trap+glass.light15","b":[["minecraft:shroomlight",[]],["minecraft:sea_lantern",[]]]},{"g":"G26","n":"full.none.uniform+iso.opaque.ghost+door+trap+glass","b":[["minecraft:snow",[]],["minecraft:clay",[]],["minecraft:coarse_dirt",[]],["minecraft:sponge",[]],["minecraft:dirt",[]],["minecraft:dirt_with_roots",[]],["minecraft:red_sand",[]],["minecraft:wet_sponge",[]],["minecraft:netherrack",[]],["minecraft:obsidian",[]],["minecraft:sand",[]],["minecraft:sculk",[]],["minecraft:hardened_clay",[]]]},{"g":"G27","n":"full.none.uniform+iso.opaque.ghost+door+trap+glass.light10","b":[["minecraft:crying_obsidian",[]]]},{"g":"G28","n":"full.none.uniform+iso.opaque.ghost+door+trap+glass.light15","b":[["minecraft:glowstone",[]]]},{"g":"G29","n":"full.none.uniform+iso.opaque.ghost+door+trap+glass.light3","b":[["minecraft:magma",[]]]},{"g":"G30","n":"full.orientation12.faced:multi.opaque.ghost+door+trap+glass","b":[["minecraft:crafter",[["orientation",["east_up","up_east","up_west","west_up","north_up","south_up","up_north","up_south","down_east","down_west","down_north","down_south"]]]]]},{"g":"G31.1","n":"full.pillar.side+end.opaque.ghost+door+trap+glass","b":[["minecraft:acacia_log",[["pillar_axis",["x","y","z"]]]],["minecraft:crimson_stem",[["pillar_axis",["x","y","z"]]]],["minecraft:basalt",[["pillar_axis",["x","y","z"]]]],["minecraft:bamboo_block",[["pillar_axis",["x","y","z"]]]],["minecraft:birch_log",[["pillar_axis",["x","y","z"]]]],["minecraft:pale_oak_log",[["pillar_axis",["x","y","z"]]]],["minecraft:cherry_log",[["pillar_axis",["x","y","z"]]]],["minecraft:dark_oak_log",[["pillar_axis",["x","y","z"]]]],["minecraft:poplar_log",[["pillar_axis",["x","y","z"]]]],["minecraft:jungle_log",[["pillar_axis",["x","y","z"]]]],["minecraft:muddy_mangrove_roots",[["pillar_axis",["x","y","z"]]]],["minecraft:oak_log",[["pillar_axis",["x","y","z"]]]],["minecraft:spruce_log",[["pillar_axis",["x","y","z"]]]]]},{"g":"G31.2","n":"full.pillar.side+end.opaque.ghost+door+trap+glass","b":[["minecraft:warped_stem",[["pillar_axis",["x","y","z"]]]],["minecraft:quartz_pillar",[["pillar_axis",["x","y","z"]]]],["minecraft:quartz_block",[["pillar_axis",["x","y","z"]]]],["minecraft:bone_block",[["pillar_axis",["x","y","z"]]]],["minecraft:mangrove_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_crimson_stem",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_warped_stem",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_mangrove_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_acacia_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_birch_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_pale_oak_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_dark_oak_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_poplar_log",[["pillar_axis",["x","y","z"]]]]]},{"g":"G31.3","n":"full.pillar.side+end.opaque.ghost+door+trap+glass","b":[["minecraft:stripped_jungle_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_cherry_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_oak_log",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_spruce_log",[["pillar_axis",["x","y","z"]]]],["minecraft:polished_basalt",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_bamboo_block",[["pillar_axis",["x","y","z"]]]],["minecraft:purpur_pillar",[["pillar_axis",["x","y","z"]]]],["minecraft:chiseled_quartz_block",[["pillar_axis",["x","y","z"]]]],["minecraft:creaking_heart",[["pillar_axis",["x","y","z"]]]],["minecraft:hay_block",[["pillar_axis",["x","y","z"]]]]]},{"g":"G32","n":"full.pillar.side+end.opaque.ghost+door+trap+glass.light15","b":[["minecraft:verdant_froglight",[["pillar_axis",["x","y","z"]]]],["minecraft:ochre_froglight",[["pillar_axis",["x","y","z"]]]],["minecraft:pearlescent_froglight",[["pillar_axis",["x","y","z"]]]]]},{"g":"G33","n":"full.pillar.side+end+iso.opaque.ghost+door+trap+glass","b":[["minecraft:deepslate",[["pillar_axis",["x","y","z"]]]],["minecraft:infested_deepslate",[["pillar_axis",["x","y","z"]]]]]},{"g":"G34.1","n":"full.pillar.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:crimson_hyphae",[["pillar_axis",["x","y","z"]]]],["minecraft:smooth_quartz",[["pillar_axis",["x","y","z"]]]],["minecraft:acacia_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:birch_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:pale_oak_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:cherry_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:oak_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:spruce_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:dark_oak_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:poplar_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:jungle_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:warped_hyphae",[["pillar_axis",["x","y","z"]]]],["minecraft:mangrove_wood",[["pillar_axis",["x","y","z"]]]]]},{"g":"G34.2","n":"full.pillar.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:stripped_mangrove_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_acacia_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_birch_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_pale_oak_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_cherry_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_oak_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_spruce_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_dark_oak_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_poplar_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_jungle_wood",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_crimson_hyphae",[["pillar_axis",["x","y","z"]]]],["minecraft:stripped_warped_hyphae",[["pillar_axis",["x","y","z"]]]],["minecraft:purpur_block",[["pillar_axis",["x","y","z"]]]]]},{"g":"G35","n":"scaffold.none.side+top+bottom.alpha_test_single_sided.ghost","b":[["minecraft:scaffolding",[]]]},{"g":"G36.1","n":"shelf.cardinal_shelf.uniform.alpha_test_single_sided.ghost+door","b":[["minecraft:crimson_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:bamboo_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:cherry_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:spruce_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:warped_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:mangrove_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:acacia_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:birch_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:oak_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:pale_oak_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]]]},{"g":"G36.2","n":"shelf.cardinal_shelf.uniform.alpha_test_single_sided.ghost+door","b":[["minecraft:dark_oak_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:poplar_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]],["minecraft:jungle_shelf",[["minecraft:cardinal_direction",["north","east","south","west"]]]]]},{"g":"G37","n":"slab.slab.side+end.opaque.ghost+door+trap+glass","b":[["minecraft:quartz_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G38","n":"slab.slab.side+end+iso.opaque.ghost+door+trap+glass","b":[["minecraft:smooth_red_sandstone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:smooth_sandstone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cut_red_sandstone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cut_sandstone_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G39","n":"slab.slab.side+top+bottom.opaque.ghost+door+trap+glass","b":[["minecraft:smooth_stone_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G40","n":"slab.slab.side+top+bottom+iso.opaque.ghost+door+trap+glass","b":[["minecraft:red_sandstone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:sandstone_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G41.1","n":"slab.slab.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:crimson_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:bamboo_mosaic_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:bamboo_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:white_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cyan_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cherry_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:waxed_oxidized_cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:waxed_weathered_cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:waxed_cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:waxed_exposed_cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:light_blue_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:petrified_oak_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:spruce_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:yellow_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:green_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:warped_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cinnabar_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_blackstone_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:brown_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G41.2","n":"slab.slab.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:red_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:lime_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:mangrove_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:nether_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:oxidized_cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:orange_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:acacia_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:andesite_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:white_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:birch_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cyan_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:pale_oak_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cobblestone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:smooth_quartz_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:mud_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:light_blue_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:granite_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:diorite_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cobbled_deepslate_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:oak_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G41.3","n":"slab.slab.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:yellow_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:mossy_cobblestone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:mossy_stone_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:green_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:stone_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:normal_stone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cinnabar_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:deepslate_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:brown_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:red_nether_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:red_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:lime_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:orange_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:deepslate_tile_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_andesite_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_granite_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_diorite_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_tuff_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_blackstone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_cinnabar_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G41.4","n":"slab.slab.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:polished_sulfur_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:prismarine_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:magenta_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:pink_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:light_gray_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:sulfur_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:gray_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:blue_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:resin_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:dark_oak_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:dark_prismarine_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:poplar_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:jungle_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:tuff_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:purple_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:black_wool_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:end_stone_brick_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:polished_deepslate_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:weathered_cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:prismarine_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G41.5","n":"slab.slab.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:magenta_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:purpur_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:pink_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:light_gray_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:gray_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:sulfur_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:blue_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:exposed_cut_copper_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:tuff_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:purple_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:blackstone_slab",[["minecraft:vertical_half",["bottom","top"]]]],["minecraft:black_concrete_slab",[["minecraft:vertical_half",["bottom","top"]]]]]},{"g":"G42","n":"stairs.stairs.side+end.opaque.ghost+door+trap+glass","b":[["minecraft:quartz_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G43","n":"stairs.stairs.side+end+iso.opaque.ghost+door+trap+glass","b":[["minecraft:smooth_red_sandstone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:smooth_sandstone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G44","n":"stairs.stairs.side+top+bottom+iso.opaque.ghost+door+trap+glass","b":[["minecraft:sandstone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:red_sandstone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.1","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:acacia_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:andesite_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:crimson_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:bamboo_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:white_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.2","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:birch_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:cyan_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:stone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:cherry_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:waxed_oxidized_cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.3","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:waxed_cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:waxed_exposed_cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:waxed_weathered_cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:light_blue_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:granite_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.4","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:diorite_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:oak_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:spruce_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:yellow_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:mossy_cobblestone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.5","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:green_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:warped_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:normal_stone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:cinnabar_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.6","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:brown_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:red_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:lime_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:mangrove_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:oxidized_cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.7","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:orange_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:exposed_cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:prismarine_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:magenta_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.8","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:purpur_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:pink_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:mud_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:light_gray_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:sulfur_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.9","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:gray_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:blue_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:weathered_cut_copper_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:bamboo_mosaic_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:white_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.10","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:cyan_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:pale_oak_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:smooth_quartz_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:deepslate_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:deepslate_tile_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.11","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:light_blue_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:yellow_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:mossy_stone_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:green_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:stone_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.12","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:cinnabar_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:cobbled_deepslate_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:brown_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:red_nether_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:red_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.13","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:lime_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:nether_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:orange_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:polished_blackstone_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:polished_andesite_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.14","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:polished_deepslate_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:polished_granite_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:polished_diorite_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:polished_tuff_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:polished_blackstone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.15","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:polished_cinnabar_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:polished_sulfur_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:prismarine_bricks_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:magenta_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:pink_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.16","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:light_gray_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:sulfur_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:gray_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:blue_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:resin_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.17","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:poplar_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:jungle_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:tuff_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:dark_oak_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:dark_prismarine_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.18","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:purple_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:black_wool_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:end_brick_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:tuff_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:purple_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]},{"g":"G45.19","n":"stairs.stairs.uniform.opaque.ghost+door+trap+glass","b":[["minecraft:blackstone_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]],["minecraft:black_concrete_stairs",[["weirdo_direction",[0,1,2,3]],["upside_down_bit",[false,true]]]]]}];

// ====================================================================================================================
// Test wall:  /scriptevent gg:wall <group | G22 | text | all | list | info | stop>
// One SLICE per vanilla block state, slices go eastward (every 2nd cell). Inside a slice (x = const), bottom to top,
// every layer is separated by one air cell, and the layers with several states run AWAY from the player (z, every 2nd cell):
//   y0      the original vanilla block (one state, at z0)
//   y0+2..3 decoy door, ALL placements: 8 (4 walls x closed / open); a shelf: the 2 variants whose panel is on the back x closed / open
//   y0+5    ghost block (1 state)
//   y0+7    decoy trapdoor, ALL 6 states: closed bottom, closed top, open to N / E / S / W
//   y0+9    decoy glass, ALL 12 states: face 0..5 x mode 0..1 (the glass kind cycles over the 18 kinds from slice to slice)
// ====================================================================================================================
const BP_VERSION = "2.9.2 EXPERIMENTAL";
const WALL_PITCH = 2;
const WALL_VPITCH = 2;
const WALL_SPAN = 24;     // z cells used by one slice (12 glass states, every 2nd cell)
const WALL_TOP = 10;      // highest layer above y0
const WALL_SEGMENT = 30;
const WALL_COLS_PER_TICK = 4;
const WALL_FALLING = /(^|_)(sand|gravel|concrete_powder|anvil)$|dragon_egg|suspicious_/;
let wallJob = null;

function wallSay(player, text) {
  safe(() => player.sendMessage(text));
  console.warn(`[gg:wall] ${typeof text === "string" ? text : JSON.stringify(text)}`);
}
const wallText = (key, args = []) => ({ rawtext: [{ translate: key, with: args.map(String) }] });

function wallVersionMessage() {
  return {
    rawtext: [
      { text: "§e[Gloamguise]§r BP v" + BP_VERSION + " | RP: " },
      { translate: "gg.rp.version" },
      { translate: "gg.wall.version_hint" },
    ],
  };
}

function wallVariants(dims) {
  let combos = [{}];
  for (const [name, vals] of dims) {
    const next = [];
    for (const c of combos) for (const v of vals) next.push({ ...c, [name]: v });
    combos = next;
  }
  return combos;
}

function wallSelect(query) {
  const q = String(query || "").trim().toLowerCase();
  if (!q || q === "all") return WALL_GROUPS;
  const g = q.toUpperCase();
  const byId = WALL_GROUPS.filter((p) => p.g === g || p.g.startsWith(g + "."));
  if (byId.length) return byId;
  return WALL_GROUPS.filter((p) => p.n.toLowerCase().includes(q) || p.b.some((b) => b[0].includes(q)));
}

function wallColumns(parts) {
  const cols = [];
  for (const p of parts)
    for (const [typeId, dims] of p.b)
      for (const states of wallVariants(dims)) cols.push({ g: p.g, typeId, states });
  return cols;
}

const WALL_TRAPS = [
  { open: 0, half: "bottom", leaf: "north" }, { open: 0, half: "top", leaf: "north" },
  { open: 1, half: "bottom", leaf: "north" }, { open: 1, half: "bottom", leaf: "east" },
  { open: 1, half: "bottom", leaf: "south" }, { open: 1, half: "bottom", leaf: "west" },
];

function wallDoorList(info) {
  if (info && info.skin && skinKind(info.skin) === "shelf") {
    const back = shelfBackOfAxis(info.axis);
    const cand = [0, 1, 2, 3, 4, 5, 6, 7].filter((i) => shapeOf(i).panel === back);
    const out = [];
    for (const v of cand) for (const open of [0, 1]) out.push({ v, open });
    if (out.length) return out;
  }
  return [0, 1, 2, 3, 4, 5, 6, 7].map((v) => ({ v, open: v & 1 }));
}

function wallPlaceColumn(dim, x, y0, z0, dz, col, k, fails) {
  const at = (dy, j = 0) => dim.getBlock({ x, y: y0 + dy, z: z0 + dz * WALL_VPITCH * j });
  const fail = (what, e) => fails.push(`${col.typeId} ${JSON.stringify(col.states)} ${what}: ${String(e).slice(0, 80)}`);

  // original block
  const b0 = at(0);
  if (!b0) { fail("unloaded", ""); return; }
  try {
    b0.setType(col.typeId);
    let perm = b0.permutation;
    for (const [name, val] of Object.entries(col.states)) {
      try { perm = perm.withState(name, val); } catch (e) { fail(`state ${name}=${val}`, e); }
    }
    b0.setPermutation(perm);
  } catch (e) { fail("original", e); return; }
  if (WALL_FALLING.test(col.typeId)) safe(() => at(-1).setType("minecraft:barrier"));

  const orig = at(0);
  const info = safe(() => describeBlock(orig), null);

  // decoy doors (all placements)
  wallDoorList(info).forEach((d, j) => {
    try {
      camoCtx = { kind: "door", panel: shapeOf(d.v).panel };
      const camo = camoOfBlock(orig);
      camoCtx = null;
      const lo = at(2, j);
      lo.setType(DOOR_IDS[0]);
      let perm = lo.permutation.withState(STATE_VARIANT, d.v).withState(STATE_OPEN, d.open).withState(STATE_LOCK, 0);
      if (camo) perm = withCamoSkin(perm, camo);
      lo.setPermutation(perm);
      at(3, j).setPermutation(perm);
    } catch (e) { camoCtx = null; fail(`door ${j}`, e); }
  });

  // ghost
  try {
    const gh = at(5);
    gh.setType(SUPER_BLOCK_ID);
    if (info && info.skin) gh.setPermutation(skinPermOf(gh, gh.permutation, info));
  } catch (e) { fail("ghost", e); }

  // decoy trapdoors (all 6 states)
  WALL_TRAPS.forEach((st, j) => {
    try {
      const t = at(7, j);
      t.setType(TRAPDOOR_IDS[0]);
      let perm = t.permutation
        .withState(STATE_OPEN, st.open)
        .withState("minecraft:vertical_half", st.half)
        .withState(STATE_CARDINAL, st.leaf)
        .withState(STATE_LOCK, 0);
      camoCtx = { kind: "trapdoor" };
      const camo = camoOfBlock(orig);
      camoCtx = null;
      if (camo) perm = withCamoSkin(perm, camo);
      t.setPermutation(perm);
    } catch (e) { camoCtx = null; fail(`trapdoor ${j}`, e); }
  });

  // decoy glass (all 12 states, one kind per slice)
  for (let j = 0; j < 12; j++) {
    try {
      const g = at(9, j);
      g.setType(GLASS_BLOCK_IDS[k % GLASS_BLOCK_IDS.length]);
      let perm = g.permutation;
      if (info && glassSkinOk(info.skin)) perm = glassPermOf(g, perm, info, null) ?? perm;
      perm = perm.withState("gg:face", j % 6).withState("gg:mode", Math.floor(j / 6));
      g.setPermutation(perm);
    } catch (e) { fail(`glass ${j}`, e); }
  }
}

function wallFinish(job, text) {
  if (job.handle !== undefined) system.clearRun(job.handle);
  if (job.areaOn) safe(() => job.dim.runCommand(`tickingarea remove ${job.area}`));
  job.areaOn = false;
  if (wallJob === job) wallJob = null;
  wallSay(job.player, text);
}

function wallStep(job) {
  try {
    if (!safe(() => job.player.isValid, true)) { wallFinish(job, wallText("gg.wall.player_left")); return; }
    const n = job.cols.length;
    if (job.phase === "area") {
      if (job.i >= n) {
        const f = job.fails;
        wallFinish(job, wallText("gg.wall.finished", [n, f.length, job.x0, job.y0, job.z0, WALL_PITCH]));
        if (f.length) wallSay(job.player, wallText("gg.wall.first_errors", [f.slice(0, 6).join("\n")]));
        safe(() => job.player.sendMessage(wallVersionMessage()));
        return;
      }
      job.end = Math.min(n, job.i + WALL_SEGMENT);
      const xa = job.x0 + job.i * WALL_PITCH, xb = job.x0 + (job.end - 1) * WALL_PITCH;
      job.xa = xa; job.xb = xb;
      safe(() => job.dim.runCommand(`tickingarea remove ${job.area}`));
      const r = safe(() => job.dim.runCommand(`tickingarea add ${xa} ${job.y0 - 1} ${job.zlo} ${xb} ${job.y0 + WALL_TOP} ${job.zhi} ${job.area} true`));
      job.areaOn = r !== undefined;
      job.waited = 0;
      job.phase = "wait";
      return;
    }
    if (job.phase === "wait") {
      job.waited += 2;
      const a = safe(() => job.dim.getBlock({ x: job.xa, y: job.y0, z: job.z0 }));
      const b = safe(() => job.dim.getBlock({ x: job.xb, y: job.y0, z: job.z0 }));
      if ((a && b) || job.waited > 160) job.phase = "clear";
      return;
    }
    if (job.phase === "clear") {
      safe(() => job.dim.runCommand(`fill ${job.xa} ${job.y0 - 1} ${job.zlo} ${job.xb} ${job.y0 + WALL_TOP} ${job.zhi} air`));
      job.phase = "place";
      return;
    }
    if (job.phase === "place") {
      for (let c = 0; c < WALL_COLS_PER_TICK && job.i < job.end; c++, job.i++) {
        wallPlaceColumn(job.dim, job.x0 + job.i * WALL_PITCH, job.y0, job.z0, job.dz, job.cols[job.i], job.i, job.fails);
      }
      if (job.i >= job.end) {
        safe(() => job.dim.runCommand(`tickingarea remove ${job.area}`));
        job.areaOn = false;
        wallSay(job.player, wallText("gg.wall.progress", [job.i, n, job.cols[job.i - 1].g]));
        job.phase = "area";
      }
    }
  } catch (e) {
    wallFinish(job, wallText("gg.wall.error", [e]));
  }
}

function wallInfo(player) {
  const hit = safe(() => player.getBlockFromViewDirection({ maxDistance: 16 }));
  const b = hit && hit.block;
  if (!b) { wallSay(player, wallText("gg.wall.look_at_block")); return; }
  const info = safe(() => describeBlock(b), null);
  const states = safe(() => JSON.stringify(b.permutation.getAllStates()), "{}");
  const parts = [`${b.typeId} ${states}`];
  if (info) {
    parts.push(`skin=${info.skin} axis=${info.axis} kind=${skinKind(info.skin)}`);
    for (const ctx of [{ kind: "trapdoor" }, ...DIRS.map((d) => ({ kind: "door", panel: d }))]) {
      camoCtx = ctx;
      const c = camoOfBlock(b);
      camoCtx = null;
      parts.push(`${ctx.kind}${ctx.panel ? ":" + ctx.panel : ""}=${c}`);
    }
    parts.push(`glass=${glassSkinOk(info.skin) ? "ok" : "no"}`);
  } else parts.push("camo=none");
  wallSay(player, parts.join(" | "));
}

on(system.afterEvents.scriptEventReceive, (ev) => {
  if (ev.id !== "gg:wall") return;
  let player = ev.sourceEntity;
  if (!player || typeof player.sendMessage !== "function") player = world.getAllPlayers()[0];
  if (!player) return;
  const arg = String(ev.message ?? "").trim();
  const low = arg.toLowerCase();
  safe(() => player.sendMessage(wallVersionMessage()));
  if (low === "stop") {
    if (wallJob) wallFinish(wallJob, wallText("gg.wall.stopped"));
    else wallSay(player, wallText("gg.wall.not_running"));
    return;
  }
  if (low === "info") { wallInfo(player); return; }
  if (low === "list" || low === "help" || low === "?") {
    wallSay(player, wallText("gg.wall.help"));
    const lines = [];
    let last = "";
    for (const p of WALL_GROUPS) {
      const cols = p.b.reduce((a, b) => a + wallVariants(b[1]).length, 0);
      lines.push(`${p.g} [${cols}] ${p.n}`);
      last = p.g;
    }
    for (let i = 0; i < lines.length; i += 12) wallSay(player, lines.slice(i, i + 12).join("\n"));
    wallSay(player, wallText("gg.wall.groups", [WALL_GROUPS.length,last]));
    return;
  }
  if (wallJob) { wallSay(player, wallText("gg.wall.busy")); return; }
  const parts = wallSelect(arg);
  if (!parts.length) { wallSay(player, wallText("gg.wall.not_found", [arg])); return; }
  const cols = wallColumns(parts);
  const L = player.location;
  const vd = safe(() => player.getViewDirection(), { x: 0, z: 1 });
  const job = {
    player, dim: player.dimension, cols, i: 0, end: 0, fails: [], phase: "area",
    x0: Math.floor(L.x), y0: Math.floor(L.y) + 1, z0: Math.floor(L.z) + (vd.z < 0 ? -4 : 4), dz: vd.z < 0 ? -1 : 1,
    area: "gg_wall_tmp", areaOn: false, waited: 0,
  };
  job.zlo = Math.min(job.z0, job.z0 + job.dz * (WALL_SPAN - 1));
  job.zhi = Math.max(job.z0, job.z0 + job.dz * (WALL_SPAN - 1));
  wallJob = job;
  wallSay(player, wallText("gg.wall.building", [parts.length,cols.length,Math.ceil(cols.length / WALL_SEGMENT),job.x0,job.z0,job.z0 + job.dz * (WALL_SPAN - 1),job.y0]));
  job.handle = system.runInterval(() => wallStep(job), 2);
}, "system.afterEvents.scriptEventReceive(wall)");
