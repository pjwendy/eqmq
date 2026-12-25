"""MQ2-style Top-Level Objects: frozen, read-only views of game state.

Names follow MacroQuest (vocabulary only, no MQ2 code). Coordinates are in-game: Loc prints
"Y, X, Z" the way /loc does.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .proto import headless_pb2 as pb

# why one of our bots didn't cast (Spawn.BotSkip, the server's Bot::NoteSkip)
BOT_SKIPS = {0: "", 1: "incapacitated", 2: "held", 3: "catching up", 4: "no mana", 5: "out of range", 6: "no line of sight", 7: "recast",
             8: "no reagents", 9: "would pull aggro", 10: "busy", 11: "silenced"}
_SPAWN_TYPES = {
    pb.SPAWN_TYPE_PLAYER: "PC",
    pb.SPAWN_TYPE_NPC: "NPC",
    pb.SPAWN_TYPE_BOT: "Bot",
    pb.SPAWN_TYPE_PLAYER_CORPSE: "Corpse",
    pb.SPAWN_TYPE_NPC_CORPSE: "Corpse",
}


def _pct(cur: int, mx: int) -> int:
    return int(cur * 100 / mx) if mx > 0 else 0


# con colours and faction standings, as the client names them
def spawn_type(s) -> str:
    """A spawn message's Type as Spawn has it: PC, NPC, Pet (an NPC with an owner), Bot, Corpse."""
    t = _SPAWN_TYPES.get(s.type, "Unknown")
    return "Pet" if t == "NPC" and s.owner_id else t


CON_COLORS = {2: "green", 4: "blue", 6: "grey", 10: "white", 13: "red", 15: "yellow", 18: "lightblue", 20: "white"}
# (the consider packet's faction as the client numbers it, not the server's FACTION_VALUE: the server swaps the four below indifferent
# before sending (zone/client_packet.cpp Handle_OP_Consider: apprehensive goes out as 9, dubious as 8, threatening as 7, scowls as 6). Read
# as the server's numbers until 16 Dec 2026, every apprehensive NPC was "scowls": Dugroz, apprehensive (-90, -30) to eq1's leaders, refused
# every Key to Charasis hand-in, and Drusella Sathir's raid waited; truly KOS named were "apprehensive" and never pulled)
FACTIONS = {1: "ally", 2: "warmly", 3: "kindly", 4: "amiable", 5: "indifferent", 6: "scowls",
            7: "threatening", 8: "dubious", 9: "apprehensive"}


@dataclass(frozen=True)
class Gem:
    Slot: int        # 1-based, as /cast 1 and MQ2's Me.Gem[1]
    ID: int
    Name: str
    Ready: bool      # not refreshing, not casting, not memorising


@dataclass(frozen=True)
class Buff:
    ID: int
    Name: str
    Ticks: int       # 6-second ticks left; -1 permanent
    Slot: int = -1   # its slot in the buff window, 0 first (a dispel takes the first it can; a new buff goes in the first free one)

    @property
    def Duration(self) -> float:
        """Seconds left (inf if permanent)."""
        return math.inf if self.Ticks < 0 else self.Ticks * 6.0


@dataclass(frozen=True)
class BookSpell:
    ID: int
    Name: str
    Level: int
    Slot: int = 0  # its page in the book


# EQ inventory slots (RoF2 numbering, as the server uses)
WORN_SLOTS = {"charm": 0, "ear1": 1, "head": 2, "face": 3, "ear2": 4, "neck": 5, "shoulders": 6, "arms": 7,
              "back": 8, "wrist1": 9, "wrist2": 10, "range": 11, "hands": 12, "primary": 13, "secondary": 14,
              "finger1": 15, "finger2": 16, "chest": 17, "legs": 18, "feet": 19, "waist": 20, "powersource": 21,
              "ammo": 22}
