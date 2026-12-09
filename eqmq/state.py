"""State mirror: applies Snapshot/StateDelta frames to an internal model.

Scripts only ever see the frozen TLO objects it hands out.
"""
from __future__ import annotations

from .proto import headless_pb2 as pb
import math

from .tlo import BookSpell, BotGear, Item, Me, Spawn, Zone, spawn_type


class StateMirror:
    def __init__(self) -> None:
        self.me: pb.Self | None = None
        self.zone: pb.ZoneInfo | None = None
        self.spawns: dict[int, pb.Spawn] = {}
        self.book: list[BookSpell] = []
        self.inventory: list[Item] = []
        self.bot_gear: list[BotGear] = []
        # (the frozen Spawns are built once per change, not per call: building every spawn of the zone on each Spawns() was three
        # quarters of a 20-leader runner's CPU, profiled 21 Nov)
        self._ver = 0                                          # bumped by every frame applied
        self._built: dict[int, tuple[pb.Spawn, Spawn]] = {}    # spawn id: the message it was built from, and the Spawn
        self._all: tuple[int, list[Spawn]] = (-1, [])          # all_spawns() as of _ver
        # (and Me, and each search's answer, once per frame: a 36-leader runner was a whole core, 25 Nov, Me.from_pb and Spawns() a fifth
        # of it, asked many times between two frames)
        self._me: tuple[int, Me | None] = (-1, None)
        self.searches: tuple[int, dict] = (-1, {})            # Bot.Spawns(search)'s answers as of _ver
        self._frame_kept: tuple[int, dict] = (-1, {})         # per_frame(): Group, Raid, Zone as of _ver
        # (the spawns by Type, kept as frames come: a one-type search, Bots()' "bot", looks at those only, 5 Dec)
        self._kind: dict[int, str] = {}                        # spawn id: its Type
        self._by_kind: dict[str, dict[int, None]] = {}         # Type: its spawns' ids

    @property
    def ready(self) -> bool:
        return self.me is not None

    def apply(self, frame: pb.ServerFrame) -> list[tuple[str, int]]:
        """Apply a frame; returns what changed in it, for Bot's "state" handlers and wait_for (docs/runner-scaling.md §3): ("zone", 0) on a
        snapshot, ("hater_added" / "hater_removed", spawn id), ("spawn_added" / "spawn_removed", id), ("target", id), ("bots", 0),
        ("inventory", 0)."""
        self._ver += 1
        kind = frame.WhichOneof("payload")
        haters_before = set(self.me.haters) if self.me is not None else set()
        target_before = self.me.target_id if self.me is not None else 0
        changes: list[tuple[str, int]] = []
        if kind == "snapshot":
            changes.append(("zone", 0))
            snap = frame.snapshot
            self.me = pb.Self()
            self.me.CopyFrom(snap.me)
            self.zone = pb.ZoneInfo()
            self.zone.CopyFrom(snap.zone)
            self.spawns = {s.id: s for s in snap.spawns}
            self._kind, self._by_kind = {}, {}
            for s in snap.spawns:
                self._index(s)
            self._set_book(snap.book)
            self._set_inventory(snap.inventory)
            self.bot_gear = [BotGear.from_pb(b) for b in snap.bots.bots]
        elif kind == "delta":
            delta = frame.delta
            if self.me is None:
                return  # deltas before a snapshot can't be applied
            # (the delta's own message, not a copy into the old one: CopyFrom into a long-lived upb message allocates in its arena, which
            # never frees until the message itself goes, so every delta's me (its buffs, group, raid) stayed until the next zone change:
            # the runners grew 0.5-1 GB an hour, eq1's cell C killed by the kernel at 4.6 GB, 9 Dec. Each frame is a fresh message.)
            self.me = delta.me
            for s in delta.spawns_changed:
                if s.id not in self.spawns:
                    changes.append(("spawn_added", s.id))
                self.spawns[s.id] = s
                self._index(s)
            for spawn_id in delta.spawns_removed:
                self._unindex(spawn_id)
                if self.spawns.pop(spawn_id, None) is not None:
                    changes.append(("spawn_removed", spawn_id))
            if delta.HasField("book"):
                self._set_book(delta.book)
            if delta.HasField("inventory"):
                self._set_inventory(delta.inventory)
                changes.append(("inventory", 0))
            if delta.HasField("bots"):
                self.bot_gear = [BotGear.from_pb(b) for b in delta.bots.bots]
                changes.append(("bots", 0))
        if self.me is not None:
            now = set(self.me.haters)
            changes += [("hater_added", i) for i in now - haters_before] + [("hater_removed", i) for i in haters_before - now]
            if self.me.target_id != target_before:
                changes.append(("target", self.me.target_id))
        return changes

    def _index(self, s: pb.Spawn) -> None:
        k = spawn_type(s)
        was = self._kind.get(s.id)
        if was != k:
            if was is not None:
                self._by_kind[was].pop(s.id, None)
            self._kind[s.id] = k
            self._by_kind.setdefault(k, {})[s.id] = None

    def _unindex(self, spawn_id: int) -> None:
        was = self._kind.pop(spawn_id, None)
        if was is not None:
            self._by_kind[was].pop(spawn_id, None)

    def _set_book(self, book: pb.SpellBook) -> None:
        self.book = [BookSpell(s.spell_id, s.name, s.level, s.slot) for s in book.spells]

    def _set_inventory(self, inventory: pb.Inventory) -> None:
        self.inventory = [Item.from_pb(i) for i in inventory.items]  # carried and banked

    # ---- frozen views ----

    def me_tlo(self) -> Me | None:
        if self._me[0] == self._ver:
            return self._me[1]
        m = Me.from_pb(self.me) if self.me else None
        self._me = (self._ver, m)
        return m

    def searched(self) -> dict:
        """The searches' answers kept for this frame (Bot.Spawns): emptied when a frame is applied."""
        if self.searches[0] != self._ver:
            self.searches = (self._ver, {})
        return self.searches[1]

    def zone_tlo(self) -> Zone | None:
        return self.per_frame("zone", lambda: Zone.from_pb(self.zone) if self.zone else None)

    def per_frame(self, what: str, build):
        """build()'s answer kept until the next frame (Group, Raid, Zone: asked many times between two frames)."""
        if self._frame_kept[0] != self._ver:
            self._frame_kept = (self._ver, {})
        kept = self._frame_kept[1]
        if what not in kept:
            kept[what] = build()
        return kept[what]

    def spawn_tlo(self, spawn_id: int) -> Spawn | None:
        s = self.spawns.get(spawn_id) if spawn_id else None  # nothing real has id 0
        if s is None or self.me is None:
            return None
        return self._tlo(s, self.me.x, self.me.y, self.me.z)

    def _tlo(self, s: pb.Spawn, mx: float, my: float, mz: float) -> Spawn:
        """The frozen Spawn of this message: the one built before when the message is the same, moved to where we are now."""
        b = self._built.get(s.id)
        if b is None or b[0] is not s:
            t = Spawn.from_pb(s, mx, my, mz)
            self._built[s.id] = (s, t)
            return t
        t = b[1]
        if t._me_x != mx or t._me_y != my or t._me_z != mz:
            # (only where we stand changed: a copy with it, not a rebuild from the message)
            t = object.__new__(Spawn)
            d = t.__dict__
            d.update(b[1].__dict__)
            d["_me_x"], d["_me_y"], d["_me_z"] = mx, my, mz
            self._built[s.id] = (s, t)
        return t

    def all_spawns(self) -> list[Spawn]:
        if self.me is None:
            return []
        if self._all[0] == self._ver:
            return list(self._all[1])
        mx, my, mz = self.me.x, self.me.y, self.me.z
        out = [self._tlo(s, mx, my, mz) for i, s in self.spawns.items() if i and s.id]
        if len(self._built) > len(self.spawns) + 64:   # (gone spawns' entries dropped now and then)
            self._built = {i: b for i, b in self._built.items() if self.spawns.get(i) is b[0]}
        self._all = (self._ver, out)
        return list(out)

    def search(self, q) -> list[Spawn]:
        """The spawns a SpawnSearch matches, nearest first. The search's tests are made on the messages, and only the spawns that pass are
        built (5 Dec: Bots(), a "bot" search, built every spawn of the zone each frame to keep five; a fifth of a runner's CPU)."""
        me = self.me
        if me is None:
            return []
        if not (q.types or q.spawn_id is not None or q.headless or q.radius is not None or q.zradius is not None
                or q.level_min is not None or q.name or q.owner_id is not None):
            return sorted(self.all_spawns(), key=lambda s: s.Distance)
        mx, my, mz = me.x, me.y, me.z
        types, sid, r, zr, name = q.types, q.spawn_id, q.radius, q.zradius, q.name
        lmin, lmax = q.level_min, q.level_max
        if sid is not None:
            s = self.spawns.get(sid)
            cands = [(sid, s)] if s is not None else []
        elif len(types) == 1:
            spawns = self.spawns
            cands = [(i, spawns[i]) for i in self._by_kind.get(next(iter(types)), ()) if i in spawns]
        else:
            cands = self.spawns.items()
        built, hit = self._built, []
        hypot = math.hypot
        for i, s in cands:
            if not i or not s.id:
                continue
            # (tested on the Spawn built from this message before, whatever place it was built for: a protobuf field costs as much to read
            # as the copy saved; only the matches are moved to where we are now)
            b = built.get(i)
            if b is None or b[0] is not s:
                t = Spawn.from_pb(s, mx, my, mz)
                built[i] = b = (s, t)
            t = b[1]
            if types and t.Type not in types:
                continue
            if q.headless and not t.Headless:
                continue
            if q.owner_id is not None and t.OwnerID != q.owner_id:
                continue
            d = hypot(t.X - mx, t.Y - my)
            if r is not None and d > r:
                continue
            if zr is not None and abs(t.Z - mz) > zr:
                continue
            if lmin is not None and not (lmin <= t.Level <= lmax):
                continue
            if name and name not in t.Name.lower():
                continue
            hit.append((d, s))
        hit.sort(key=lambda h: h[0])
        return [self._tlo(s, mx, my, mz) for _, s in hit]
