"""The Bot: one headless character, with MQ2-style TLOs, commands and #events."""
from __future__ import annotations

import asyncio
import re
import inspect
import logging
import math
from dataclasses import dataclass
from typing import Any, Callable

from .eqstr import EqStr
from .events import EventPattern, render_chat, render_message
from .network import PROTOCOL_VERSION, INetworkClient, ProtobufNetworkClient
from .plugin import MQPlugin, load_plugins
from .proto import headless_pb2 as pb
from .search import SpawnSearch
from .state import StateMirror
from .tlo import (BAG_SLOTS_BEGIN, BANK_BAGS_BEGIN, BANK_SLOTS, CON_COLORS, CURSOR_SLOT, FACTIONS, GENERAL_SLOTS, BookSpell, BotGear,
                  Group, Item, Me, Raid, Spawn, Zone, WORLD_CONTAINER, WORLD_SLOT)

SDK_VERSION = "eqmq/0.29"
COMMAND_TIMEOUT = 10.0
DESTROY_SEEN_TRIES = 8   # destroy(): looks at the cursor this many times, 0.25 s apart, for the item picked up before destroying it
CURSOR_BAG_BEGIN = 6010  # what a bag on the cursor holds: 6010 + index (the server's EQ::invbag::CURSOR_BAG_BEGIN)
log = logging.getLogger("eqmq")

# combat abilities (EQ skill numbers), for ability() and /doability
ABILITIES = {"backstab": 8, "bash": 10, "slam": 10, "dragon punch": 21, "tail rake": 21, "eagle strike": 23,
             "feign death": 25, "flying kick": 26, "hide": 29, "kick": 30, "round kick": 38, "sneak": 42,
             "tiger claw": 52, "intimidation": 71, "taunt": 73, "frenzy": 74, "forage": 27,
             "throwing": 51, "archery": 7, "pick pockets": 48, "pickpocket": 48}

# pet commands (EQEmu's PetCommand numbers), for pet() and /pet
PET_COMMANDS = {"health": 0, "leader": 1, "attack": 2, "qattack": 3, "follow": 4, "guard": 5, "sit": 6,
                "sit on": 7, "sit off": 8, "taunt": 12, "taunt on": 13, "taunt off": 14, "hold": 15,
                "hold on": 16, "hold off": 17, "ghold": 18, "spellhold": 21, "focus": 24, "feign": 27,
                "back off": 28, "get lost": 29, "guard me": 30, "regroup": 31}

_CHANNEL_COMMANDS = {
    "/say": pb.CHAT_SAY, "/s": pb.CHAT_SAY,
    "/g": pb.CHAT_GROUP, "/gsay": pb.CHAT_GROUP,
    "/gu": pb.CHAT_GUILD, "/guildsay": pb.CHAT_GUILD,
    "/ooc": pb.CHAT_OOC,
    "/shout": pb.CHAT_SHOUT,
    "/auction": pb.CHAT_AUCTION, "/auc": pb.CHAT_AUCTION,
    "/rsay": pb.CHAT_RAID,
}


# game text that means a cast failed (as rendered from eqstr_us.txt), and what to report
_CAST_FAILURES = (
    ("Your spell fizzles", "fizzled"),
    ("Your spell is interrupted", "interrupted"),
    ("Your casting has been interrupted", "interrupted"),
    ("Insufficient Mana", "not enough mana"),
    ("You must first select a target", "no target"),
    ("Your target is out of range", "out of range"),
    ("You cannot see your target", "can't see the target"),
    ("You can't cast spells while stunned", "stunned"),
)