GENERAL_SLOTS = tuple(range(23, 33))  # the ten top-level bag slots
CURSOR_SLOT = 33
WORLD_SLOT = 4000        # the first slot of a world container (a forge, an oven): its items go to WORLD_SLOT + 0 ...
WORLD_CONTAINER = 1000   # combine()'s container_slot for the world container opened
BAG_SLOTS_BEGIN = 4010                 # general bag contents: 4010 + (general slot - 23) * 200 + index
BANK_SLOTS = tuple(range(2000, 2024))  # the bank's 24 slots (use them next to a banker)
BANK_BAGS_BEGIN = 6210                 # bank bag contents: 6210 + (bank slot - 2000) * 200 + index
# (the server's numbering: 200 per bag; carried bags 4010-6009, the cursor's bag 6010-6209)


AUGMENT_TYPE = 54  # EQ::item::ItemTypeAugmentation


@dataclass(frozen=True)
class Item:
    Slot: int
    ID: int
    Name: str
    Charges: int
    Container: bool
    AC: int = 0
    HP: int = 0
    Mana: int = 0
    Endurance: int = 0
    STR: int = 0
    STA: int = 0
    AGI: int = 0
    DEX: int = 0
    WIS: int = 0
    INT: int = 0
    CHA: int = 0
    Damage: int = 0
    Delay: int = 0
    Slots: int = 0        # bitmask of worn slots it fits
    ReqLevel: int = 0
    Weight: float = 0.0
    Price: int = 0        # copper: its value, or for a merchant's item what it costs
    NoDrop: bool = False
    Lore: bool = False
    Magic: bool = False
    BagSlots: int = 0
    BagSize: int = 0
    ItemType: int = 0
    Usable: bool = False  # its holder (you, or the bot wearing it) can wear it at its level
    Classes: int = 0      # bitmask: bit (class - 1)
    Races: int = 0        # bitmask of EQ race bits (see RaceBit on Me / BotGear)
    ScrollSpell: int = 0  # a spell scroll: the spell it teaches
    ScrollLevel: int = 0  # ... the level your class learns it (0: not your class)
    BagWR: int = 0        # containers: weight reduction, percent
    BagType: int = 0      # containers: EQ bag type (0-8 storage; 9 and up tradeskill: mixing bowl, forge...)
    AugType: int = 0      # an augment: the socket types it fits, a bitmask (bit n-1: socket type n); 0 for anything else
    AugRestrict: int = 0  # an augment: what it may go in (0 anything, 1 armour, 2 weapons, 3 one-handed, 4 two-handed ...)
    AugDistiller: int = 0  # an augment: the item id of the distiller that removes it whole (0: none needed)
    AugSockets: tuple = ()  # an item with sockets: the type of each of the six (0: none there)
    Augs: tuple = ()      # ... and the item id in each (0: empty); () when none is in

    @property
    def IsAugment(self) -> bool:
        return self.AugType != 0 or self.ItemType == 54

    def FreeSockets(self) -> list[int]:
        """Indexes (0-5) of the sockets with nothing in them."""
        return [n for n, t in enumerate(self.AugSockets) if t and not (n < len(self.Augs) and self.Augs[n])]

    @property
    def StorageBag(self) -> bool:
        """A container for carrying things (a bag, pouch, backpack, chest, quiver), not a tradeskill one."""
        return self.Container and self.BagType <= 8

    @property
    def Banked(self) -> bool:
        return 2000 <= self.Slot <= 2023 or BANK_BAGS_BEGIN <= self.Slot < BANK_BAGS_BEGIN + 24 * 200

    def UsableBy(self, class_id: int, race_bit: int, level: int) -> bool:
        """Whether someone of this class, race and level could wear it."""
        return bool(self.Slots) and bool(self.Classes & (1 << (class_id - 1))) and             bool(self.Races & race_bit) and self.ReqLevel <= level

    @property
    def Worn(self) -> bool:
        return 0 <= self.Slot <= 22

    def Fits(self, slot: int) -> bool:
        """Can it be worn in this slot? Never an augment: its slots are the items it goes into, not where it's worn (no client equips
        one; the guild's leaders and bots wore Bluegreen Rocks on their fingers until 9 Nov)."""
        return self.ItemType != AUGMENT_TYPE and bool(self.Slots & (1 << slot))

    @staticmethod
    def from_pb(i: pb.Item) -> "Item":
        return Item(i.slot, i.item_id, i.name, i.charges, i.container, i.ac, i.hp, i.mana, i.endurance, i.str,
                    i.sta, i.agi, i.dex, i.wis, getattr(i, "int"), i.cha, i.damage, i.delay, i.slots, i.req_level,
                    i.weight, i.price, i.no_drop, i.lore, i.magic, i.bag_slots, i.bag_size, i.item_type, i.usable,
                    i.classes, i.races, i.scroll_spell, i.scroll_level, i.bag_wr, i.bag_type,
                    i.aug_type, i.aug_restrict, i.aug_distiller, tuple(i.aug_sockets), tuple(i.augs))


