// Stub of the bits of @minecraft/server that main.js touches at load time.
// The audit harness only needs describeBlock(), so every event signal is inert.
const inert = {
  subscribe: () => ({ unsubscribe() {} }),
  unsubscribe: () => {},
};

export const world = {
  beforeEvents: { playerInteractWithBlock: inert },
  afterEvents: { playerPlaceBlock: inert, playerBreakBlock: inert },
  getDimension: () => ({
    getBlock: () => undefined,
    setBlockType: () => false,
    spawnParticle: () => {},
    getBlockFromRay: () => undefined,
  }),
  sendMessage: () => {},
  getAllPlayers: () => [],
  setDynamicProperty: () => {},
  getDynamicProperty: () => undefined,
};

export const system = {
  currentTick: 0,
  run: () => 0,
  runInterval: () => 0,
  runTimeout: () => 0,
  runJob: () => 0,
  clearRun: () => {},
  afterEvents: { scriptEventReceive: inert },
  beforeEvents: { startup: inert },
};

export class ItemStack {
  constructor(typeId, amount) {
    this.typeId = typeId;
    this.amount = amount;
  }
  clone() {
    return new ItemStack(this.typeId, this.amount);
  }
}

export class BlockPermutation {
  constructor(states) {
    this._states = states || {};
  }
  getState(name) {
    return this._states[name];
  }
  withState(name, value) {
    return new BlockPermutation({ ...this._states, [name]: value });
  }
  static resolve() {
    return new BlockPermutation({});
  }
}

export const BlockTypes = { get: () => undefined };
export const BlockVolume = class {};
export const Direction = { Up: 'up', Down: 'down', North: 'north', South: 'south', East: 'east', West: 'west' };
export const EquipmentSlot = { Mainhand: 'Mainhand' };
export const GameMode = { survival: 'survival', creative: 'creative' };
export const Player = class {};
export const EntityComponentTypes = {};
export const CustomCommandStatus = { Success: 0 };
export const systemBeforeEvents = {};
