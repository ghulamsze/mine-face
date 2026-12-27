// Default database seeded from the current desktop MineFace database (database/players.json & attendance.json).

export const DEFAULT_PLAYERS = Object.freeze([
  {
    player_id: "P0001",
    name: "ghulam",
    nim: "2112",
    created_at: "2026-12-27T13:46:40.506404",
    descriptors: [],
  },
  {
    player_id: "P0002",
    name: "alika",
    nim: "60900125056",
    created_at: "2026-09-24T14:19:27.887384",
    descriptors: [],
  },
  {
    player_id: "P0003",
    name: "thoriq",
    nim: "60900125059",
    created_at: "2026-09-28T09:23:54.259538",
    descriptors: [],
  },
  {
    player_id: "P0004",
    name: "mustafa",
    nim: "60900125058",
    created_at: "2026-09-28T09:24:31.957626",
    descriptors: [],
  },
  {
    player_id: "P0005",
    name: "ratu",
    nim: "609000125075",
    created_at: "2026-09-28T09:42:32.306141",
    descriptors: [],
  },
]);

export const DEFAULT_ATTENDANCE = Object.freeze({
  "2026-12-15": {
    sel_akbis_kuliah: {
      P0001: { status: "ABSENT", time: "", late_minutes: 0, source: "manual", note: "" },
      P0002: { status: "ABSENT", time: "", late_minutes: 0, source: "manual", note: "" },
    },
  },
  "2026-12-27": {
    umum: {
      P0001: { status: "ABSENT", time: "", late_minutes: 0, source: "manual", note: "" },
      P0002: { status: "ABSENT", time: "", late_minutes: 0, source: "manual", note: "" },
      P0003: { status: "ABSENT", time: "", late_minutes: 0, source: "manual", note: "" },
      P0004: { status: "ABSENT", time: "", late_minutes: 0, source: "manual", note: "" },
      P0005: { status: "ABSENT", time: "", late_minutes: 0, source: "manual", note: "" },
    },
  },
  "2026-12-28": {
    umum: {
      P0001: { status: "PRESENT", time: "00:00", late_minutes: 0, source: "cam", note: "" },
    },
  },
});