@dataclass(frozen=True)
class Resists:
    """Resists now (base, gear, buffs, AAs), as the inventory window shows them."""
    Magic: int = 0
    Cold: int = 0
    Fire: int = 0
    Poison: int = 0
    Disease: int = 0

    @staticmethod
    def from_pb(r: pb.Resists) -> "Resists":
        return Resists(r.magic, r.cold, r.fire, r.poison, r.disease)


NO_RESISTS = Resists()  # (a default for fields declared after a field named Resists, which hides the class in the class body)


@dataclass(frozen=True)
class BotGear:
    """One of your EQEmu bots and what it wears (Item.Slot is the worn slot)."""
    ID: int
    Name: str
    ClassID: int
    RaceID: int
    Level: int
    RaceBit: int
    Equipment: tuple = ()
    Resists: Resists = Resists()
    Buffs: tuple = ()  # Buff, what is on it now, with slots
    GearResists: Resists = NO_RESISTS  # without its buffs: base, gear, AAs (all zero from an older server)

    def Worn(self, slot: int) -> "Item | None":
        return next((i for i in self.Equipment if i.Slot == slot), None)

    @staticmethod
    def from_pb(b: pb.BotGear) -> "BotGear":
        return BotGear(b.spawn_id, b.name, b.class_id, b.race_id, b.level, b.race_bit,
                       tuple(Item.from_pb(i) for i in b.equipment), Resists.from_pb(b.resists),
                       tuple(Buff(x.spell_id, x.name, x.ticks, x.slot) for x in b.buffs), Resists.from_pb(b.gear_resists))