class Refused(Exception):
    """The server refused the session (reason is the RefusedReason name)."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class NavNote:
    """Where a walk found the zone's navmesh wanting (MoveResult.Nav). Kind: "no_mesh_here" (none
    where we stood), "no_mesh_there" (none at the destination), "not_connected" (no way between:
    Closest is where it gets nearest), "stuck" (walked into something it says isn't there), or a gap
    the walk went round: "off_mesh", "straight_walk" (To: where it stepped or walked to); and doors it
    couldn't open: "locked", "door_wont_open".
    Points are (x, y, z)."""
    Kind: str
    At: tuple[float, float, float]
    To: tuple[float, float, float]
    Closest: tuple[float, float, float]


@dataclass(frozen=True)
class MoveResult:
    """How a /moveto ended: "ARRIVED", "STOPPED", "STUCK", "NO_PATH", "ZONE_LINE", "LOCKED" (a door
    on the way that it has no key for) or "REFUSED" (the server didn't take the command: Error says
    why, e.g. the rate limit, casting, or not being in a zone yet)."""
    Status: str
    X: float
    Y: float
    Z: float
    Error: str = ""
    Nav: tuple[NavNote, ...] = ()  # what the walk found wrong with the navmesh, if anything

    @property
    def Loc(self) -> str:
        return f"{self.Y:.2f}, {self.X:.2f}, {self.Z:.2f}"


@dataclass(frozen=True)
class PackItem:
    """Something one of your bots carries in its pack (Bot.pack_list): its slot there, the item, how many,
    and whether it's a bag (the bags hold the rest)."""
    Slot: int
    ID: int
    Count: int
    Name: str
    Bag: bool = False


@dataclass(frozen=True)
class ZoneChange:
    """A zone change: "LEAVING" (on the way), "ARRIVED" (in Zone, state is fresh) or "REFUSED"."""
    Status: str
    Zone: str      # short name
    ZoneID: int
    Detail: str = ""


@dataclass(frozen=True)
class Consider:
    """A /consider answer. Color is "green", "lightblue", "blue", "white", "yellow", "red" or "grey"."""
    SpawnID: int
    Color: str
    Faction: str
    PctHPs: int

    @property
    def Safe(self) -> bool:
        """An easy fight: green, light blue or blue."""
        return self.Color in ("green", "lightblue", "blue")


@dataclass(frozen=True)
class LootResult:
    CorpseID: int
    ok: bool
    Error: str = ""
    Items: tuple = ()     # what came off the corpse
    Platinum: int = 0
    Gold: int = 0
    Silver: int = 0
    Copper: int = 0
    Left: tuple = ()      # what's still on it (no room for it, or it wouldn't come)

    def __bool__(self) -> bool:
        return self.ok


@dataclass(frozen=True)
class Merchant:
    """An open merchant window: what it sells (Item.Slot is the merchant slot, Item.Price the cost).
    A parcel merchant also lists the parcels waiting for you."""
    NpcID: int
    Items: tuple = ()
    ParcelMerchant: bool = False
    Parcels: tuple = ()  # Parcel

    def Find(self, name: str) -> "Item | None":
        return next((i for i in self.Items if name.lower() in i.Name.lower()), None)


@dataclass(frozen=True)
class Parcel:
    """A parcel waiting for you at the parcel merchants (any of them). ItemID 99990 is coin
    (Quantity: copper)."""
    Slot: int
    ItemID: int
    Name: str
    Quantity: int
    From: str
    Note: str = ""
    Sent: int = 0  # unix time


@dataclass(frozen=True)
class Death:
    Killer: str
    CorpseID: int
    SpellID: int
    Damage: int


# EQ's language ids (Bot.chat's language; a SkillUp's SkillID is 100 + the id), as the client's /language list has them
LANGUAGES = {0: "Common Tongue", 1: "Barbarian", 2: "Erudian", 3: "Elvish", 4: "Dark Elvish", 5: "Dwarvish", 6: "Troll", 7: "Ogre",
             8: "Gnomish", 9: "Halfling", 10: "Thieves Cant", 11: "Old Erudian", 12: "Elder Elvish", 13: "Froglok", 14: "Goblin",
             15: "Gnoll", 16: "Combine Tongue", 17: "Elder Teir'Dal", 18: "Lizardman", 19: "Orcish", 20: "Faerie", 21: "Dragon",
             22: "Elder Dragon", 23: "Dark Speech", 24: "Vah Shir", 25: "Alaran", 26: "Hadal", 27: "Unknown"}


@dataclass(frozen=True)
class SkillUp:
    """A skill (or language: SkillID 100 and up) went up to Value."""
    SkillID: int
    Name: str
    Value: int

    @property
    def Line(self) -> str:
        """What the client prints for it."""
        return f"You have become better at {self.Name}! ({self.Value})"


@dataclass(frozen=True)
class PickPocket:
    """What a pick pockets came to (Bot.pickpocket): Result "item" (Item is its name, put in your first free bag slot by the server),
    "platinum", "gold", "silver" or "copper" (Coin of them, in your purse), or "nothing" (failed, or nothing to take; Error says why
    when the server said, or no answer came). Caught: the victim noticed ("Stop thief!") and has you on its hate list."""
    SpawnID: int
    Result: str
    Coin: int = 0
    Item: str = ""
    Skill: int = 0
    Caught: bool = False
    Error: str = ""

    def __bool__(self) -> bool:
        return self.Result != "nothing"


PICKPOCKET_RESULTS = {0: "nothing", 1: "platinum", 2: "gold", 3: "silver", 4: "copper", 5: "item"}


@dataclass(frozen=True)
class SpawnSeen:
    """One NPC a SpawnQuery found alive in its zone right now."""
    spawn_id: int
    npc_type_id: int
    name: str
    x: float
    y: float
    z: float
    hp_pct: int
    engaged: bool


@dataclass(frozen=True)
class GroundSpawnSeen:
    """Where the nearest ground spawn of an item that's up lies in your zone (Bot.locate_ground_spawn). picked: it was within reach,
    so the click picked it up (it's on the cursor now: put it away)."""
    item_id: int
    x: float
    y: float
    z: float
    distance: float
    picked: bool = False


_GROUND_AT = re.compile(r"at \((-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\), (-?[\d.]+) away")


def ground_spawn_seen(item_id: int, result: "CommandResult") -> GroundSpawnSeen | None:
    """A pick_up's answer read for where the item lies: the server's refusal names the nearest one up and how far it is; ok means it
    was picked (distance 0); None: none of it is up in the zone (or another refusal: something on the cursor)."""
    if result.ok:
        return GroundSpawnSeen(int(item_id), 0.0, 0.0, 0.0, 0.0, True)
    m = _GROUND_AT.search(result.error or "")
    if not m:
        return None
    x, y, z, d = (float(g) for g in m.groups())
    return GroundSpawnSeen(int(item_id), x, y, z, d)


@dataclass(frozen=True)
class SpawnQueryResult:
    """Bot.spawn_query's answer: whether the zone (instance 0) is up, and the matching NPCs alive in it."""
    zone_id: int
    zone_up: bool
    npcs: tuple = ()


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    error: str = ""
    spawns: SpawnQueryResult | None = None   # a spawn_query's answer

    def __bool__(self) -> bool:
        return self.ok



# Why an AA activation was refused: the server's reason word (AltActivateCommand), "unsupported" from a server without the command
AA_REASONS = ("no such ability", "not owned", "passive", "can't use", "charges", "recast", "casting", "target", "refused")


@dataclass(frozen=True)
class AaResult(CommandResult):
    """Bot.activate_aa's answer. ok, or why not: `reason` is one of AA_REASONS ("not owned", "recast", "target", ...), "unsupported" (a
    server without the command: AltActivateCommand is from 17 Dec 2026), or "" for another failure (not connected, no answer);
    `ready_in` is the seconds until the ability is ready again on a "recast" refusal."""
    reason: str = ""
    ready_in: float = 0.0

    @staticmethod
    def of(res: CommandResult) -> "AaResult":
        if res:
            return AaResult(True)
        err = res.error or ""
        reason = next((r for r in AA_REASONS if err.startswith(r + ":")), "")
        if not reason and err == "unknown command":
            reason = "unsupported"
        ready = 0.0
        if reason == "recast":
            m = re.search(r"ready in (\d+) s", err)
            ready = float(m.group(1)) if m else 0.0
        return AaResult(False, err, reason=reason, ready_in=ready)



def coin_payable(have: tuple[int, int, int, int], want: tuple[int, int, int, int]) -> bool:
    """Whether carried coin `have` (platinum, gold, silver, copper) pays `want` coin for coin, as the server's give
    makes it up: each coin from what's carried of it, a coin short of broken from the nearest bigger one first
    (1 platinum is 10 gold); smaller coins are never put together into a bigger one."""
    left = [max(0, int(h)) for h in have]
    want = [max(0, int(w)) for w in want]
    for j in range(4):
        short = max(0, want[j] - left[j])
        for k in range(j - 1, -1, -1):
            if not short:
                break
            ratio = 10 ** (j - k)
            n = min(left[k] - want[k], -(-short // ratio))
            if n > 0:
                left[k] -= n
                left[j] += n * ratio
                short = max(0, short - n * ratio)
        if short:
            return False
    return True


def _drop(waiting: list, fut) -> None:
    """Take a waiter off its list if it's still there: the answer that resolves it can come first and clear the list
    (ValueError: list.remove(x) in route_length and zone_plan, eq2, 9 Nov; the loot waiters' KeyError the same way)."""
    if fut in waiting:
        waiting.remove(fut)

def bot_verb(command: str) -> str:
    """The bot command's name: "attack" for "/bot ^attack byname Tank", "^attack ..." or "attack"."""
    words = command.split()
    if words and words[0].lower() == "/bot":
        words = words[1:]
    return words[0].lstrip("^").lower() if words else ""


TARGETID_MAX_ARGS = 10  # (the server's bot command parser reads ten arguments after the command; more are dropped)


def with_target(command: str, target_id: int) -> str:
    """`command` ("/bot ^cast heals byname Clr") with "targetid <id>" added: at the end, or right after the command's first argument
    when the end would be past the arguments the server reads (TARGETID_MAX_ARGS)."""
    words = command.split()
    lead = 1 if words and words[0].lower() == "/bot" else 0   # (words[lead] is the ^command)
    if len(words) - lead - 1 + 2 <= TARGETID_MAX_ARGS:
        return " ".join(words + ["targetid", str(int(target_id))])
    at = min(len(words), lead + 2)
    return " ".join(words[:at] + ["targetid", str(int(target_id))] + words[at:])


async def bot_order(bot, command: str, target, explicit: bool, settle: float = 0.2, after: float = 0.4,
                    back=True) -> "CommandResult":
    """A bot command that acts on `target` (a Spawn, an entity id, or None for the commander's own target, sent as it is), on any
    object with Bot's target/DoCommand/Me/attack. `explicit`: the server takes "targetid <id>" on this command (the Server fork's
    Bots:CommandExplicitTarget; every command with Bots:CommandExplicitTargetAll, else ^cast only): the order names it and the
    commander's target isn't touched, unless `back` names a spawn the commander should end on (targeted only if it isn't already).
    Otherwise the stock server's way, the bot acting on its owner's target: target it, wait `settle`, order, wait `after`, then
    `back`: True what was targeted before (auto-attack back on where targeting oneself turned it off), a spawn or id that one, False
    staying on `target`. `command` may start with "/bot " or not."""
    line = command if command.split()[0].lower() == "/bot" else f"/bot {command}"
    tid = 0 if target is None else (int(target) if isinstance(target, int) else int(target.ID))
    back_id = None if back is True or back is False or back is None else (int(back) if isinstance(back, int) else int(back.ID))
    if not tid:
        return await bot.DoCommand(line)
    me = getattr(bot, "Me", None)
    was = int(getattr(me, "TargetID", 0) or 0) if me is not None else 0
    if explicit:
        result = await bot.DoCommand(with_target(line, tid))
        if back_id and was != back_id:
            await bot.target(back_id)
        return result
    mid = getattr(me, "ID", None)
    swinging = bool(me is not None and tid == mid and was and was != mid and getattr(me, "Combat", False))
    await bot.target(tid)
    if settle:
        await asyncio.sleep(settle)
    result = await bot.DoCommand(line)
    if after:
        await asyncio.sleep(after)
    if back_id is not None:
        if back_id != tid:
            await bot.target(back_id)
    elif back is True and was and was != tid:
        await bot.target(was)
        if swinging:
            await bot.attack(True)
    return result


class Bot:
    # item ids this session never destroys, sells, hands to a bot or puts in a bot's pack (guarded_refusal): a safety net under the
    # program's own choices, for what it must never lose whatever a list or a database read says. Set it on the instance
    guarded: frozenset[int] = frozenset()
    # the server's ^cast takes "targetid <entity id>" (the Server fork's rule Bots:CommandExplicitTarget on): bot_cast names its target
    # instead of targeting it. Off by default (stock EQEmu): the program that knows the server's rules sets it on the instance
    explicit_bot_targets: bool = False
    # every bot command takes it, not only ^cast (the fork's build of 26 Dec, its rule Bots:CommandExplicitTargetAll on as well):
    # bot_command names the target of any order. Off by default; with it off only ^cast does (explicit_bot_targets)
    explicit_bot_targets_all: bool = False

    def __init__(self, network: INetworkClient, token: str, character: str, eqstr: str | None = None):
        self._net = network
        self._token = token
        self._character = character
        self._eqstr = EqStr.load(eqstr)
        self._state = StateMirror()
        self._ready = asyncio.Event()
        self._closed = asyncio.Event()
        self._receiver: asyncio.Task | None = None
        self._refused: Refused | None = None
        self._next_id = 1
        self._pending: dict[int, asyncio.Future] = {}
        self._handlers: dict[str, list[Callable]] = {"chat": [], "message": [], "line": [], "move": [], "zone": [],
                                                     "death": [], "skill": [], "state": []}
        # (every frame's changes, StateMirror.apply: "state" handlers get the list; wait_for() wakes on each frame instead of polling)
        self._frame_waiters: list[tuple[Callable, asyncio.Future]] = []
        self._consider_waiters: dict[int, list[asyncio.Future]] = {}
        self._loot_waiters: dict[int, list[asyncio.Future]] = {}
        self._pick_waiters: dict[int, list[asyncio.Future]] = {}
        self._merchant_waiters: dict[int, list[asyncio.Future]] = {}
        self._move_waiters: list[asyncio.Future] = []
        # a walk started while another is under way: the server stops the old one, and its STOPPED comes as the next move event, which isn't
        # the new walk's end. Those waiters skip one STOPPED (eq1 25 Nov: Solveig's walk to the Hate stone's seller "couldn't get to" him in
        # 0.25-1.5 s three times running, the old walk's stop taken for its own, while the server walked her on: 942, 762, 559 units left)
        self._walking = False
        self._skip_stop: set[int] = set()
        self._plan_waiters: list[asyncio.Future] = []
        self._zone_waiters: list[asyncio.Future] = []
        self._zoning = False
        self._commands: dict[str, Callable] = {}
        self._tlos: dict[str, Callable[[], Any]] = {}
        self._patterns: list[tuple[EventPattern, Callable]] = []
        self.session_id = ""
        self.spawn_id = 0
        self.resumed = False  # Welcome.resumed: a session the server held (HeadlessClients:HoldSeconds) taken back, bots and fights as they were

    # ---- lifecycle ----

    async def start(self, timeout: float = 60) -> None:
        """Connect, authenticate and wait for the first snapshot."""
        await self._net.connect()
        hello = pb.ClientFrame()
        hello.hello.token = self._token
        hello.hello.character = self._character
        hello.hello.sdk_version = SDK_VERSION
        hello.hello.protocol_version = PROTOCOL_VERSION
        await self._net.send(hello)

        self._receiver = asyncio.create_task(self._receive())
        waits = {asyncio.create_task(self._ready.wait()), asyncio.create_task(self._closed.wait())}
        _, pending = await asyncio.wait(waits, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        if self._refused:
            await self.close(hold=True)  # (the connection and the receiver ended before the Bot is dropped: nothing to say goodbye to)
            raise self._refused
        if not self._ready.is_set():
            await self.close()
            raise TimeoutError("no snapshot from the server")

    async def close(self, hold: bool = False) -> None:
        """End the session: the character logs out. A program that goes away without closing (it crashed, or it's restarting) leaves its
        characters held by the server, frozen with their fights, for its next connect to take back (bot.resumed); hold=True closes the same
        way on purpose."""
        if not hold and not self._closed.is_set():
            try:
                bye = pb.ClientFrame()
                bye.goodbye.SetInParent()
                await asyncio.wait_for(self._net.send(bye), 2.0)
            except (ConnectionError, OSError, asyncio.TimeoutError):
                pass  # (already gone: nothing to hold either way)
        await self._net.close()
        if self._receiver:
            self._receiver.cancel()
            if self._receiver is not asyncio.current_task():
                # (waited for: a receiver only cancelled, its Bot dropped at once, was destroyed by the garbage collector while still
                # pending, and its frames() stream closed mid-await: "Task was destroyed but it is pending!" and "aclose(): asynchronous
                # generator is already running" in the runner's log, eq2, 2 Dec)
                try:
                    await asyncio.wait_for(asyncio.shield(self._receiver), 2.0)
                except (asyncio.CancelledError, asyncio.TimeoutError, Exception):  # noqa: BLE001 (it's ending: how isn't ours)
                    pass
        self._closed.set()

    async def wait_closed(self) -> None:
        await self._closed.wait()

    @property
    def connected(self) -> bool:
        return self._ready.is_set() and not self._closed.is_set()

    async def _receive(self) -> None:
        try:
            async for frame in self._net.frames():
                kind = frame.WhichOneof("payload")
                if kind == "refused":
                    self._refused = Refused(pb.RefusedReason.Name(frame.refused.reason), frame.refused.detail)
                    log.warning("refused: %s", self._refused)
                    break
                if kind == "welcome":
                    self.session_id = frame.welcome.session_id
                    self.spawn_id = frame.welcome.spawn_id
                    self.resumed = frame.welcome.resumed
                    log.info("welcome: session %s spawn %d%s", self.session_id, self.spawn_id, " (resumed)" if self.resumed else "")
                elif kind == "result":
                    fut = self._pending.pop(frame.result.id, None)
                    if fut and not fut.done():
                        sq = None
                        if frame.result.HasField("spawns"):
                            sp = frame.result.spawns
                            sq = SpawnQueryResult(sp.zone_id, sp.zone_up, tuple(
                                SpawnSeen(n.spawn_id, n.npc_type_id, n.name, n.x, n.y, n.z, n.hp_pct, n.engaged) for n in sp.npcs))
                        fut.set_result(CommandResult(frame.result.ok, frame.result.error, sq))
                elif kind == "event":
                    await self._dispatch_event(frame.event)
                else:
                    changes = self._state.apply(frame)
                    if self._state.ready:
                        self._ready.set()
                    if changes:
                        for fn in list(self._handlers["state"]):
                            try:
                                fn(changes)
                            except Exception:  # noqa: BLE001  (a handler's error is the handler's)
                                log.exception("a state handler failed")
                    if self._frame_waiters:
                        self._wake_waiters(changes)
                    if kind == "snapshot" and self._zoning:
                        # the session survived the zone change: this is the new zone's first state
                        self._zoning = False
                        z = frame.snapshot.zone
                        await self._zone_done(ZoneChange("ARRIVED", z.short_name, z.id))
        finally:
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_result(CommandResult(False, "disconnected"))
            self._pending.clear()
            for _, fut in self._frame_waiters:  # (wait_for: None on a disconnect)
                if not fut.done():
                    fut.set_result(None)
            self._frame_waiters = []
            self._closed.set()

    # ---- TLOs ----

    @property
    def Me(self) -> Me | None:
        return self._state.me_tlo()

    @property
    def Zone(self) -> Zone | None:
        return self._state.zone_tlo()

    @property
    def Target(self) -> Spawn | None:
        me = self._state.me
        return self._state.spawn_tlo(me.target_id) if me and me.target_id else None

    @property
    def Group(self) -> Group | None:
        """Your group, or None when not grouped."""
        return self._state.per_frame("group", lambda: Group.from_pb(self._state.me) if self._state.me else None)

    @property
    def Raid(self) -> Raid | None:
        """The raid you are in (everyone in it, you too), or None when not in one."""
        return self._state.per_frame("raid", lambda: Raid.from_pb(self._state.me) if self._state.me else None)

    def Bots(self) -> list[Spawn]:
        """Your spawned EQEmu bots in this zone, nearest first."""
        me = self._state.me
        return self._owned("bot", me.spawn_id) if me else []

    def Haters(self) -> list[Spawn]:
        """NPCs that have you on their hate list, nearest first."""
        me = self._state.me
        found = [self._state.spawn_tlo(i) for i in (me.haters if me else [])]
        return sorted((s for s in found if s), key=lambda s: s.Distance)

    def BotGear(self) -> list[BotGear]:
        """Your spawned EQEmu bots and what each one wears."""
        return list(self._state.bot_gear)

    def Book(self) -> list[BookSpell]:
        """Your spellbook, lowest level first."""
        return sorted(self._state.book, key=lambda s: (s.Level, s.Name))

    def BookSpell(self, name: str) -> BookSpell | None:
        return next((s for s in self._state.book if s.Name.lower() == name.lower()), None)

    def Inventory(self) -> list[Item]:
        """Everything you carry: worn, general slots, bags and cursor (not the bank)."""
        return [i for i in self._state.inventory if not i.Banked]

    def Bank(self) -> list[Item]:
        """What's in your bank (slots 2000-2023 and the bags in them)."""
        return [i for i in self._state.inventory if i.Banked]

    def free_book_slot(self) -> int | None:
        used = {s.Slot for s in self._state.book}
        return next((i for i in range(720) if i not in used), None)

    def FindItem(self, name: str) -> Item | None:
        """The first carried item whose name contains `name`, as ${FindItem[...]}."""
        return next((i for i in self._state.inventory if name.lower() in i.Name.lower()), None)

    def FindItemCount(self, name: str) -> int:
        return sum(max(1, i.Charges) for i in self._state.inventory if name.lower() in i.Name.lower())

    def Spawns(self, search: str = "") -> list[Spawn]:
        """All spawns matching an MQ2 search string, nearest first."""
        kept = self._state.searched()
        found = kept.get(search)
        if found is None:
            found = kept[search] = self._state.search(SpawnSearch.parse(search))
        return list(found)

    def _owned(self, kind: str, owner: int) -> list[Spawn]:
        """Spawns(kind) owned by `owner`, nearest first: only those built (5 Dec: Bots() built every bot of the zone each frame, a raid
        zone's ninety, to keep five)."""
        kept = self._state.searched()
        key = (kind, owner)
        found = kept.get(key)
        if found is None:
            q = SpawnSearch.parse(kind)
            q.owner_id = owner
            found = kept[key] = self._state.search(q)
        return list(found)

    def Spawn(self, search: str = "") -> Spawn | None:
        """The nearest spawn matching the search, as ${Spawn[...]}."""
        found = self.Spawns(search)
        return found[0] if found else None

    def NearestSpawn(self, n: int, search: str = "") -> Spawn | None:
        """The n-th nearest match (1-based), as ${NearestSpawn[n,...]}."""
        found = self.Spawns(search)
        return found[n - 1] if 0 < n <= len(found) else None

    def SpawnCount(self, search: str = "") -> int:
        return len(self.Spawns(search))

    # ---- commands ----

    async def command(self, cmd: pb.Command) -> CommandResult:
        """Send a raw Command and wait for the server's CommandResult."""
        if not self.connected:
            return CommandResult(False, "not connected")
        cmd.id = self._next_id
        self._next_id += 1
        fut = asyncio.get_running_loop().create_future()
        self._pending[cmd.id] = fut
        frame = pb.ClientFrame()
        frame.command.CopyFrom(cmd)
        await self._net.send(frame)
        try:
            return await asyncio.wait_for(fut, COMMAND_TIMEOUT)
        except asyncio.TimeoutError:
            self._pending.pop(cmd.id, None)
            return CommandResult(False, "no response from the server")

    async def target(self, spawn: Spawn | int | None) -> CommandResult:
        """Target a spawn (or None to clear). The result means 'asked'; check bot.Target after. Targeting yourself (a port, a bind, a corpse
        summon cast on you) turns auto-attack off first: left on, every round says "Try attacking someone other than yourself"."""
        cmd = pb.Command()
        cmd.target.spawn_id = 0 if spawn is None else (spawn if isinstance(spawn, int) else spawn.ID)
        me = self.Me
        if me is not None and cmd.target.spawn_id == me.ID and getattr(me, "Combat", False):
            await self.attack(False)
        return await self.command(cmd)

    async def attack(self, on: bool = True) -> CommandResult:
        cmd = pb.Command()
        cmd.attack.on = on
        return await self.command(cmd)

    async def chat(self, channel: int, text: str, to: str = "", language: int = 0) -> CommandResult:
        """Say text on a channel, in a language (LANGUAGES: 0 Common Tongue, 12 Elder Elvish, 14 Goblin ...), as the client's
        /language picks it. The server takes the character's own skill in it: an NPC that answers only in a language hears it, and
        group chat in it trains the group's skill in it (the speaker's own too, Skills:SelfLanguageLearning); a SkillUp event with
        SkillID 100 + language says so."""
        cmd = pb.Command()
        cmd.chat.channel = channel
        cmd.chat.text = text
        cmd.chat.to = to
        cmd.chat.language = int(language)
        return await self.command(cmd)

    async def say(self, text: str, language: int = 0) -> CommandResult:
        return await self.chat(pb.CHAT_SAY, text, language=language)

    async def tell(self, to: str, text: str, language: int = 0) -> CommandResult:
        return await self.chat(pb.CHAT_TELL, text, to, language=language)

    async def group(self, text: str, language: int = 0) -> CommandResult:
        return await self.chat(pb.CHAT_GROUP, text, language=language)

    async def sit(self, sit: bool = True) -> CommandResult:
        cmd = pb.Command()
        cmd.sit.sit = sit
        return await self.command(cmd)

    async def stand(self) -> CommandResult:
        return await self.sit(False)

    async def duck(self, duck: bool = True) -> CommandResult:
        """Crouch, as the duck key (duck=False stands back up); Me.Ducking says which. Ends a walk."""
        cmd = pb.Command()
        cmd.duck.duck = duck
        return await self.command(cmd)

    async def dz_quit(self) -> CommandResult:
        """Leave your expedition, as /dzquit: out of it at once (Me.Expedition goes); in its zone the server moves you to its safe
        return (else your bind) after its removal delay (DynamicZone:ClientRemovalDelayMS, a minute here). Refused when in none."""
        cmd = pb.Command()
        cmd.dz_quit.SetInParent()
        return await self.command(cmd)

    async def task_accept(self, task_id: int) -> CommandResult:
        """Accept a task the last task selector offered you (Me.TaskOffers), as the task window's Accept. Refused when it isn't offered;
        the server then checks its NPC (gone, or over 60 away: nothing happens) and, for a shared task, the group or raid. Me.Tasks shows
        it once taken."""
        cmd = pb.Command()
        cmd.task_accept.task_id = int(task_id)
        return await self.command(cmd)

    async def task_quit(self, task_id: int) -> CommandResult:
        """Drop a task you hold (Me.Tasks), as the task window's Quit (a shared task's through world). Refused when you hold no such task."""
        cmd = pb.Command()
        cmd.task_quit.task_id = int(task_id)
        return await self.command(cmd)

    async def moveto(self, x: float, y: float, z: float | None = None, wait: bool = False,
                     timeout: float = 300, avoid: bool = False) -> CommandResult | MoveResult:
        """Walk to a point (in-game x, y, z; /loc prints y first) along the navmesh at run speed.

        With wait=True, returns the MoveResult when the walk ends instead of the CommandResult (a
        refused command is a MoveResult too, with Status "REFUSED"), so callers can always read Status.
        z defaults to your current height; the server keeps you on the floor either way. avoid=True keeps
        round the mobs that would aggro you where there's a way (zone_to always does).
        """
        me = self._state.me
        if me and me.sitting:  # (the mover stops a sitting character at once: "STOPPED", every time)
            await self.stand()
            for _ in range(15):  # (and the server must have stood it up before the walk starts: asking and walking in one breath was stopped as well)
                await asyncio.sleep(0.1)
                if not (self._state.me and self._state.me.sitting):
                    break
        cmd = pb.Command()
        cmd.move_to.x, cmd.move_to.y = x, y
        cmd.move_to.z = z if z is not None else (me.z if me else 0.0)
        cmd.move_to.avoid = avoid
        replacing = self._walking
        if not wait:
            result = await self.command(cmd)
            if result:
                self._walking = True
            return result
        fut = asyncio.get_running_loop().create_future()
        if replacing:
            self._skip_stop.add(id(fut))
        self._move_waiters.append(fut)
        result = await self.command(cmd)
        if not result:
            self._skip_stop.discard(id(fut))
            if fut in self._move_waiters:  # (a move event may have taken the waiters already)
                _drop(self._move_waiters, fut)
            return MoveResult("REFUSED", *(self._pos()), Error=result.error)
        self._walking = True
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            await self.stop()
            return MoveResult("STOPPED", *(self._pos()))

    async def drag_corpse(self, corpse: Spawn | int) -> CommandResult:
        """/corpse drag: a corpse (yours, or one you're consented to) follows you as you move, within the
        server's drag distance (Character:DragCorpseDistance)."""
        cmd = pb.Command()
        cmd.corpse_drag.corpse_id = corpse if isinstance(corpse, int) else corpse.ID
        return await self.command(cmd)

    async def drop_corpse(self, corpse: Spawn | int | None = None) -> CommandResult:
        """/corpse drop: stop dragging a corpse (None: every corpse you drag)."""
        cmd = pb.Command()
        cmd.corpse_drag.corpse_id = 0 if corpse is None else (corpse if isinstance(corpse, int) else corpse.ID)
        cmd.corpse_drag.drop = True
        return await self.command(cmd)

    async def click_door(self, door_id: int, timeout: float = 30.0) -> ZoneChange:
        """Click a door in this zone by its door id (0-255), as the client does: stand within its reach
        first. A door with a destination (a teleporter, a Plane of Knowledge book) zones you where it
        goes: returns once you're there (ARRIVED), or why not (REFUSED: the server's reason; TIMEOUT:
        clicked, but nothing took you anywhere: too far, or a door that only opens)."""
        start = self.Zone.ShortName if self.Zone else ""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        done = self.wait_zoned(timeout)  # (listening before we click)
        cmd = pb.Command()
        cmd.click_door.door_id = door_id
        result = await self.command(cmd)
        if not result:
            done.cancel()
            return ZoneChange("REFUSED", "", 0, result.error)
        change = await done
        # an arrival in the zone we clicked from isn't the door's (a zoning still settling: Eboola's first
        # two books "arrived" in the Plane of Knowledge she'd just come to): wait on for the real one
        while change.Status == "ARRIVED" and change.Zone == start and loop.time() < deadline:
            change = await self.wait_zoned(max(1.0, deadline - loop.time()))
        return change

    async def open_door(self, door_id: int) -> CommandResult:
        """Click a door (by its door id) only if it's shut, as a key holder keeping it open for others does: a click on an open door
        shuts it. Stand within its reach; a keyed door wants its key in the bags or on the keyring (the server checks)."""
        cmd = pb.Command()
        cmd.click_door.door_id = door_id
        cmd.click_door.open_only = True
        return await self.command(cmd)

    async def pick_up(self, item_id: int) -> CommandResult:
        """Pick up a ground spawn (an item lying on the floor: the ground_spawns table, a key in a wing, a tradeskill part) of this item,
        the nearest up, as a click on it: stand within 25 of it first; refused with where the nearest one is otherwise. It comes to the
        cursor, as for a player: put it away after (move_item to a free slot)."""
        cmd = pb.Command()
        cmd.click_object.item_id = item_id
        return await self.command(cmd)

    async def locate_ground_spawn(self, item_id: int) -> GroundSpawnSeen | None:
        """Is a ground spawn of this item up in your zone, and where: the nearest one (x, y, z, distance), or None when none is up
        (picked by someone, back after its respawn time). The protocol sends no list of the zone's ground spawns: this is pick_up's click
        from where you stand, whose refusal names the nearest one; within reach (25) the click is the pick-up itself (picked: on the
        cursor, put it away)."""
        return ground_spawn_seen(item_id, await self.pick_up(item_id))

    async def click_object(self, object_id: int) -> CommandResult:
        """Open a world container (a forge, oven, kiln, brew barrel, loom...) by its id in the zone's object table, as a click on
        it does: stand beside it first (the server checks). Put what you combine into its slots (WORLD_SLOT + 0...: move_item),
        then combine(); close_object() when done."""
        cmd = pb.Command()
        cmd.click_object.object_id = object_id
        return await self.command(cmd)

    async def close_object(self) -> CommandResult:
        """Close the world container opened (anything left in it comes back to the inventory)."""
        cmd = pb.Command()
        cmd.close_object.SetInParent()
        return await self.command(cmd)

    async def combine(self, container_slot: int = WORLD_CONTAINER) -> CommandResult:
        """The Combine button: make what the recipe says from what's in a container (WORLD_CONTAINER: the world object opened with
        click_object; or an inventory bag's slot, for a portable one). The server rolls the skill: the product, or the loss of
        some components, land in the inventory and the messages in chat (recent_messages)."""
        cmd = pb.Command()
        cmd.combine.container_slot = container_slot
        return await self.command(cmd)

    async def augment(self, item_slot: int, socket: int, action: int = 0, distiller_slot: int = -1) -> CommandResult:
        """The client's augment window. The augment to put in is on the cursor already (move_item to slot 33). item_slot is the item to be
        augmented, worn or carried (a bank slot isn't allowed); socket 0-5. action: 0 insert the cursor's augment, 1 remove the augment in
        the socket whole (it comes to the cursor; Item.AugDistiller says which distiller must be in distiller_slot, 0: none needed), 2 swap
        (insert the cursor's, the old one comes to the cursor; the distiller as for remove), 3 destroy the augment in the socket. The server
        checks the socket's type against the augment's AugType and the worn slots, and says why it won't in chat (recent_messages); the
        item's new Augs arrive in the next inventory."""
        cmd = pb.Command()
        cmd.augment.item_slot = int(item_slot)
        cmd.augment.aug_index = int(socket)
        cmd.augment.action = int(action)
        cmd.augment.solvent_slot = int(distiller_slot)
        return await self.command(cmd)

    async def aa_exp(self, percent: int) -> CommandResult:
        """The share of experience going to AA, as the client's AA window slider (0 off, 100: no more
        levels; Me.AASplit says what it is)."""
        cmd = pb.Command()
        cmd.aa_exp.percent = max(0, min(100, int(percent)))
        return await self.command(cmd)

    async def spawn_query(self, zone_id: int, names: list[str] | tuple[str, ...]) -> SpawnQueryResult | None:
        """Which NPCs of these names are alive in zone `zone_id` (instance 0) right now, any zone, not only this character's: the
        server's own answer, where a respawn timer in the database says only "may be up". Names as npc_types has them or their clean
        names ("Cazic_Thule", "cazic thule"); case, '#', '_' and the spawn number are ignored. A zone that isn't up answers zone_up
        False. None when the server didn't answer (a server without the query: its SpawnQueryCommand is from 8 Dec 2026)."""
        cmd = pb.Command()
        cmd.spawn_query.zone_id = int(zone_id)
        cmd.spawn_query.names.extend(str(n) for n in names)
        res = await self.command(cmd)
        return res.spawns if res and res.spawns is not None else None

    async def buy_aa(self, rank_id: int) -> CommandResult:
        """Spend AA points on one rank of an alternate advancement ability, as the client's AA window does (rank_id is aa_ranks.id, the
        next rank of the ability; the server checks the level, the price and the prerequisites and says why when it won't)."""
        cmd = pb.Command()
        cmd.buy_aa.rank_id = int(rank_id)
        return await self.command(cmd)

    async def activate_aa(self, aa_id: int = 0, rank_id: int = 0, target: Spawn | int | None = None) -> AaResult:
        """Use an activated (click) alternate advancement ability the character owns, as the client's AA hotkey does: by its aa_ability id
        (the rank owned is used) or a rank id of it, on `target` (None: the current target, or yourself without one). An AaResult: ok, or
        `reason` why not ("not owned", "recast" with `ready_in` seconds, "target", "passive", "can't use", "charges", "casting", "refused":
        the cast didn't start, its chat says why; "unsupported" on a server without the command). Mass Group Buff (aa 35) makes the next
        group spell reach everyone within its area, at twice the mana."""
        cmd = pb.Command()
        cmd.alt_activate.aa_id = int(aa_id)
        cmd.alt_activate.rank_id = int(rank_id)
        if target is not None:
            cmd.alt_activate.target_id = target if isinstance(target, int) else target.ID
        return AaResult.of(await self.command(cmd))

    async def surface(self, timeout: float = 30) -> MoveResult:
        """Under water: swim straight up to the surface for air (Me.Air: seconds left). The MoveResult
        when there, or REFUSED with why not (not under water, something solid above)."""
        cmd = pb.Command()
        cmd.surface.SetInParent()
        fut = asyncio.get_running_loop().create_future()
        if self._walking:
            self._skip_stop.add(id(fut))
        self._move_waiters.append(fut)
        result = await self.command(cmd)
        if not result:
            self._skip_stop.discard(id(fut))
            if fut in self._move_waiters:  # (a move event may have taken the waiters already)
                _drop(self._move_waiters, fut)
            return MoveResult("REFUSED", *(self._pos()), Error=result.error)
        self._walking = True
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            await self.stop()
            return MoveResult("STOPPED", *(self._pos()))

    async def route_length(self, x: float, y: float, z: float | None = None, timeout: float = 5) -> float | None:
        """How far a walk to (in-game x, y, z) would be along the navmesh, without walking; None if
        there's no way there. A walk under way carries on."""
        me = self._state.me
        cmd = pb.Command()
        cmd.move_to.x, cmd.move_to.y = x, y
        cmd.move_to.z = z if z is not None else (me.z if me else 0.0)
        cmd.move_to.plan_only = True
        fut = asyncio.get_running_loop().create_future()
        self._plan_waiters.append(fut)
        if not await self.command(cmd):
            _drop(self._plan_waiters, fut)
            return None
        try:
            plan = await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return None
        return plan[0] if plan else None

    async def route_path(self, x: float, y: float, z: float | None = None, timeout: float = 5) -> list[tuple[float, float, float]] | None:
        """The points of the walk to (in-game x, y, z) along the navmesh, in order (at most about 120), without walking; None if there's no way there."""
        self._plan_path = []
        length = await self.route_length(x, y, z, timeout)
        return list(self._plan_path) if length is not None else None

    async def zone_plan(self, short_name: str, number: int = 0, timeout: float = 5) -> tuple[float, float] | None:
        """The walk zone_to would take to this zone's zone line for a neighbouring zone, without walking:
        (its length, how much of it is a swim), or None if there's no way there. A walk under way carries on."""
        cmd = pb.Command()
        cmd.zone_to.zone = short_name
        cmd.zone_to.number = number
        cmd.zone_to.plan_only = True
        fut = asyncio.get_running_loop().create_future()
        self._plan_waiters.append(fut)
        if not await self.command(cmd):
            _drop(self._plan_waiters, fut)
            return None
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return None

    async def stop(self) -> CommandResult:
        """Stop walking."""
        self._skip_stop.clear()  # (a stop asked for ends the walk under way: its STOPPED is its end)
        cmd = pb.Command()
        cmd.stop.SetInParent()
        return await self.command(cmd)

    async def drive(self, forward: float = 0.0, strafe: float = 0.0, turn: float = 0.0, walk: bool = False, up: float = 0.0,
                    jump: bool = False, heading: float | None = None) -> CommandResult:
        """Move as the client does from its keyboard: forward, strafe (right positive) and turn (right positive) each -1..1, backing up at half
        speed; walk instead of run. It holds about 1.5 s: send it on every change of the keys and about twice a second while one is down. All
        zero stops. The character keeps to the floor and stops at walls (a stair's step up at most: no climbing), falls off ledges under
        gravity, and walking into a zone line zones it, as the client's. up -1..1: swim up or down in water, rise or sink while levitating or
        flying (nothing on the ground). jump: one jump of the client's height from the floor (its endurance taken). heading (0-512): turn to it
        at once, as the client's mouse look. A moveto or stop ends it. (up, jump and heading need a server from 15 Dec 2026.)"""
        cmd = pb.Command()
        cmd.drive.forward = float(forward)
        cmd.drive.strafe = float(strafe)
        cmd.drive.turn = float(turn)
        cmd.drive.walk = bool(walk)
        cmd.drive.up = float(up)
        cmd.drive.jump = bool(jump)
        if heading is not None:
            cmd.drive.set_heading = True
            cmd.drive.heading = float(heading) % 512.0
        return await self.command(cmd)

    async def hail(self, spawn: Spawn | int | None = None) -> CommandResult:
        """Hail a spawn (None: your target), as the client's Hail key: target it, then say "Hail, <its name>" (a quest NPC answers)."""
        if spawn is not None:
            sp = self.Spawn(f"id {spawn}") if isinstance(spawn, int) else spawn
            if sp is None:
                return CommandResult(False, f"no spawn with id {spawn}")
            r = await self.target(sp)
            if not r:
                return r
            await asyncio.sleep(0.3)  # (the target round trip: the NPC hears a hail only from one targeting it)
            spawn = sp
        else:
            spawn = self.Target
        if spawn is None:
            return CommandResult(False, "no target to hail")
        return await self.say(f"Hail, {spawn.CleanName}")

    async def invite(self, who: Spawn | str | None = None) -> CommandResult:
        """Invite a player or one of your bots to your group (None: your target), as /invite."""
        cmd = pb.Command()
        cmd.invite.name = "" if who is None else (who if isinstance(who, str) else who.Name)
        return await self.command(cmd)

    async def face(self, spawn: Spawn | int | None = None) -> CommandResult:
        """Turn to face a spawn (None: your target), as /face. Melee needs you facing your target."""
        cmd = pb.Command()
        cmd.face.spawn_id = 0 if spawn is None else (spawn if isinstance(spawn, int) else spawn.ID)
        return await self.command(cmd)

    async def cast(self, spell: int | str, target: Spawn | int | None = None, wait: bool = False,
                   timeout: float = 30) -> CommandResult:
        """Cast the spell in a gem: a gem number (1-based) or a memorised spell's name, as /cast.

        target: who to target first (None keeps your target; with no target you cast on yourself).
        wait=True returns once the cast has finished (or never started).
        """
        me = self.Me
        gem = me.Gem(spell) if me else None
        if gem is None:
            return CommandResult(False, f"{spell!r} is not memorised")
        if target is not None:
            await self.target(target)
            await asyncio.sleep(0.3)  # the target round trip
        cmd = pb.Command()
        cmd.cast.gem = gem.Slot - 1
        cmd.cast.spell_id = gem.ID
        failure: list[str] = []

        def watch(line: str) -> None:
            for text, reason in _CAST_FAILURES:
                if text in line:
                    failure.append(reason)

        if wait:
            self._handlers["line"].append(watch)
        try:
            result = await self.command(cmd)
            if not result or not wait:
                return result
            loop = asyncio.get_running_loop()
            start = loop.time()
            started = False
            while loop.time() < start + timeout and self.connected and not failure:
                if self.Me.Casting:
                    started = True
                elif started or loop.time() > start + 1.5:
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(0.2)  # a fizzle or interrupt message may trail the cast
            if failure:
                return CommandResult(False, failure[0])
            return CommandResult(True) if started else CommandResult(False, "the cast didn't start")
        finally:
            if watch in self._handlers["line"]:
                self._handlers["line"].remove(watch)

    async def ability(self, which: str | int) -> CommandResult:
        """Use a combat ability as the client's ability buttons do, by name or EQ skill number: kick,
        bash (slam), backstab, taunt, frenzy, intimidation and the monk strikes act on your target;
        throwing and archery are the range button (what's in the range slot, at your target);
        sneak, hide and feign death on you. The server checks the skill and its reuse timer (it says
        "Ability recovery time not yet met." if you're early). As /doability."""
        skill = which if isinstance(which, int) else ABILITIES.get(which.lower().strip())
        if skill is None:
            return CommandResult(False, f"unknown ability {which!r}; one of {', '.join(sorted(ABILITIES))}")
        cmd = pb.Command()
        cmd.ability.skill_id = skill
        return await self.command(cmd)

    async def pickpocket(self, spawn: Spawn | int | None = None, timeout: float = 5) -> PickPocket:
        """Pick pockets, as the client's Pick Pockets button: an NPC (default: your target; one given is targeted first) within 20
        units, not a pet or a player, a humanoid, monster, giant or lycanthrope no more than 5 levels above you. The server rolls it:
        an item it carries that isn't magic, no-drop, worn or one you can't hold (lore) goes to your first free bag slot, or some of
        its coin to your purse, or nothing; 1 time in 20 it notices ("Stop thief!") and attacks you (Caught). Once every 8 seconds
        ("Ability recovery time not yet met." before that: Error). Needs the Pick Pockets skill (rogues; train it once at your
        guildmaster with train_skill); each try can raise it."""
        spawn_id = (self.Me.TargetID if spawn is None else spawn if isinstance(spawn, int) else spawn.ID)
        if not spawn_id:
            return PickPocket(0, "nothing", Error="no target")
        if self.Me.TargetID != spawn_id:
            res = await self.target(spawn_id)
            if not res:
                return PickPocket(spawn_id, "nothing", Error=res.error or "couldn't target it")
            loop = asyncio.get_running_loop()
            end = loop.time() + 2.0
            while self.Me.TargetID != spawn_id and loop.time() < end:
                await asyncio.sleep(0.1)
        fut = asyncio.get_running_loop().create_future()
        self._pick_waiters.setdefault(spawn_id, []).append(fut)
        said: list[str] = []

        def watch(line: str) -> None:
            if line.startswith(("Ability recovery time not yet met", "Attempt to pickpocket out of range", "You are too inexperienced",
                                "You cannot steal from pets", "Stealing from clients", "This target's pockets are empty")):
                said.append(line.rstrip("."))
        self._handlers["line"].append(watch)
        try:
            cmd = pb.Command()
            cmd.ability.skill_id = ABILITIES["pick pockets"]
            res = await self.command(cmd)
            if not res:
                return PickPocket(spawn_id, "nothing", Error=res.error)
            try:
                return await asyncio.wait_for(fut, timeout)
            except asyncio.TimeoutError:
                return PickPocket(spawn_id, "nothing", Error=said[0] if said else "no answer")
        finally:
            _drop(self._pick_waiters.get(spawn_id, []), fut)
            if watch in self._handlers["line"]:
                self._handlers["line"].remove(watch)

    async def train_skill(self, trainer: Spawn | int, skill: int, times: int = 1) -> CommandResult:
        """Train a skill at your class's guildmaster (stand within reach of it), as the training window: `skill` is EQ's skill number
        (48 Pick Pockets, 42 Sneak, 29 Hide...), trained `times` times (at most 50), a practice point and some coin each; a skill you
        have never had starts at its first value. The server checks the trainer, your class, your points and the cap; the new value
        comes as a SkillUp event ("skill" handlers)."""
        cmd = pb.Command()
        cmd.train_skill.npc_id = trainer if isinstance(trainer, int) else trainer.ID
        cmd.train_skill.skill_id = int(skill)
        cmd.train_skill.times = max(1, int(times))
        return await self.command(cmd)

    async def pet(self, command: str | int) -> CommandResult:
        """Command your pet, as /pet: "attack" (your target), "back off", "follow", "guard", "taunt on",
        "hold", "sit", ... (PET_COMMANDS), or EQEmu's pet command number."""
        number = command if isinstance(command, int) else PET_COMMANDS.get(command.lower().strip())
        if number is None:
            return CommandResult(False, f"unknown pet command {command!r}; one of {', '.join(PET_COMMANDS)}")
        cmd = pb.Command()
        cmd.pet.command = number
        return await self.command(cmd)

    def Pet(self) -> Spawn | None:
        """Your pet, if you have one here."""
        me = self.Me
        found = self._owned("pet", me.ID) if me else []
        return found[0] if found else None

    async def discipline(self, spell_id: int) -> CommandResult:
        """Use a discipline you know (Me.Disciplines), as the combat abilities window: on your target,
        or yourself. The server applies its reuse timer."""
        cmd = pb.Command()
        cmd.discipline.spell_id = spell_id
        return await self.command(cmd)

    async def use_item(self, item: Item | int) -> CommandResult:
        """Right-click an item (or a slot): its click effect, a potion or food, or a tome, which teaches
        you its discipline."""
        cmd = pb.Command()
        cmd.use_item.slot = item if isinstance(item, int) else item.Slot
        return await self.command(cmd)

    async def stopcast(self) -> CommandResult:
        cmd = pb.Command()
        cmd.stop_cast.SetInParent()
        return await self.command(cmd)

    async def memorize(self, gem: int, spell: int | str | None, wait: bool = True, timeout: float = 15) -> CommandResult:
        """Memorise a spell from your book into gem (1-based); None forgets it. As /memspell."""
        spell_id = 0
        if spell is not None:
            found = self.BookSpell(spell) if isinstance(spell, str) else next(
                (s for s in self._state.book if s.ID == spell), None)
            if found is None:
                return CommandResult(False, f"{spell!r} is not in your spellbook")
            spell_id = found.ID
        cmd = pb.Command()
        cmd.memorize.gem = gem - 1
        cmd.memorize.spell_id = spell_id
        result = await self.command(cmd)
        if not result or not wait:
            return result
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline and self.connected:
            g = self.Me.Gem(gem)
            if (g.ID if g else 0) == spell_id and (g is None or g.Ready):
                return CommandResult(True)
            await asyncio.sleep(0.2)
        return CommandResult(False, "memorising didn't finish")

    async def consider(self, spawn: Spawn | int | None = None, timeout: float = 5) -> Consider | None:
        """/consider a spawn (default: your target). None if no answer came."""
        spawn_id = (self.Me.TargetID if spawn is None else spawn if isinstance(spawn, int) else spawn.ID)
        if not spawn_id:
            return None
        fut = asyncio.get_running_loop().create_future()
        self._consider_waiters.setdefault(spawn_id, []).append(fut)
        cmd = pb.Command()
        cmd.consider.spawn_id = spawn_id
        if not await self.command(cmd):
            _drop(self._consider_waiters.get(spawn_id, []), fut)
            return None
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return None

    async def loot(self, corpse: Spawn | int, timeout: float = 10, peek: bool = False, only: list[str] | None = None) -> LootResult:
        """Loot everything from a corpse (walk within ~10 units first). peek: take nothing, only see what's on it (Left; the coin is
        taken, as opening it does). only: take just these items (a name each), the rest left on it (a raid's drops shared out).
        The server refuses every item while something is on the cursor (empty it first)."""
        corpse_id = corpse if isinstance(corpse, int) else corpse.ID
        fut = asyncio.get_running_loop().create_future()
        self._loot_waiters.setdefault(corpse_id, []).append(fut)
        cmd = pb.Command()
        cmd.loot.corpse_id = corpse_id
        cmd.loot.peek = peek
        cmd.loot.only.extend(only or [])
        if only:
            timeout = max(timeout, 2 + len(only))
        result = await self.command(cmd)
        if not result:
            # (the corpse's answer can come before the command's failure and take the waiters with it: a KeyError
            # that ended the camp loop, 13 times in a day on the three servers, 9 Nov)
            waiting = self._loot_waiters.get(corpse_id, [])
            if fut in waiting:
                waiting.remove(fut)
            return LootResult(corpse_id, False, result.error)
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return LootResult(corpse_id, False, "no answer from the corpse")

    async def open_merchant(self, npc: Spawn | int, timeout: float = 5) -> Merchant | None:
        """Open a merchant's window (stand within ~20 units, as the client must). None if it didn't open."""
        npc_id = npc if isinstance(npc, int) else npc.ID
        fut = asyncio.get_running_loop().create_future()
        self._merchant_waiters.setdefault(npc_id, []).append(fut)
        cmd = pb.Command()
        cmd.merchant.npc_id = npc_id
        cmd.merchant.open = True
        if not await self.command(cmd):
            _drop(self._merchant_waiters.get(npc_id, []), fut)
            return None
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return None

    async def close_merchant(self, npc: Spawn | int) -> CommandResult:
        cmd = pb.Command()
        cmd.merchant.npc_id = npc if isinstance(npc, int) else npc.ID
        cmd.merchant.open = False
        return await self.command(cmd)

    async def buy(self, npc: Spawn | int, merchant_slot: int, quantity: int = 1) -> CommandResult:
        """Buy from an open merchant (its Item.Slot). The server checks coin, lore and room."""
        cmd = pb.Command()
        cmd.buy.npc_id = npc if isinstance(npc, int) else npc.ID
        cmd.buy.merchant_slot = merchant_slot
        cmd.buy.quantity = quantity
        return await self.command(cmd)

    async def give(self, npc: Spawn | int, item: Item | int, quantity: int = 0,
                   more: list[tuple[Item | int, int]] | None = None,
                   coin: tuple[int, int, int, int] | None = None) -> CommandResult:
        """Hand an item from your inventory (all of a stack by default) to an NPC beside you, as the trade
        window does: its script takes it (a quest's hand-in). Not while it's fighting. A player of your guild
        that is a headless session in the same zone works too, one item and no coin (the server plays both sides
        of the trade window; no-drop items only where the server's World:FVNoDropFlag lets them be traded,
        attuned ones never). more: further
        (item or slot, quantity) in the same trade, up to seven (a hand-in of several: the script looks at
        the whole trade). coin: (platinum, gold, silver, copper) put in the trade's coin slots with the items, to
        an NPC only (a quest's "a bear skin and 15 gold": scripts compare each coin exactly, so give (0, 15, 0, 0),
        not (1, 5, 0, 0)). A coin you're short of is made from a bigger one, as the client's change does;
        not enough coin (coin_payable): nothing is given, an error. Needs a server from 4 Dec 2026 (an older one
        gives the items without the coin)."""
        if coin and any(coin):
            if not coin_payable((self.Me.Platinum, self.Me.Gold, self.Me.Silver, self.Me.Copper), coin):
                return CommandResult(ok=False, error="not the coin for it")
        slot = item if isinstance(item, int) else item.Slot
        if slot != CURSOR_SLOT:
            # the trade window takes only what's on the cursor (the server kicks a client that moves anything else
            # into it: "Trade with non-cursor item", which put a soulstone's giver in a login loop): pick it up first
            if any(i.Slot == CURSOR_SLOT for i in self.Inventory()):
                return CommandResult(ok=False, error="something is already on the cursor")
            moved = await self.move_item(slot, CURSOR_SLOT, quantity)
            if not moved:
                return moved
            await asyncio.sleep(0.5)
            slot = CURSOR_SLOT
        cmd = pb.Command()
        cmd.give.npc_id = npc if isinstance(npc, int) else npc.ID
        cmd.give.slot = slot
        cmd.give.quantity = quantity
        for it, q in (more or [])[:7]:
            m = cmd.give.more.add()
            m.slot = it if isinstance(it, int) else it.Slot
            m.quantity = q
        if coin and any(coin):
            cmd.give.platinum, cmd.give.gold, cmd.give.silver, cmd.give.copper = (max(0, int(c)) for c in coin)
        return await self.command(cmd)

    async def bank_coin(self, copper: int, to_bank: bool = True) -> CommandResult:
        """Coin between what you carry and your bank, beside a banker, as the bank window does: this much in copper's worth (platinum
        first, then gold, silver and copper; a withdrawal rounds up in a bigger coin when the smaller don't make it up). Me.BankMoney
        is what's in the bank."""
        cmd = pb.Command()
        cmd.coin.to_bank = to_bank
        cmd.coin.copper = max(0, int(copper))
        return await self.command(cmd)

    async def sell(self, npc: Spawn | int, item: Item | int, quantity: int = 0) -> CommandResult:
        """Sell an item from your inventory (all of a stack by default) to an open merchant. Never a bag with things in it: the
        server sells it with them, paying for the bag alone (Client::Handle_OP_ShopPlayerSell has no check; the client's own window does)."""
        if (no := self.guarded_refusal(item, "sold")) is not None:
            return no
        held = self.bag_holds(item if isinstance(item, int) else item.Slot)
        if held:
            return CommandResult(False, f"not sold: the bag holds {len(held)} things ({held[0].Name}, ...)")
        cmd = pb.Command()
        cmd.sell.npc_id = npc if isinstance(npc, int) else npc.ID
        cmd.sell.slot = item if isinstance(item, int) else item.Slot
        cmd.sell.quantity = quantity
        return await self.command(cmd)

    async def send_parcel(self, npc: Spawn | int, item: Item | int, to: str, note: str = "",
                          quantity: int = 0) -> CommandResult:
        """Send an item from your inventory (all of a stack by default) as a parcel to a character,
        at a parcel merchant whose window is open. Not attuned items, nor no-drop ones unless the server's
        World:FVNoDropFlag lets them be traded. The server allows one parcel
        every 30 seconds (Parcel:ParcelDeliveryDelay); a refusal comes as the merchant's tell."""
        cmd = pb.Command()
        cmd.parcel_send.npc_id = npc if isinstance(npc, int) else npc.ID
        cmd.parcel_send.slot = item if isinstance(item, int) else item.Slot
        cmd.parcel_send.to = to
        cmd.parcel_send.note = note[:127]
        cmd.parcel_send.quantity = quantity
        return await self.command(cmd)

    async def send_money(self, npc: Spawn | int, to: str, platinum: int, note: str = "") -> CommandResult:
        """Send platinum you carry as a parcel to a character, at a parcel merchant whose window is open (the server stages it from your
        purse, as the client's coin move into the parcel window does). One parcel every 30 seconds, as for items."""
        cmd = pb.Command()
        cmd.parcel_send.npc_id = npc if isinstance(npc, int) else npc.ID
        cmd.parcel_send.slot = -1
        cmd.parcel_send.to = to
        cmd.parcel_send.note = note[:127]
        cmd.parcel_send.quantity = int(platinum)
        return await self.command(cmd)

    async def retrieve_parcel(self, npc: Spawn | int, parcel: "Parcel") -> CommandResult:
        """Take a parcel (Merchant.Parcels) from an open parcel merchant's window into your bags."""
        cmd = pb.Command()
        cmd.parcel_retrieve.npc_id = npc if isinstance(npc, int) else npc.ID
        cmd.parcel_retrieve.parcel_slot = parcel.Slot
        cmd.parcel_retrieve.item_id = parcel.ItemID
        return await self.command(cmd)

    def guarded_refusal(self, item: Item | int, what: str) -> CommandResult | None:
        """A refusal when the item (an Item, or the slot it is in: the cursor's thing for CURSOR_SLOT) is one of `guarded`; None otherwise.
        destroy, sell, give_to_bot and pack_give ask it first."""
        if not self.guarded:
            return None
        slot = item if isinstance(item, int) else item.Slot
        held = next((i for i in self._state.inventory if i.Slot == slot), None)
        for it in (held, None if isinstance(item, int) else item):
            if it is not None and it.ID in self.guarded:
                return CommandResult(False, f"not {what}: {it.Name} is guarded")
        return None

    async def destroy(self, item: Item | int) -> CommandResult:
        """Destroy an item (all of a stack), as the client's Destroy button: pick it up (whatever was
        on the cursor goes where it was) and destroy what's on the cursor.

        Only once the cursor is seen to hold that item: the pick-up is a swap, and the server refuses a swap that would put the
        cursor's bag into a bag's slot ("A container holding items can't go inside another container") with no word to the move,
        so what was destroyed then was the bag on the cursor and everything in it (eq1 11 Dec: Garreth's and Wizzlenob's corpse
        Backpacks with their Tan Chain Bridles, 91,000 pp each, destroyed in place of a Froglok Tad Tongue and a Netted Mask)."""
        if (no := self.guarded_refusal(item, "destroyed")) is not None:
            return no
        slot = item if isinstance(item, int) else item.Slot
        if slot != CURSOR_SLOT:
            want = next((i.ID for i in self._state.inventory if i.Slot == slot), None) if isinstance(item, int) else item.ID
            if want is None:
                # (nothing known in that slot: "whatever the cursor then holds" is no target to destroy; it could be a bag and all in it)
                return CommandResult(False, f"not destroyed: nothing known in slot {slot}")
            held = self.bag_holds(slot)
            if held:
                return CommandResult(False, f"not destroyed: the bag in slot {slot} holds {len(held)} things ({held[0].Name}, ...)")
            moved = await self.move_item(slot, CURSOR_SLOT)
            if not moved:
                return moved
            await asyncio.sleep(0.5)
            on_cursor = None
            for _ in range(DESTROY_SEEN_TRIES):
                on_cursor = next((i for i in self._state.inventory if i.Slot == CURSOR_SLOT), None)
                if on_cursor is not None and on_cursor.ID == want:
                    break
                await asyncio.sleep(0.25)
            else:
                return CommandResult(False, f"not destroyed: the cursor holds {on_cursor.Name if on_cursor else 'nothing'}, "
                                            f"not what was picked up from slot {slot}")
        held = self.bag_holds(CURSOR_SLOT)
        if held:
            return CommandResult(False, f"not destroyed: the bag on the cursor holds {len(held)} things ({held[0].Name}, ...)")
        return await self.move_item(CURSOR_SLOT, -1)

    def bag_holds(self, slot: int) -> list[Item]:
        """What the bag in `slot` (a general slot, the cursor or a bank slot) holds, as our inventory shows it: [] for an empty bag or no bag.
        A bag is never destroyed or sold with things in it (destroy, sell): the server takes them with it and says nothing of them (its
        Item Destroy and Merchant Sell logs name only the bag). Every Tan Chain Bridle the guild lost and bought again for 91,000 pp
        went that way, inside a Wrist Pouch, a Backpack, a Large Box, a corpse summon's coffin or a jeweller's kit (eq1-eq3, 8-12 Dec)."""
        inv = self._state.inventory
        bag = next((i for i in inv if i.Slot == slot), None)
        if bag is None or not getattr(bag, "Container", False):
            return []
        if slot == CURSOR_SLOT:
            start = CURSOR_BAG_BEGIN
        elif slot in GENERAL_SLOTS:
            start = BAG_SLOTS_BEGIN + (slot - GENERAL_SLOTS[0]) * 200
        elif slot in BANK_SLOTS:
            start = BANK_BAGS_BEGIN + (slot - BANK_SLOTS[0]) * 200
        else:
            return []
        return [i for i in inv if start <= i.Slot < start + 200]

    async def move_item(self, from_slot: int, to_slot: int, quantity: int = 0) -> CommandResult:
        """Move an item, swapping with whatever is there: equip it, or put a bag in a general slot."""
        cmd = pb.Command()
        cmd.move_item.from_slot = from_slot
        cmd.move_item.to_slot = to_slot
        cmd.move_item.quantity = quantity
        return await self.command(cmd)

    async def give_to_bot(self, bot_name: str, item: Item | int, slot: int | None = None,
                          timeout: float = 5) -> CommandResult:
        """Hand an item from your inventory to one of your bots (^inventorygive), optionally into a
        worn slot. Whatever it wore there comes back to your cursor. Not while engaged."""
        if (no := self.guarded_refusal(item, "given to a bot")) is not None:
            return no
        from_slot = item if isinstance(item, int) else item.Slot
        if from_slot != CURSOR_SLOT:
            # the bot gets whatever is on the cursor, so it must be empty first
            if any(i.Slot == CURSOR_SLOT for i in self.Inventory()):
                return CommandResult(False, "something else is on the cursor")
            moved = await self.move_item(from_slot, CURSOR_SLOT)
            if not moved:
                return moved
            await asyncio.sleep(0.5)
        before = next((b.Equipment for b in self.BotGear() if b.Name.lower() == bot_name.lower()), ())
        said: list[str] = []

        def watch(line: str) -> None:  # what the server or the bot says about it
            low = line.lower()
            if bot_name.lower() in low or any(w in low for w in ("trade", "engaged", "cannot", "can't", "unable", "lore")):
                said.append(line)

        self._handlers["line"].append(watch)
        try:
            result = await self.DoCommand(f"/bot ^inventorygive byname {bot_name}" + (f" {slot}" if slot is not None else ""))
            if not result:
                return result
            deadline = asyncio.get_running_loop().time() + timeout
            while asyncio.get_running_loop().time() < deadline:
                await asyncio.sleep(0.3)
                now = next((b.Equipment for b in self.BotGear() if b.Name.lower() == bot_name.lower()), ())
                if now != before:
                    return CommandResult(True)
            return CommandResult(False, f"{bot_name} didn't take it" + (f": {said[-1]}" if said else " (nothing said)"))
        finally:
            if watch in self._handlers["line"]:
                self._handlers["line"].remove(watch)

    def explicit_target_for(self, command: str) -> bool:
        """The server takes "targetid <id>" on this bot command ("^attack ...", "/bot ^cast ...", or just "cast"): ^cast with
        explicit_bot_targets, every command with explicit_bot_targets_all as well."""
        return bool(self.explicit_bot_targets) and (bot_verb(command) == "cast" or bool(self.explicit_bot_targets_all))

    async def bot_command(self, command: str, target: "Spawn | int | None" = None, settle: float = 0.2, after: float = 0.4,
                          back: "bool | Spawn | int" = True) -> CommandResult:
        """Give your bots an order that acts on a spawn (^attack, ^pull, ^cast, ^depart, ^taunt, ^follow ...) without making it your
        own target where the server allows: `command` is the bot command ("^attack byname Tank", the "/bot " optional), `target` what
        it acts on (None: your own target, sent as it is). Where the server takes "targetid <id>" on it (explicit_target_for) the order
        names it and your target stays where it is; elsewhere you target it, wait `settle`, order, wait `after` and target back
        (`back`: True what you had, a spawn or id that one, False stay on it). See bot_order."""
        return await bot_order(self, command, target, self.explicit_target_for(command), settle=settle, after=after, back=back)

    async def bot_cast(self, what: str | int, bot_name: str | None = None, target: Spawn | int | None = None,
                       settle: float = 0.2, after: float = 0.4) -> CommandResult:
        """Order your bots to cast (^cast): `what` is a spell type's short name ("heals", "slows", "nukes"), a spell id (as ^cast spellid)
        or the rest of a ^cast line ("aa 6000"); `bot_name` one bot (byname), else every spawned bot that can.

        target: who it goes on (None: your own target, as ^cast). With explicit_bot_targets on (the server's Bots:CommandExplicitTarget),
        the order names it ("targetid <id>") and your target stays where it is; the server checks it as if you had targeted it. Off, you
        target it, wait `settle` for the server to have it, order, wait `after` for the bot to take it, and target back what you had (your
        auto-attack back on if targeting yourself turned it off): the stock server casts on its owner's target only."""
        spell = f"spellid {what}" if isinstance(what, int) else str(what).strip()
        who = f"byname {bot_name}" if bot_name else "spawned"
        return await self.bot_command(f"^cast {spell} {who}", target, settle=settle, after=after)

    async def _pack(self, command: str, until, timeout: float = 4, verb: str = "pack") -> list[str]:
        """Send a ^pack (or ^bank) command and collect what it says ("pack ..." lines) until until(line) or timeout."""
        said: list[str] = []
        done = asyncio.Event()

        def watch(line: str) -> None:
            text = line.strip()
            if text.startswith(verb):
                said.append(text)
                if until(text):
                    done.set()

        self._handlers["line"].append(watch)
        try:
            result = await self.DoCommand(f"/bot ^{verb} {command}")
            if not result:
                return [f"{verb}: {result.error}"]
            try:
                await asyncio.wait_for(done.wait(), timeout)
            except asyncio.TimeoutError:
                pass
            return said
        finally:
            if watch in self._handlers["line"]:
                self._handlers["line"].remove(watch)

    async def pack_give(self, bot_name: str, item: Item | int, timeout: float = 4) -> CommandResult:
        """Put an item from your inventory into one of your bots' packs (^pack: its general slots and the
        bags in them, carried, not worn): onto a stack of the same, a bag into a free slot, anything else
        into a bag with room. A bag must be empty. Not while engaged or trading."""
        if (no := self.guarded_refusal(item, "put in a bot's pack")) is not None:
            return no
        from_slot = item if isinstance(item, int) else item.Slot
        if from_slot != CURSOR_SLOT:
            if any(i.Slot == CURSOR_SLOT for i in self.Inventory()):
                return CommandResult(False, "something else is on the cursor")
            moved = await self.move_item(from_slot, CURSOR_SLOT)
            if not moved:
                return moved
            await asyncio.sleep(0.4)
        said = await self._pack(f"give byname {bot_name}", lambda t: ":" in t, timeout)
        last = said[-1] if said else ""
        if " took " in last:
            return CommandResult(True)
        return CommandResult(False, last or f"{bot_name} said nothing")

    async def pack_list(self, bot_name: str, timeout: float = 4) -> tuple[list[PackItem], int]:
        """What one of your bots carries in its pack ([PackItem], best read once per town trip), and how
        many more things it has room for."""
        said = await self._pack(f"list byname {bot_name}", lambda t: "room for" in t, timeout)
        items, room = [], 0
        for text in said:
            if "room for" in text:
                try:
                    room = int(text.rsplit("room for", 1)[1].split()[0])
                except (ValueError, IndexError):
                    pass
                continue
            parts = text.split(" ", 5)  # pack <slot> <item id> <count> <bag|item> <name>
            if len(parts) == 6 and parts[1].lstrip("-").isdigit() and parts[4] in ("bag", "item"):
                items.append(PackItem(int(parts[1]), int(parts[2]), int(parts[3]), parts[5], parts[4] == "bag"))
        return items, room

    async def pack_take(self, bot_name: str, slot: int, timeout: float = 4) -> CommandResult:
        """Take back what's in a pack slot (PackItem.Slot) of one of your bots: it comes to your cursor
        (put it away with move_item). A bag only when it's empty; not a lore item you already have."""
        if any(i.Slot == CURSOR_SLOT for i in self.Inventory()):
            return CommandResult(False, "something else is on the cursor")
        said = await self._pack(f"take {slot} byname {bot_name}", lambda t: ":" in t, timeout)
        last = said[-1] if said else ""
        if " gave back " in last:
            return CommandResult(True)
        return CommandResult(False, last or f"{bot_name} said nothing")

    async def bank_list(self, bot_name: str, timeout: float = 4) -> tuple[list[PackItem], int]:
        """What one of your bots keeps in its bank (^bank: 24 slots and the bags in them; [PackItem], slots 2000 and up), and how many more
        things it has room for. Anywhere."""
        said = await self._pack(f"list byname {bot_name}", lambda t: "room for" in t, timeout, verb="bank")
        items, room = [], 0
        for text in said:
            if "room for" in text:
                try:
                    room = int(text.rsplit("room for", 1)[1].split()[0])
                except (ValueError, IndexError):
                    pass
                continue
            parts = text.split(" ", 5)  # bank <slot> <item id> <count> <bag|item> <name>
            if len(parts) == 6 and parts[1].lstrip("-").isdigit() and parts[4] in ("bag", "item"):
                items.append(PackItem(int(parts[1]), int(parts[2]), int(parts[3]), parts[5], parts[4] == "bag"))
        return items, room

    async def bank_put(self, bot_name: str, pack_slot: int, timeout: float = 4) -> CommandResult:
        """One of your bots banks what's in one of its pack slots (PackItem.Slot from pack_list): into its bank, onto a stack of the same,
        a bag into a free slot, anything else into a bag with room. A bag must be empty. Only with a banker near the bot."""
        said = await self._pack(f"put {pack_slot} byname {bot_name}", lambda t: ":" in t, timeout, verb="bank")
        last = said[-1] if said else ""
        if " banked " in last:
            return CommandResult(True)
        return CommandResult(False, last or f"{bot_name} said nothing")

    async def bank_take(self, bot_name: str, bank_slot: int, timeout: float = 4) -> CommandResult:
        """One of your bots takes what's in one of its bank slots (from bank_list) back into its pack (then pack_take gives it to you).
        Only with a banker near the bot."""
        said = await self._pack(f"take {bank_slot} byname {bot_name}", lambda t: ":" in t, timeout, verb="bank")
        last = said[-1] if said else ""
        if " took out " in last:
            return CommandResult(True)
        return CommandResult(False, last or f"{bot_name} said nothing")

    async def scribe(self, scroll: Item, book_slot: int | None = None) -> CommandResult:
        """Scribe a spell scroll from your inventory into the spellbook, as the client: pick it up,
        write it into a free page."""
        page = self.free_book_slot() if book_slot is None else book_slot
        if page is None:
            return CommandResult(False, "the spellbook is full")
        if scroll.Slot != CURSOR_SLOT:
            moved = await self.move_item(scroll.Slot, CURSOR_SLOT)
            if not moved:
                return moved
            await asyncio.sleep(0.5)
        cmd = pb.Command()
        cmd.scribe.book_slot = page
        cmd.scribe.spell_id = scroll.ScrollSpell
        return await self.command(cmd)

    async def spawn_bots(self, names: list[str], group: bool = True, pause: float = 1.5) -> list[Spawn]:
        """Spawn your EQEmu bots (^botspawn) and, by default, invite them so they follow you.

        The server won't spawn bots while you're engaged, so this does nothing then.
        """
        if self.Me and self.Me.Engaged:
            return self.Bots()
        for name in names:
            if not any(b.Name.lower() == name.lower() for b in self.Bots()):
                await self.DoCommand(f"/bot ^botspawn {name}")
                await asyncio.sleep(pause)
        await asyncio.sleep(1.0)
        if group:
            for attempt in range(2):
                for b in self.Bots():
                    g = self.Group
                    if not (g and g.Member(b.Name)):
                        if attempt:
                            # it came back in an old group (e.g. after a death): camp it and try again
                            await self.DoCommand(f"/bot ^botcamp byname {b.Name}")
                            await asyncio.sleep(pause)
                            await self.DoCommand(f"/bot ^botspawn {b.Name}")
                            await asyncio.sleep(pause)
                        await self.invite(b.Name)
                        await asyncio.sleep(0.8)
                g = self.Group
                if all(g and g.Member(b.Name) for b in self.Bots()):
                    break
        return self.Bots()

    async def buff_remove(self, who: "Spawn | int | None", slot: int) -> CommandResult:
        """Click a beneficial buff off yourself (None) or one of your bots, by its slot (Buff.Slot), as the buff window does."""
        cmd = pb.Command()
        cmd.buff_remove.spawn_id = 0 if who is None else (who if isinstance(who, int) else who.ID)
        cmd.buff_remove.slot = slot
        return await self.command(cmd)

    async def heal_hold(self, seconds: float) -> CommandResult:
        """No heal on yourself from bots for `seconds` (at most 600; 0 lifts it): a raid puller on a hate list before the main tank has its
        mob, since a heal on someone hated puts the healer on every hate list that has them. Bots skip you as a heal target, and their
        group heals while you're in reach."""
        cmd = pb.Command()
        cmd.heal_hold.seconds = max(0, min(600, int(math.ceil(seconds))))
        return await self.command(cmd)

    async def recover_corpses(self, zone: str = "", x: float = 0.0, y: float = 0.0, z: float = 0.0) -> CommandResult:
        """Have the server recover your corpses, as a GM would (server rule HeadlessClients:RecoverCorpses; refused, with why, when it's off):
        every corpse of yours, from wherever it lies, buried ones too, brought to your feet and given a 100% resurrection; loot them after.
        In `zone` at (x, y, z): moved there first (another zone: only the move, so call it again once you're in); empty and 0: where you
        stand. "no corpses to recover" when there are none."""
        cmd = pb.Command()
        cmd.recover_corpses.zone = zone
        cmd.recover_corpses.x, cmd.recover_corpses.y, cmd.recover_corpses.z = float(x), float(y), float(z)
        return await self.command(cmd)

    async def raid_invite(self, who: Spawn | str | None = None) -> CommandResult:
        """Invite into your raid (making one with you and your group if you have none), as the raid window's invite: a player who is
        ungrouped or leads a group (the group comes too), or a bot of yours (ungrouped or leading a bot group). A headless character
        accepts a guildmate's invite by itself. None: your target."""
        cmd = pb.Command()
        cmd.raid_invite.name = "" if who is None else (who if isinstance(who, str) else who.Name)
        return await self.command(cmd)

    async def raid_remove(self, who: Spawn | str | None = None) -> CommandResult:
        """Take a member out of the raid (the raid leader's right); None: leave the raid yourself."""
        cmd = pb.Command()
        cmd.raid_remove.name = "" if who is None else (who if isinstance(who, str) else who.Name)
        return await self.command(cmd)

    async def raid_move(self, who: Spawn | str, group: int | None) -> CommandResult:
        """Put a raid member in raid group 0-11, or in no group (None), as dragging a name in the raid window (the raid leader's right)."""
        cmd = pb.Command()
        cmd.raid_move.name = who if isinstance(who, str) else who.Name
        cmd.raid_move.group = 0xFFFFFFFF if group is None else group
        return await self.command(cmd)

    async def disband(self) -> CommandResult:
        """As /disband: removes your target from the group if you lead it, else leaves."""
        cmd = pb.Command()
        cmd.disband.SetInParent()
        return await self.command(cmd)

    def wait_zoned(self, timeout: float = 90) -> "asyncio.Task[ZoneChange]":
        """Wait for the next zone change to finish: ARRIVED or REFUSED ("TIMEOUT" if neither).

        It starts listening when called, so call it before the zoning can happen (e.g. in a death
        handler) and await it later; cancel() it if the zoning never starts. (A task, not a coroutine:
        one dropped unawaited, a death's respawn wait when the camp stops, a zone_to whose command
        raised, ends at its timeout instead of "coroutine was never awaited", about 500 a day.)
        """
        fut = asyncio.get_running_loop().create_future()
        self._zone_waiters.append(fut)

        async def wait() -> ZoneChange:
            try:
                return await asyncio.wait_for(fut, timeout)
            except asyncio.TimeoutError:
                return ZoneChange("TIMEOUT", "", 0, f"no zone change within {timeout:.0f}s")

        return asyncio.ensure_future(wait())

    async def zone_to(self, short_name: str, timeout: float | None = None, number: int = 0) -> ZoneChange:
        """Walk to this zone's zone line for a neighbouring zone (see Zone.Exits) and through it: the one
        with the shortest walk from here, or zone point `number` (a zone with several ways into another).

        Returns once you're in the new zone (ARRIVED), or why not (REFUSED, TIMEOUT). The timeout
        defaults to the walk to the nearest such zone line at your run speed (at least 5 minutes).
        """
        if timeout is None:
            me, zone = self._state.me, self.Zone
            far = [math.dist((me.x, me.y), (e.X if abs(e.X) < 999990 else me.x, e.Y if abs(e.Y) < 999990 else me.y))
                   for e in (zone.Exits if zone else ()) if e.Zone == short_name] if me else []
            timeout = max(300.0, self.walk_time(min(far), 60)) if far else 300.0
        done = self.wait_zoned(timeout)  # listening before we start walking
        cmd = pb.Command()
        cmd.zone_to.zone = short_name
        cmd.zone_to.number = number
        result = await self.command(cmd)
        if not result:
            done.cancel()
            return ZoneChange("REFUSED", short_name, 0, result.error)
        return await done

    async def gm_zone(self, short_name: str, timeout: float = 90) -> ZoneChange:
        """Zone with the GM command #zone (needs GM status) and wait until in the new zone."""
        fut = asyncio.get_running_loop().create_future()
        self._zone_waiters.append(fut)
        result = await self.say(f"#zone {short_name}")
        if not result:
            if fut in self._zone_waiters:  # (a lost connection clears the waiters itself)
                _drop(self._zone_waiters, fut)
            return ZoneChange("REFUSED", short_name, 0, result.error)
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return ZoneChange("TIMEOUT", short_name, 0, f"no zone change within {timeout:.0f}s")

    def walk_time(self, distance: float, margin: float = 30.0) -> float:
        """A timeout for walking `distance` units at your run speed: routes wind (half as far again
        as the straight line), plus `margin` seconds for doors, lifts and the start. With no speed
        known (rooted, or an older server) it assumes 10 units a second."""
        me = self._state.me
        speed = me.run_speed if me and me.run_speed > 0 else 10.0
        return margin + distance * 1.5 / max(speed, 3.0)

    def _pos(self) -> tuple[float, float, float]:
        me = self._state.me
        return (me.x, me.y, me.z) if me else (0.0, 0.0, 0.0)

    async def DoCommand(self, line: str) -> CommandResult:
        """Run an MQ2/EQ-style slash command, e.g. "/target id 123" or "/tell Eboola hi"."""
        word, _, rest = line.strip().partition(" ")
        word, rest = word.lower(), rest.strip()

        if word in self._commands:
            result = self._commands[word](rest)
            if inspect.isawaitable(result):
                result = await result
            return result if isinstance(result, CommandResult) else CommandResult(True)

        if word in _CHANNEL_COMMANDS:
            return await self.chat(_CHANNEL_COMMANDS[word], rest)
        if word in ("/tell", "/t", "/msg"):
            to, _, text = rest.partition(" ")
            return await self.tell(to, text.strip())
        if word == "/target":
            if rest.lower() in ("", "clear"):
                return await self.target(None)
            spawn = self.Spawn(rest)  # "id 123", "npc", a name, ... (MQ2 search syntax)
            return await self.target(spawn) if spawn else CommandResult(False, f"no spawn matches '{rest}'")
        if word == "/attack":
            if rest.lower() not in ("on", "off", ""):
                return CommandResult(False, "usage: /attack [on|off]")
            me = self.Me
            return await self.attack(rest.lower() == "on" if rest else not (me is not None and me.Combat))  # (bare: a toggle, as the client's)
        if word == "/hail":
            spawn = self.Spawn(rest) if rest else None
            if rest and spawn is None:
                return CommandResult(False, f"no spawn matches '{rest}'")
            return await self.hail(spawn)
        if word == "/jump":
            return await self.drive(jump=True)
        if word == "/sit":
            return await self.sit(rest.lower() != "off")
        if word == "/stand":
            return await self.stand()
        if word == "/duck":
            return await self.duck(rest.lower() != "off")
        if word == "/dzquit":
            return await self.dz_quit()
        if word == "/moveto":
            # MQ2 MoveUtils syntax: /moveto loc <y> <x> [z] | /moveto id <spawn id> | /moveto off
            parts = rest.split()
            if parts and parts[0].lower() == "off":
                return await self.stop()
            if len(parts) >= 3 and parts[0].lower() == "loc":
                try:
                    y, x = float(parts[1]), float(parts[2])
                    z = float(parts[3]) if len(parts) > 3 else None
                except ValueError:
                    return CommandResult(False, "usage: /moveto loc <y> <x> [z]")
                return await self.moveto(x, y, z)
            if len(parts) == 2 and parts[0].lower() == "id":
                spawn = self.Spawn(f"id {parts[1]}")
                if not spawn:
                    return CommandResult(False, f"no spawn with id {parts[1]}")
                return await self.moveto(spawn.X, spawn.Y, spawn.Z)
            return CommandResult(False, "usage: /moveto loc <y> <x> [z] | /moveto id <n> | /moveto off")
        if word == "/invite":
            return await self.invite(rest or None)
        if word == "/face":
            # /face (your target) | /face id <n> | /face <spawn search>
            if not rest:
                return await self.face()
            spawn = self.Spawn(rest)
            return await self.face(spawn) if spawn else CommandResult(False, f"no spawn matches '{rest}'")
        if word == "/cast":
            # /cast <gem number> | /cast "Spell Name"
            what = rest.strip().strip('"')
            if not what:
                return CommandResult(False, "usage: /cast <gem> | /cast \"Spell Name\"")
            return await self.cast(int(what) if what.isdigit() else what)
        if word == "/pet":
            return await self.pet(rest)
        if word in ("/disc", "/discipline") and rest.strip().isdigit():
            return await self.discipline(int(rest))
        if word == "/doability":
            return await self.ability(int(rest) if rest.strip().isdigit() else rest)
        if word == "/stopcast":
            return await self.stopcast()
        if word == "/memspell":
            # /memspell <gem> "Spell Name"
            gem, _, name = rest.partition(" ")
            if not gem.isdigit() or not name.strip():
                return CommandResult(False, "usage: /memspell <gem> \"Spell Name\"")
            return await self.memorize(int(gem), name.strip().strip('"'))
        if word in ("/consider", "/con"):
            spawn = self.Spawn(rest) if rest else self.Target
            if not spawn:
                return CommandResult(False, "nothing to consider")
            con = await self.consider(spawn)
            return CommandResult(True) if con else CommandResult(False, "no answer")
        if word == "/loot":
            corpse = self.Spawn(f"corpse {rest}".strip()) if rest or not self.Target else self.Target
            if not corpse:
                return CommandResult(False, "no corpse to loot")
            res = await self.loot(corpse)
            return CommandResult(res.ok, res.Error)
        if word in ("/travelto", "/zoneto"):
            # MQ2's /travelto, one zone hop: walk through the zone line to a neighbouring zone
            if not rest:
                return CommandResult(False, "usage: /travelto <zone short name>")
            change = await self.zone_to(rest.split()[0])
            return CommandResult(change.Status == "ARRIVED", change.Detail if change.Status != "ARRIVED" else "")
        if word == "/disband":
            return await self.disband()
        if word == "/bot":
            # EQEmu bot commands are typed as ^command in say
            return await self.say(rest if rest.startswith("^") else f"^{rest}")
        return CommandResult(False, f"unsupported command {word}")

    # ---- plugins ----

    def register_command(self, name: str, handler: Callable) -> None:
        """Add a slash command for DoCommand: handler(rest_of_line), sync or async."""
        if not name.startswith("/"):
            raise ValueError("command names start with /")
        self._commands[name.lower()] = handler

    def register_tlo(self, name: str, getter: Callable[[], Any]) -> None:
        """Add a Top-Level Object, read with bot.TLO(name)."""
        self._tlos[name] = getter

    def TLO(self, name: str) -> Any:
        getter = self._tlos.get(name)
        return getter() if getter else None

    async def run(self, plugins: list[MQPlugin] | str | None = None, frame_ms: int = 100) -> None:
        """Run plugins until the bot disconnects: on_load, then on_frame every frame, then on_clean.

        plugins may be a list of MQPlugin instances or a directory to load them from.
        """
        if isinstance(plugins, str):
            plugins = load_plugins(plugins, self)
        plugins = plugins or []

        for p in plugins:
            await self._call(p.on_load)
        try:
            loop = asyncio.get_running_loop()
            while self.connected:
                started = loop.time()
                for p in plugins:
                    await self._call(p.on_frame)
                await asyncio.sleep(max(0.0, frame_ms / 1000 - (loop.time() - started)))
        finally:
            for p in plugins:
                await self._call(p.on_clean)

    # ---- events ----

    def _wake_waiters(self, changes: list) -> None:
        keep = []
        for pred, fut in self._frame_waiters:
            if fut.done():
                continue
            try:
                hit = pred(changes)
            except Exception as e:  # noqa: BLE001
                fut.set_exception(e)
                continue
            if hit:
                fut.set_result(hit)
            else:
                keep.append((pred, fut))
        self._frame_waiters = keep

    async def wait_for(self, predicate: Callable[[list], object], timeout: float | None = None):
        """Wait until predicate(changes) is true for a frame (changes: StateMirror.apply's list; the TLOs are the new frame's when it runs),
        instead of polling: e.g. wait_for(lambda ch: any(k == "hater_added" for k, _ in ch), 5). Returns its value, None on a timeout or a
        disconnect. The predicate is also tried once now, with no changes."""
        try:
            now = predicate([])
        except Exception:  # noqa: BLE001
            now = None
        if now:
            return now
        fut = asyncio.get_running_loop().create_future()
        self._frame_waiters.append((predicate, fut))
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            return None
        finally:
            if not fut.done():
                fut.cancel()

    def on(self, kind: str) -> Callable:
        """Register a handler: "chat" gets a Chat, "message" a Message, "line" every line, "move" a MoveResult,
        "zone" a ZoneChange, "death" a Death (yours), "skill" a SkillUp (also a line, as the client prints it), "state" each frame's
        changes (a list of (kind, spawn id): hater_added, hater_removed, spawn_added, spawn_removed, target, zone, bots, inventory)."""
        if kind not in self._handlers:
            raise ValueError(f"unknown event kind {kind!r}; use one of {sorted(self._handlers)}")

        def register(fn: Callable) -> Callable:
            self._handlers[kind].append(fn)
            return fn

        return register

    def off(self, kind: str, fn: Callable) -> None:
        """Unregister a handler added with on()."""
        if fn in self._handlers.get(kind, []):
            self._handlers[kind].remove(fn)

    def event(self, pattern: str) -> Callable:
        """MQ2 #event: @bot.event("#1# tells you, '#2#'") is called with the captures."""
        compiled = EventPattern(pattern)

        def register(fn: Callable) -> Callable:
            self._patterns.append((compiled, fn))
            return fn

        return register

    async def _call(self, fn: Callable, *args: Any) -> None:
        try:
            result = fn(*args)
            if inspect.isawaitable(result):
                await result
        except Exception:
            log.exception("event handler %r failed", fn)

    async def _zone_done(self, change: ZoneChange) -> None:
        if change.Status != "LEAVING":
            waiters, self._zone_waiters = self._zone_waiters, []
            for fut in waiters:
                if not fut.done():
                    fut.set_result(change)
        for fn in self._handlers["zone"]:
            await self._call(fn, change)

    async def _dispatch_event(self, event: pb.GameEvent) -> None:
        kind = event.WhichOneof("event")
        if kind == "consider":
            c = event.consider
            spawn = self._state.spawns.get(c.spawn_id)  # the reply's HP fields aren't filled in for NPCs
            con = Consider(c.spawn_id, CON_COLORS.get(c.color, str(c.color)), FACTIONS.get(c.faction, str(c.faction)),
                           spawn.hp_pct if spawn else 0)
            for fut in self._consider_waiters.pop(c.spawn_id, []):
                if not fut.done():
                    fut.set_result(con)
            return
        if kind == "merchant":
            mv = event.merchant
            merchant = Merchant(mv.npc_id, tuple(Item.from_pb(i) for i in mv.items), mv.parcel_merchant,
                                tuple(Parcel(p.slot, p.item_id, p.name, p.quantity, getattr(p, "from"), p.note, p.sent)
                                      for p in mv.parcels))
            if mv.open:
                for fut in self._merchant_waiters.pop(mv.npc_id, []):
                    if not fut.done():
                        fut.set_result(merchant)
            return
        if kind == "loot":
            lt = event.loot
            res = LootResult(lt.corpse_id, lt.ok, lt.error, tuple(lt.items), lt.platinum, lt.gold, lt.silver, lt.copper,
                             tuple(lt.left))
            for fut in self._loot_waiters.pop(lt.corpse_id, []):
                if not fut.done():
                    fut.set_result(res)
            return
        if kind == "pickpocket":
            pp = event.pickpocket
            res = PickPocket(pp.spawn_id, PICKPOCKET_RESULTS.get(pp.result, "nothing"), pp.coin, pp.item, pp.skill, pp.caught)
            for fut in self._pick_waiters.pop(pp.spawn_id, []):
                if not fut.done():
                    fut.set_result(res)
            return
        if kind == "skill":
            sk = event.skill
            up = SkillUp(sk.skill_id, sk.name, sk.value)
            for fn in self._handlers["skill"]:
                await self._call(fn, up)
            for fn in self._handlers["line"]:  # as the client prints it, for #event and line watchers
                await self._call(fn, up.Line)
            for pattern, fn in self._patterns:
                captures = pattern.match(up.Line)
                if captures is not None:
                    await self._call(fn, *captures)
            return
        if kind == "death":
            d = event.death
            death = Death(d.killer, d.corpse_id, d.spell_id, d.damage)
            for fn in self._handlers["death"]:
                await self._call(fn, death)
            return
        if kind == "zone":
            z = event.zone
            status = pb.ZoneStatus.Name(z.status).removeprefix("ZONE_")
            if status == "LEAVING":
                self._zoning = True
            await self._zone_done(ZoneChange(status, z.zone, z.zone_id, z.detail))
            return
        if kind == "move" and event.move.plan_only:
            m = event.move
            plan = (m.route_length, m.swim_length) if m.status == pb.MOVE_ARRIVED else None
            self._plan_path = [(p.x, p.y, p.z) for p in m.path]  # (route_path reads it: the walk's points)
            waiters, self._plan_waiters = self._plan_waiters, []
            for fut in waiters:
                if not fut.done():
                    fut.set_result(plan)
            return
        if kind == "move":
            m = event.move
            nav = tuple(NavNote(n.kind, (n.x, n.y, n.z), (n.to_x, n.to_y, n.to_z), (n.closest_x, n.closest_y, n.closest_z))
                        for n in m.nav)
            done = MoveResult(pb.MoveStatus.Name(m.status).removeprefix("MOVE_"), m.x, m.y, m.z, Nav=nav)
            waiters, self._move_waiters = self._move_waiters, []
            stale = False
            for fut in waiters:
                if done.Status == "STOPPED" and id(fut) in self._skip_stop:
                    self._skip_stop.discard(id(fut))  # (the walk this one replaced: not its end)
                    self._move_waiters.append(fut)
                    stale = True
                    continue
                self._skip_stop.discard(id(fut))
                if not fut.done():
                    fut.set_result(done)
            self._walking = stale  # (the new walk goes on after the old one's stop)
            for fn in self._handlers["move"]:
                await self._call(fn, done)
            return
        if kind == "chat":
            item = render_chat(event.chat)
            handlers = self._handlers["chat"]
        elif kind == "message":
            item = render_message(event.message, self._eqstr)
            handlers = self._handlers["message"]
        else:
            return

        for fn in handlers:
            await self._call(fn, item)
        for fn in self._handlers["line"]:
            await self._call(fn, item.Line)
        for pattern, fn in self._patterns:
            captures = pattern.match(item.Line)
            if captures is not None:
                await self._call(fn, *captures)


async def connect(host: str, port: int, token: str, character: str, eqstr: str | None = None, timeout: float = 60) -> Bot:
    """Log a headless character in and return it once its first snapshot has arrived.

    eqstr: path to your client's eqstr_us.txt, to render messages sent as string ids
    (or set EQMQ_EQSTR).
    """
    bot = Bot(ProtobufNetworkClient(host, port), token, character, eqstr)
    await bot.start(timeout)
    return bot