@dataclass(frozen=True)
class Spawn:
    ID: int
    Name: str
    Type: str          # "PC", "NPC", "Pet", "Bot", "Corpse"
    Level: int
    ClassID: int
    RaceID: int
    X: float
    Y: float
    Z: float
    Heading: float
    PctHPs: int
    OwnerID: int
    Headless: bool
    TargetID: int = 0  # who it has targeted; for an NPC in combat, who it's hitting
    PctMana: int = 0   # 0 for spawns without mana
    Gender: int = 0    # 0 male, 1 female, 2 neutral (the model to draw)
    Primary: int = 0   # the model of what it holds in its primary hand (IT<n>), 0 if none
    Secondary: int = 0  # the same for its secondary hand
    CastingID: int = 0  # the spell it is casting, 0 if none
    Status: int = 0     # bits: 1 mezzed, 2 rooted, 4 stunned, 8 feared or fleeing, 16 charmed, 32 in water
    AggroRange: float = 0.0   # an NPC: the radius it notices you in (0: it never aggros)
    AssistRange: float = 0.0  # an NPC: the radius in which it calls others to help
    Aggro: int = 0            # an NPC with an aggro range: bits 1 hostile on sight (KOS), 2 may aggro (threatening), 4 aggros even a character it cons grey to
    Buffs: tuple = ()         # an NPC that is fighting (or has us on its hate list): the spells on it (Buff), our slows, roots, mezzes and damage over time
    BotSkip: int = 0          # one of our own bots: why its AI last didn't cast, in the last 3 s (BOT_SKIPS; 0 nothing refused)
    BotSkipType: int = 0      # one of our own bots: the bot spell type it refused (1 regular heal, ...; 65535: not a spell's reason)
    Loot: int = 0             # an NPC's corpse: 1 ours to loot, 2 another group's kill (the server refuses it: "you can't loot it right now"); 0 can't tell
    PlayerCorpse: bool = False  # a corpse that was a player's (Type "Corpse" for both: a player's or an NPC's)
    _me_x: float = 0.0
    _me_y: float = 0.0
    _me_z: float = 0.0

    @property
    def CleanName(self) -> str:
        return self.Name

    @property
    def Casting(self) -> bool:
        return self.CastingID != 0

    @property
    def Mezzed(self) -> bool:
        return bool(self.Status & 1)

    @property
    def Rooted(self) -> bool:
        return bool(self.Status & 2)

    @property
    def Stunned(self) -> bool:
        return bool(self.Status & 4)

    @property
    def Feared(self) -> bool:
        return bool(self.Status & 8)

    @property
    def Charmed(self) -> bool:
        return bool(self.Status & 16)

    @property
    def InWater(self) -> bool:
        """In water (the server's water map at its position: swimming)."""
        return bool(self.Status & 32)

    @property
    def KOS(self) -> bool:
        """Hostile on sight to you (its faction toward you scowls): it attacks when it notices you, unless it cons grey to you and isn't one that aggros grey."""
        return bool(self.Aggro & 1)

    @property
    def MayAggro(self) -> bool:
        """Its faction toward you is threatening: a quarter chance each time it looks."""
        return bool(self.Aggro & 2)

    @property
    def AggrosGrey(self) -> bool:
        """It aggros you even when you con grey to it (always-aggro, undead, or at the level the server's aggro rules ignore con from)."""
        return bool(self.Aggro & 4)

    def WillAggro(self, my_level: int, invisible: bool = False) -> bool:
        """It would aggro you if you came within AggroRange, by the server's rules as far as the spawn tells: hostile to you, not blind to you
        (invisible), and either not grey to you or one that aggros grey. A 'threatening' one is not counted (it is a chance, MayAggro)."""
        if invisible or not (self.Aggro & 1) or self.AggroRange <= 0:
            return False
        grey = my_level > 15 and self.Level <= my_level - int((my_level + 5) / 3) or (my_level <= 15 and self.Level - my_level <= -6)
        return not grey or self.AggrosGrey

    @property
    def Loc(self) -> str:
        return f"{self.Y:.2f}, {self.X:.2f}, {self.Z:.2f}"

    @property
    def Distance(self) -> float:
        """2D distance from you, as MQ2's Spawn.Distance."""
        return math.hypot(self.X - self._me_x, self.Y - self._me_y)

    @property
    def Distance3D(self) -> float:
        return math.dist((self.X, self.Y, self.Z), (self._me_x, self._me_y, self._me_z))

    @staticmethod
    def from_pb(s: pb.Spawn, me_x: float, me_y: float, me_z: float) -> "Spawn":
        type_name = spawn_type(s)
        # (built straight into its __dict__: the frozen dataclass's __init__ sets each field through object.__setattr__, and building the
        # spawns of 36 leaders' zones four times a second was a quarter of a runner's CPU, 26 Nov; the same object, field for field)
        t = object.__new__(Spawn)
        t.__dict__.update(
            ID=s.id, Name=s.name, Type=type_name, Level=s.level, ClassID=s.class_id,
            RaceID=s.race_id, X=s.x, Y=s.y, Z=s.z, Heading=s.heading, PctHPs=s.hp_pct,
            OwnerID=s.owner_id, Headless=s.headless, TargetID=s.target_id, PctMana=s.mana_pct, Gender=s.gender, Primary=s.primary, Secondary=s.secondary, CastingID=s.casting_spell_id, Status=s.status, AggroRange=s.aggro_range, AssistRange=s.assist_range, Aggro=s.aggro, Buffs=tuple(Buff(b.spell_id, b.name, b.ticks, b.slot) for b in s.buffs) if s.buffs else (), BotSkip=getattr(s, 'bot_skip', 0), BotSkipType=getattr(s, 'bot_skip_spell_type', 0), Loot=getattr(s, 'loot', 0), PlayerCorpse=s.type == pb.SPAWN_TYPE_PLAYER_CORPSE, _me_x=me_x, _me_y=me_y, _me_z=me_z,
        )
        return t


@dataclass(frozen=True)
class Expedition:
    """The expedition (dynamic zone) you are a member of: an instance of `Zone` a quest made for its members (CreateExpedition). In its
    zone, Zone.InstanceID is InstanceID. bot.dz_quit() leaves it, as /dzquit."""
    ID: int
    Name: str
    Zone: str            # its zone's short name
    ZoneID: int
    InstanceID: int
    Leader: str
    Members: tuple = ()  # every member's name, yours too (clients only: bots aren't members)
    SecondsLeft: int = 0  # till the instance ends (its members are then moved to the safe return)
    Locked: bool = False  # no new members
    MinPlayers: int = 0
    MaxPlayers: int = 0

    @staticmethod
    def from_pb(e) -> "Expedition":
        return Expedition(ID=e.id, Name=e.name, Zone=e.zone, ZoneID=e.zone_id, InstanceID=e.instance_id, Leader=e.leader,
                          Members=tuple(e.members), SecondsLeft=e.seconds_left, Locked=e.locked, MinPlayers=e.min_players,
                          MaxPlayers=e.max_players)


@dataclass(frozen=True)
class Lockout:
    """An expedition lockout not yet run out, as /dzlistlockouts: Event "Replay Timer" (Replay) is the expedition's own."""
    Expedition: str
    Event: str
    SecondsLeft: int
    Replay: bool = False


TASK_TYPES = {0: "task", 1: "shared", 2: "quest"}
STEP_TYPES = {1: "deliver", 2: "kill", 3: "loot", 4: "speak", 5: "explore", 6: "tradeskill", 7: "fish", 8: "forage", 9: "cast",
              10: "skill", 11: "touch", 13: "collect", 100: "coin"}
STEP_HIDDEN, STEP_ACTIVE, STEP_DONE = 0, 1, 2


@dataclass(frozen=True)
class TaskOffer:
    """A task an NPC's task selector offers you (the task window's list): bot.task_accept(TaskID) takes it, within 60 of the NPC. A shared
    task (Type 1) takes your group or raid in, as the server checks it (members MinPlayers-MaxPlayers, their levels and lockouts)."""
    TaskID: int
    Title: str
    NpcID: int           # the offering NPC's spawn id
    Npc: str
    Type: int = 0        # 0 a task (solo), 1 shared, 2 a quest (TASK_TYPES)
    MinPlayers: int = 0
    MaxPlayers: int = 0
    MinLevel: int = 0
    MaxLevel: int = 0


@dataclass(frozen=True)
class TaskStep:
    """One step (activity) of a task you hold, as the task window shows it. The next Step's open when every one of this Step is done."""
    ActivityID: int
    Step: int
    Type: int            # STEP_TYPES: 1 deliver, 2 kill, 3 loot, 4 speak, 5 explore, 11 touch (a zone entered, a switch clicked), ...
    State: int           # STEP_HIDDEN (not open yet), STEP_ACTIVE, STEP_DONE
    Done: int
    Goal: int
    Target: str = ""     # the NPC or place named
    Description: str = ""
    Items: str = ""      # the items asked (names)
    Npcs: str = ""       # the NPCs that count: '|'-separated names (underscores for spaces) or ids
    ItemIDs: str = ""    # the item ids that count, '|'-separated
    ZoneIDs: tuple = ()  # the zones it counts in (empty: any)
    ZoneVersion: int = -1
    Optional: bool = False
    DzSwitchID: int = 0
    Area: "tuple | None" = None  # an explore step's box: (min_x, min_y, min_z, max_x, max_y, max_z)

    @property
    def Kind(self) -> str:
        return STEP_TYPES.get(self.Type, str(self.Type))

    @property
    def Active(self) -> bool:
        return self.State == STEP_ACTIVE

    @property
    def Complete(self) -> bool:
        return self.State == STEP_DONE

    @staticmethod
    def from_pb(s) -> "TaskStep":
        return TaskStep(ActivityID=s.activity_id, Step=s.step, Type=s.type, State=s.state, Done=s.done, Goal=s.goal, Target=s.target,
                        Description=s.description, Items=s.items, Npcs=s.npcs, ItemIDs=s.item_ids, ZoneIDs=tuple(s.zone_ids),
                        ZoneVersion=s.zone_version, Optional=s.optional, DzSwitchID=s.dz_switch_id,
                        Area=(s.min_x, s.min_y, s.min_z, s.max_x, s.max_y, s.max_z) if s.has_area else None)


@dataclass(frozen=True)
class Task:
    """A task you hold (solo, shared or a quest) and its steps. It ends when its last required step is done (the server rewards it then)."""
    TaskID: int
    Title: str
    Type: int = 0         # TASK_TYPES
    SecondsLeft: int = -1  # -1: no time limit
    Steps: tuple = ()     # TaskStep
    Description: str = ""

    @property
    def Open(self) -> tuple:
        """The steps to do now: active and not optional."""
        return tuple(s for s in self.Steps if s.Active and not s.Optional)

    @staticmethod
    def from_pb(t) -> "Task":
        return Task(TaskID=t.task_id, Title=t.title, Type=t.type, SecondsLeft=t.seconds_left,
                    Steps=tuple(TaskStep.from_pb(s) for s in t.steps), Description=t.description)


@dataclass(frozen=True)
class Me:
    ID: int
    Name: str
    Level: int
    ClassID: int
    RaceID: int
    CurrentHPs: int
    MaxHPs: int
    CurrentMana: int
    MaxMana: int
    CurrentEndurance: int
    MaxEndurance: int
    X: float
    Y: float
    Z: float
    Heading: float
    TargetID: int
    Sitting: bool
    Combat: bool       # auto-attack on
    CastingID: int     # 0 if not casting
    Gems: tuple = ()   # Gem, by slot
    Buffs: tuple = ()  # Buff
    Platinum: int = 0
    Gold: int = 0
    Silver: int = 0
    Copper: int = 0
    Haters: tuple = ()  # spawn ids of NPCs with you on their hate list
    Weight: int = 0     # carried weight
    Capacity: int = 0   # carry more than this (your STR) and you're encumbered
    RaceBit: int = 0    # your bit in Item.Races
    ExpPct: float = 0.0     # progress through your level, 0-100 (MQ2 Me.PctExp)
    AAExpPct: float = 0.0   # progress to your next AA point, 0-100 (MQ2 Me.PctAAExp)
    AAPoints: int = 0       # unspent AA points
    AASplit: int = 0        # share of experience going to AA, 0-100
    RunSpeed: float = 0.0   # how fast a walk goes now, units per second (0: rooted, or an older server)
    Disciplines: tuple = () # spell ids of the disciplines you know (bot.discipline())
    GameHour: int = 0       # the zone's EQ hour, 1-24 (0: an older server); an EQ hour is 3 real minutes
    Air: int = 0            # seconds of air left under water (full whenever you can breathe; at none you drown)
    MaxAir: int = 0         # seconds of air at most (Stamina, Lung Capacity)
    InWater: bool = False   # in water (the server's water map at our position: swimming, head above or under)
    Mounted: bool = False   # on a mount (a horse, a drogmor): the server moves us at its speed; it meditates as sitting
    BankMoney: int = 0      # the coin in our bank, in copper (bot.bank_coin moves it, beside a banker)
    Gender: int = 0         # 0 male, 1 female, 2 neutral
    Resists: Resists = Resists()  # magic, cold, fire, poison, disease now
    GearResists: Resists = NO_RESISTS  # the same without our buffs: base, gear, AAs (all zero from an older server)
    Expedition: "Expedition | None" = None  # the expedition you are a member of (None: none, or an older server)
    Lockouts: tuple = ()    # Lockout, your expedition lockouts not yet run out
    Ducking: bool = False   # crouched (bot.duck())
    TaskOffers: tuple = ()  # TaskOffer, the last task selector's offers to you until one is accepted (bot.task_accept)
    Tasks: tuple = ()       # Task, the tasks you hold

    @property
    def Night(self) -> bool:
        """EQ night, 21:00 to 7:00 (when the night spawns of Kithicor and others are up)."""
        return bool(self.GameHour) and (self.GameHour >= 21 or self.GameHour < 7)

    @property
    def PctHPs(self) -> int:
        return _pct(self.CurrentHPs, self.MaxHPs)

    @property
    def PctMana(self) -> int:
        return _pct(self.CurrentMana, self.MaxMana)

    @property
    def PctEndurance(self) -> int:
        return _pct(self.CurrentEndurance, self.MaxEndurance)

    @property
    def Standing(self) -> bool:
        return not self.Sitting

    @property
    def Casting(self) -> bool:
        return self.CastingID != 0

    def Gem(self, n: int | str) -> Gem | None:
        """Gem n (1-based), or the gem holding a spell by name (case-insensitive)."""
        for g in self.Gems:
            if (isinstance(n, int) and g.Slot == n) or (isinstance(n, str) and g.Name.lower() == n.lower()):
                return g
        return None

    def Buff(self, name: str) -> Buff | None:
        """Your buff whose name contains `name` (case-insensitive)."""
        return next((b for b in self.Buffs if name.lower() in b.Name.lower()), None)

    @property
    def Encumbered(self) -> bool:
        return self.Capacity > 0 and self.Weight > self.Capacity

    @property
    def Engaged(self) -> bool:
        """In combat: some NPC has you on its hate list."""
        return bool(self.Haters)

    @property
    def Money(self) -> int:
        """All carried coin, in copper."""
        return ((self.Platinum * 10 + self.Gold) * 10 + self.Silver) * 10 + self.Copper

    @property
    def Loc(self) -> str:
        return f"{self.Y:.2f}, {self.X:.2f}, {self.Z:.2f}"

    @staticmethod
    def from_pb(m: pb.Self) -> "Me":
        return Me(
            ID=m.spawn_id, Name=m.name, Level=m.level, ClassID=m.class_id, RaceID=m.race_id, Gender=m.gender,
            CurrentHPs=m.hp, MaxHPs=m.max_hp, CurrentMana=m.mana, MaxMana=m.max_mana,
            CurrentEndurance=m.endurance, MaxEndurance=m.max_endurance, X=m.x, Y=m.y, Z=m.z,
            Heading=m.heading, TargetID=m.target_id, Sitting=m.sitting, Combat=m.auto_attack,
            CastingID=m.casting_spell_id,
            Gems=tuple(Gem(g.slot + 1, g.spell_id, g.name, g.ready) for g in m.gems),
            Buffs=tuple(Buff(b.spell_id, b.name, b.ticks, b.slot) for b in m.buffs),
            Platinum=m.platinum, Gold=m.gold, Silver=m.silver, Copper=m.copper, Haters=tuple(m.haters),
            Weight=m.weight, Capacity=m.capacity, RaceBit=m.race_bit,
            ExpPct=m.exp_pct, AAExpPct=m.aa_exp_pct, AAPoints=m.aa_points, AASplit=m.aa_split, RunSpeed=m.run_speed,
            Disciplines=tuple(m.disciplines), GameHour=m.game_hour, Air=m.air, MaxAir=m.max_air, InWater=m.in_water, Mounted=m.mounted, BankMoney=m.bank_copper,
            Resists=Resists.from_pb(m.resists), GearResists=Resists.from_pb(m.gear_resists),
            Expedition=Expedition.from_pb(m.expedition) if m.HasField("expedition") else None,
            Lockouts=tuple(Lockout(lo.expedition, lo.event, lo.seconds_left, lo.replay) for lo in m.lockouts),
            Ducking=m.ducking,
            TaskOffers=tuple(TaskOffer(o.task_id, o.title, o.npc_id, o.npc, o.type, o.min_players, o.max_players, o.min_level, o.max_level)
                             for o in m.task_offers),
            Tasks=tuple(Task.from_pb(t) for t in m.tasks),
        )


@dataclass(frozen=True)
class GroupMember:
    Name: str
    ID: int          # spawn id, 0 if not in this zone
    Leader: bool
    Bot: bool        # an EQEmu bot
    Buffs: tuple = ()  # Buff, what is on them now (their own are Me.Buffs)


@dataclass(frozen=True)
class Group:
    """As MQ2's Group TLO. Member(0) is you; Members counts everyone else."""
    All: tuple[GroupMember, ...]
    _me: str = ""

    @property
    def Members(self) -> int:
        return max(0, len(self.All) - 1)

    @property
    def Leader(self) -> GroupMember | None:
        return next((m for m in self.All if m.Leader), None)

    def Member(self, n: int | str) -> GroupMember | None:
        """Member(0) is you, Member(1..5) the others; or look one up by name."""
        if isinstance(n, str):
            return next((m for m in self.All if m.Name.lower() == n.lower()), None)
        others = [m for m in self.All if m.Name != self._me]
        me = [m for m in self.All if m.Name == self._me]
        ordered = me + others
        return ordered[n] if 0 <= n < len(ordered) else None

    @staticmethod
    def from_pb(m: pb.Self) -> "Group | None":
        if not m.group:
            return None
        return Group(tuple(GroupMember(g.name, g.spawn_id, g.leader, g.bot, tuple(Buff(b.spell_id, b.name, b.ticks, b.slot) for b in g.buffs)) for g in m.group), _me=m.name)


RAID_GROUPLESS = 0xFFFFFFFF


@dataclass(frozen=True)
class RaidMember:
    Name: str
    ID: int            # spawn id, 0 if not in this zone
    Group: int         # raid group 0-11; RAID_GROUPLESS (or anything 12 and up) when in no group
    GroupLeader: bool
    RaidLeader: bool
    Bot: bool          # an EQEmu bot
    Class: int
    Level: int


@dataclass(frozen=True)
class Raid:
    """As MQ2's Raid TLO: everyone in the raid we are in, ourselves too."""
    All: tuple[RaidMember, ...]

    @property
    def Members(self) -> int:
        return len(self.All)

    @property
    def Leader(self) -> RaidMember | None:
        return next((m for m in self.All if m.RaidLeader), None)

    def Member(self, name: str) -> RaidMember | None:
        return next((m for m in self.All if m.Name.lower() == name.lower()), None)

    def Group(self, n: int) -> tuple[RaidMember, ...]:
        """The members of raid group n (0-11), its leader first."""
        return tuple(sorted((m for m in self.All if m.Group == n), key=lambda m: not m.GroupLeader))

    @property
    def Groups(self) -> dict[int, tuple[RaidMember, ...]]:
        """Each raid group in use (0-11) and its members; those in no group are left out (see Ungrouped)."""
        return {g: self.Group(g) for g in sorted({m.Group for m in self.All if m.Group < 12})}

    @property
    def Ungrouped(self) -> tuple[RaidMember, ...]:
        return tuple(m for m in self.All if m.Group >= 12)

    @staticmethod
    def from_pb(m: pb.Self) -> "Raid | None":
        if not m.raid:
            return None
        return Raid(tuple(RaidMember(r.name, r.spawn_id, r.group, r.group_leader, r.raid_leader, r.bot, r.class_id, r.level) for r in m.raid))


@dataclass(frozen=True)
class ZoneExit:
    Zone: str          # short name of the zone it leads to
    ZoneID: int
    X: float           # where the zone line is; +-999999 means "anywhere along this axis"
    Y: float
    Z: float


@dataclass(frozen=True)
class Zone:
    ID: int
    InstanceID: int
    ShortName: str
    Name: str          # long name, as MQ2's Zone.Name
    Exits: tuple = ()  # ZoneExit, one per neighbouring zone

    def Exit(self, short_name: str) -> "ZoneExit | None":
        return next((e for e in self.Exits if e.Zone.lower() == short_name.lower()), None)

    @staticmethod
    def from_pb(z: pb.ZoneInfo) -> "Zone":
        return Zone(ID=z.id, InstanceID=z.instance_id, ShortName=z.short_name, Name=z.long_name,
                    Exits=tuple(ZoneExit(e.zone, e.zone_id, e.x, e.y, e.z) for e in z.exits))
