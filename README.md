# eqmq

A Python SDK for EQEmu **headless characters**: characters that live inside the server with no game
client, driven by your program. It speaks the server's headless protocol and gives it
MacroQuest's vocabulary, so `bot.Me.PctHPs`, `bot.Spawn("npc radius 50")`, `/target`, `#event` and
plugins all work the way MQ2 users expect. No MacroQuest code is used: only the names.

eqmq only works on servers that run the headless module **and whose operator has turned it on and
given you a token**. Setting up the server is covered in the fork's
[`docs/headless.md`](https://github.com/pjwendy/Server/blob/headless/docs/headless.md).

**Docs:** [getting started](docs/getting-started.md), from a server that allows it to a script that runs for
days; the [reference](docs/reference.md), every class, property, method and slash command; and the server
side, [the headless module](https://github.com/pjwendy/Server/blob/headless/docs/headless.md) and
[its protocol](https://github.com/pjwendy/Server/blob/headless/docs/headless-protocol.md).

- [Install](#install)
- [Quick start](#quick-start)
- [What you can read](#what-you-can-read)
- [What you can do](#what-you-can-do)
- [Slash commands](#slash-commands)
- [Events](#events)
- [Plugins](#plugins)
- [The map viewer](#the-map-viewer)
- [Things to know](#things-to-know)
- [Examples](#examples)

## Install

Python 3.10 or later. The only dependency is `protobuf`.

```
pip install git+https://github.com/pjwendy/eqmq
```

or, to change it as you go, clone it and `pip install -e eqmq`.

## Quick start

```python
import asyncio
import eqmq

async def main():
    bot = await eqmq.connect("127.0.0.1", 9100, token="hc_...", character="Bifar")
    me = bot.Me
    print(f"{me.Name}, level {me.Level}, {me.PctHPs}% HP, in {bot.Zone.Name} at {me.Loc}")

    for s in bot.Spawns("npc radius 100"):
        print(f"  {s.Name} (level {s.Level}) {s.Distance:.0f} away")

    await bot.close()

asyncio.run(main())
```

`connect` returns once the character is in its zone and the first snapshot has arrived. If your
program went away without closing the session (a crash or a restart), the server held the character
frozen, with its bots and its fights, and `connect` takes that session back: `bot.resumed` is `True`
and everything is as it was when you left. `bot.close()` ends the session for good (the character
logs out); `bot.close(hold=True)` leaves it held, as a crash would. From then
on the SDK keeps a mirror of the character's state, updated four times a second. Everything you
read is a frozen snapshot of that mirror, so reading is free and never waits on the network.

## What you can read

The TLOs are properties of the `Bot`. Each one returns a fresh, read-only object.

| TLO | | MQ2 |
|---|---|---|
| `bot.Me` | You: `Name`, `Level`, `ClassID`, `RaceID`, `Gender` (0 male, 1 female, 2 neutral), `CurrentHPs`/`MaxHPs`/`PctHPs`, mana and endurance the same way, `X`/`Y`/`Z`/`Heading`/`Loc`, `TargetID`, `Sitting`/`Standing`, `Combat` (auto-attack), `Casting`/`CastingID`, `Gems` and `Gem(n or name)`, `Buffs` and `Buff(name)`, coin (`Platinum`... and `Money` in copper; `BankMoney`, the bank's, in copper), `Weight`/`Capacity`/`Encumbered`, `Haters`/`Engaged`, `ExpPct`, `AAExpPct`, `AAPoints`, `AASplit`, `RunSpeed`, `Air`/`MaxAir` (seconds of breath under water), `InWater`, `Mounted`, `GameHour` and `Night`, `Disciplines` | `${Me}` |
| `bot.Target` | Your target, as a `Spawn` (or `None`) | `${Target}` |
| `bot.Spawn(search)`, `bot.Spawns(search)`, `bot.SpawnCount(search)`, `bot.NearestSpawn(n, search)` | Spawns in the zone matching an MQ2-style search | `${Spawn[]}`, `${SpawnCount[]}`, `${NearestSpawn[]}` |
| `bot.Group` | `All` (members, you first: each a `GroupMember` with `Name`, `ID`, `Leader`, `Bot` and `Buffs`, what is on it), `Members`, `Leader`, `Member(n or name)` | `${Group}` |
| `bot.Me.Resists`, `BotGear.Resists`, `BotGear.Buffs` | Each bot's buffs (with their slots, seen in a raid too), and resists now, yours and each bot's (`Magic`, `Cold`, `Fire`, `Poison`, `Disease`: base, gear, buffs and AAs) | `${Me.svMagic}` |
| `bot.Me.GearResists`, `BotGear.GearResists` | The same resists without buffs (base, gear and AAs), for raid readiness: the raid's own buffs are added to these | |
| `bot.Me.Expedition`, `bot.Me.Lockouts` | The expedition (dynamic zone) you are a member of, or None: `Name`, `Zone`, `ZoneID`, `InstanceID` (`bot.Zone.InstanceID` inside it), `Leader`, `Members`, `SecondsLeft`, `Locked`, `MinPlayers`, `MaxPlayers`; and your lockouts not run out (`Expedition`, `Event`, `SecondsLeft`, `Replay`) | `${DynamicZone}` |
| `bot.Me.TaskOffers`, `bot.Me.Tasks` | The tasks an NPC's task selector offers you (`TaskID`, `Title`, `Npc`, `NpcID`, `Type`: 0 solo, 1 shared, 2 quest; `MinPlayers`, `MaxPlayers`, `MinLevel`, `MaxLevel`), and the tasks you hold, each with its `Steps` (`Kind`: kill, loot, deliver, speak, explore, touch...; `State`, `Done` of `Goal`, `Target`, `Npcs`, `ItemIDs`, `ZoneIDs`, `Area`) and `Open`, the steps to do now | `${Task}` |
| `bot.Raid` | The raid you are in, or None: `All` (each a `RaidMember` with `Name`, `ID`, `Group` 0-11 or `RAID_GROUPLESS`, `GroupLeader`, `RaidLeader`, `Bot`, `Class`, `Level`), `Members`, `Leader`, `Member(name)`, `Group(n)`, `Groups`, `Ungrouped` | `${Raid}` |
| `bot.Zone` | `ShortName`, `Name`, `ID`, `Exits` (one per neighbouring zone, with where its zone line is) and `Exit(short_name)` | `${Zone}` |
| `bot.Inventory()`, `bot.Bank()`, `bot.FindItem(name)`, `bot.FindItemCount(name)` | Items, with their slots and stats; an item with sockets has `AugSockets` (the type of each of the six) and `Augs` (the item id in each, 0 empty), an augment `AugType` (the socket types it fits, a bitmask), `AugRestrict` and `AugDistiller` | `${FindItem[]}` |
| `bot.Book()`, `bot.BookSpell(name)` | The spell book | `${Me.Book[]}` |
| `bot.Bots()`, `bot.BotGear()` | Your EQEmu bots in the zone, and what each one wears | (EQEmu only) |
| `bot.Haters()` | NPCs with you on their hate list, nearest first | |

A `Spawn` has `ID`, `Name`, `Type` (`PC`, `NPC`, `Pet`, `Bot`, `Corpse`), `Level`, `ClassID`,
`RaceID`, `X`/`Y`/`Z`/`Heading`/`Loc`, `PctHPs`, `PctMana`, `TargetID` (for a mob in a fight, who it's
hitting), `OwnerID` (pets), `Headless` (another headless character), `Gender` (0 male, 1 female, 2 neutral), `Primary` and `Secondary` (the item
materials held in the hands, to draw a model with), `CastingID` (the spell it is casting, 0 if none: `Casting`), `Status` (bits: 1 mezzed, 2 rooted,
4 stunned, 8 feared or fleeing, 16 charmed, 32 in water: `Mezzed`, `Rooted`, `Stunned`, `Feared`, `Charmed`, `InWater`), `Distance` (from you) and, for an NPC, `AggroRange` (the radius it notices you in, 0 if it never aggros), `Buffs` (an NPC that is fighting, or has you on its hate list: the spells on it), `AssistRange` (the radius in which it calls others) and `Aggro` (bits: 1 hostile on sight, 2 may aggro, 4 aggros even a character it cons grey to), by the server's own aggro rules: `KOS`, `MayAggro`, `AggrosGrey` and `WillAggro(my_level, invisible)` read them.
An NPC's corpse has `Loot` (1 yours to loot, 2 another group's kill, which the server won't let you loot yet, 0 can't
tell); `PlayerCorpse` says a corpse was a player's (`Type` is "Corpse" for both). One of your own bots has `BotSkip`, why its AI last didn't cast in the past 3 seconds (`BOT_SKIPS`: out of range,
no mana, no line of sight, ...), and `BotSkipType`, the bot spell type it refused.

**Spawn searches** use a subset of MQ2's syntax: `pc`, `npc`, `pet`, `bot`, `corpse`, `headless`,
`id <n>`, `radius <n>`, `zradius <n>`, `range <min> <max>` (levels), and any other words match the
name, ignoring case. For example `bot.Spawn("npc radius 60 gnoll")` or `bot.Spawns("corpse radius 30")`.

## What you can do

Actions are coroutines. Most return a `CommandResult`, which is truthy if the server accepted the
command (its `error` says why not). Acceptance isn't the outcome: whether the spell landed or the
mob died shows up in state and events, as it would on a player's screen.

| | |
|---|---|
| `target(spawn or id)`, `face(spawn)`, `attack(on=True)` | Target, face, auto-attack. |
| `say(text)`, `tell(to, text)`, `group(text)`, `chat(channel, text)` | Talk. `say("#...")` is a GM command (if your account may), `say("^...")` an EQEmu bot command. Each takes `language=` (`eqmq.LANGUAGES`: 12 Elder Elvish, 14 Goblin ...; default 0 Common Tongue): the server uses your own skill in it, an NPC that answers only in a language hears it, and group chat in it trains the language (a `SkillUp` with SkillID 100 + the language). |
| `sit()`, `stand()` | |
| `moveto(x, y, z, wait=False)` | Walk along the server's navmesh at your run speed. With `wait=True` you get a `MoveResult` when the walk ends: `ARRIVED`, `STOPPED`, `STUCK`, `NO_PATH`, `ZONE_LINE`, `LOCKED` (a door you have no key for) or `REFUSED`. |
| `route_length(x, y, z)` | How far that walk would be, without walking (`None`: no way there). |
| `route_path(x, y, z)` | The points of that walk in order (at most about 120), without walking; `None` if there's no way there. |
| `zone_plan(short_name)` | The walk `zone_to` would take to the zone line, without walking: its length and how much of it is a swim. |
| `surface()` | Under water: swim straight up for air (`Me.Air` says how long you have). |
| `drive(forward, strafe, turn, walk=False, up=0, jump=False, heading=None)` | Move as the client does from its keyboard: each of `forward`, `strafe` (right positive) and `turn` (right positive) from -1 to 1, backing up at half speed. It holds about 1.5 s, so send it on every change of the keys and about twice a second while one is down; all zero stops. You keep to the floor, step up a stair at most (no climbing walls), fall off ledges under gravity, and walking into a zone line zones you, as the client's does. `up` swims up or down in water, or rises and sinks while levitating or flying; `jump` jumps once from the floor, the client's height; `heading` (0-512) turns you at once (a mouse look). `moveto` or `stop` ends it. (`up`, `jump` and `heading` need a server from 15 Dec 2026.) |
| `hail(spawn=None)` | Hail a spawn (your target by default), as the client's Hail key: target it, then say "Hail, <name>". `/hail` does the same; a bare `/attack` toggles auto-attack and `/jump` jumps. |
| `stop()` | Stop walking. `moveto` stands a sitting character up first, and waits for the stand-up, so the walk isn't refused. |
| `zone_to(short_name)` | Walk to the zone line for a neighbouring zone and through it. Returns a `ZoneChange` once you're there. |
| `gm_zone(short_name)` | `#zone` there (needs GM status). |
| `cast(spell, target, wait=False)`, `stopcast()`, `memorize(gem, spell)`, `scribe(scroll)` | Spells, by gem number or name. |
| `consider(spawn)` | A `Consider`: `Color` (`green`, `lightblue`, `blue`, `white`, `yellow`, `red`, `grey`) and `Faction` (`ally` ... `scowls`). |
| `loot(corpse, peek=False, only=None)` | Loot a corpse. A `LootResult`: the `Items` taken, coin, and what's `Left` on it. `peek`: take nothing, see what's there (`Left`); `only`: take just these item names. The server refuses every item while something is on the cursor. |
| `open_merchant(npc)`, `buy(npc, slot, qty)`, `sell(npc, item, qty)`, `close_merchant(npc)` | Shopping. `open_merchant` returns the merchant's list. `sell` refuses a bag holding anything (the server would sell what is in it with it). |
| `send_parcel(npc, item, to, note)`, `send_money(npc, to, platinum, note)`, `retrieve_parcel(npc, parcel)` | Parcels, at an open parcel merchant: `open_merchant` returns `ParcelMerchant` and the `Parcels` waiting for you (`Parcel`: `Name`, `Quantity`, `From`, `Note`). Not attuned items, nor no-drop ones unless the server lets no-drop be traded (`World:FVNoDropFlag`); one parcel every 30 seconds. `send_money` sends platinum from your purse as a money parcel. |
| `bank_coin(copper, to_bank=True)` | Coin between your purse and your bank, beside a banker, as the bank window does (`Me.BankMoney`). |
| `give(npc, item, qty, more=None, coin=None)` | Hand items to an NPC beside you, as the trade window does (a quest's hand-in): up to eight in one trade. `coin=(platinum, gold, silver, copper)` puts coin in the trade too ("a bear skin and 15 gold": scripts compare each coin exactly); a coin you're short of is made from a bigger one, and with not enough (`eqmq.coin_payable`) nothing is given. A guildmate who is a headless session beside you can be given an item too (one item, no coin): the server plays both sides of the trade window. |
| `move_item(from_slot, to_slot)` | Move items between inventory, bags, worn slots and the bank. |
| `click_object(object_id)`, `combine(container_slot)`, `close_object()` | Tradeskills. `click_object` opens a world container (an oven, forge, loom, brew barrel, kiln...) by its id in the zone's object table, within reach; fill it with `move_item(slot, WORLD_SLOT + n)`; `combine()` (default `WORLD_CONTAINER`) is the Combine button, or pass an inventory bag's slot for a portable container. The product and any skill-up come as items and text. Products land on the cursor (one already there queues the next behind it: empty it between combines). |
| `click_door(door_id)` | Click a door by its id, as the client does (stand within reach first): a teleporter or a Plane of Knowledge book takes you where it goes (`ZoneChange`). |
| `open_door(door_id)` | Click a door only if it's shut (a click on an open door shuts it): a key holder keeping a keyed door open for others. |
| `pick_up(item_id)` | Pick up a ground spawn (an item lying on the floor: a key in a wing, a tradeskill part) of this item, the nearest up within 25; refused with where the nearest one is. It comes to the cursor: put it away after. |
| `locate_ground_spawn(item_id)` | Whether a ground spawn of this item is up in your zone and where: a `GroundSpawnSeen` (`x`, `y`, `z`, `distance`), or None when none is up (picked, back after its respawn). The protocol lists no ground spawns, so this is `pick_up`'s click read for its refusal: within 25 it is the pick-up (`picked`: on the cursor). `eqmq.ground_spawn_seen(item_id, result)` reads a `pick_up` result the same way. |
| `drag_corpse(corpse)`, `drop_corpse(corpse)` | `/corpse drag` and `/corpse drop`: a corpse of yours, or one you are consented to, follows you. |
| `augment(item_slot, socket, action=0, distiller_slot=-1)` | The client's augment window: the augment on the cursor (`move_item` to the cursor first) into a socket (0-5) of a worn or carried item (action 0); safely out with its distiller (1, the augment comes to the cursor), swapped (2) or destroyed (3). The server checks the socket's type against the augment's `AugType` and the worn slots, and says why it won't in chat | the augment window |
| `aa_exp(percent)`, `buy_aa(rank_id)` | AA: the share of experience going to AA (the client's slider; 0 off), and one rank of an ability bought with a point (`rank_id` is the `aa_ranks.id` of the next rank; the server checks the level, the price and the prerequisites and says why when it won't). AA experience only starts at level 51. |
| `activate_aa(aa_id=0, rank_id=0, target=None)` | An activated (click) AA the character owns, as the client's AA hotkey: by `aa_ability.id` (the rank owned is used) or a rank id, on a target (None: the current one, or yourself). An `AaResult`: ok, or `reason` why not (`"not owned"`, `"recast"` with `ready_in` seconds, `"target"`, `"passive"`, `"can't use"`, `"charges"`, `"casting"`, `"refused"` when the cast didn't start, `"unsupported"` on a server without the command). Mass Group Buff (AA 35) makes the next group spell reach everyone in its area, at twice the mana. |
| `spawn_query(zone_id, names)` | Which NPCs of these names are alive in a zone right now (instance 0), any zone: a `SpawnQueryResult` (`zone_up`, `npcs`: each a `SpawnSeen` with `spawn_id`, `npc_type_id`, `name`, `x`, `y`, `z`, `hp_pct`, `engaged`), or None when the server can't answer (one without the query). Names as `npc_types` has them or their clean names; case, `#`, `_` and the spawn number are ignored. Read-only. |
| `destroy(item)` | Destroy an item, as the client's Destroy button; refused when the pick-up didn't put that item on the cursor, for a slot with nothing known in it, for a bag holding anything (`bag_holds(slot)`), and for a guarded item. |
| `guarded`, `guarded_refusal(item, what)` | Item ids this session never destroys, sells, hands to a bot or puts in a bot's pack (`destroy`, `sell`, `give_to_bot`, `pack_give` refuse them, by Item, by slot or off the cursor): a safety net for what your program must never lose. Empty by default; set `bot.guarded = frozenset({...})`. |
| `bot_cast(what, bot_name, target=...)` | Order your bots to cast (`^cast`): a spell type, a spell id or a `^cast` line, by one bot or all, on a given target. With `bot.explicit_bot_targets = True` (servers with the fork's `Bots:CommandExplicitTarget` rule on) the order names its target (`targetid`) and yours stays put; otherwise it targets, orders and targets back. |
| `bot_command(command, target, back=True)` | Any bot order that acts on a spawn (`^attack`, `^pull`, `^depart`, `^cast`, ...) without making it your target where the server allows: with `bot.explicit_bot_targets_all = True` as well (the fork's build of 26 Dec, `Bots:CommandExplicitTargetAll`) every command takes `targetid`; otherwise only `^cast` does and the rest target, order and target back (`back`: what you had, a given spawn, or `False` to stay on it). `eqmq.bot_order(bot, command, target, explicit)` is the same for any bot-like object, `eqmq.with_target(line, id)` adds the pair. |
| `pack_give(bot, item)`, `pack_list(bot)`, `pack_take(bot, slot)` | A bot's pack (`^pack`): what it carries in its general slots and bags, as `PackItem`s; put an item in, take one back to your cursor. |
| `bank_put(bot, pack_slot)`, `bank_take(bot, bank_slot)`, `bank_list(bot)` | A bot's own bank (`^bank`, 24 slots and their bags), beside a banker: from its pack into the bank and back. |
| `ability(name)` | A combat ability: kick, bash, backstab, taunt, frenzy, the monk strikes; sneak, hide, feign death (`ABILITIES`). |
| `pickpocket(spawn=None)` | Pick pockets, as the client's button: an NPC within 20 units (your target, or the one given), no more than 5 levels above you. A `PickPocket`: `Result` `"item"` (`Item`, put in your first free bag slot), a coin (`"platinum"` ... `"copper"`, `Coin` of it, in your purse) or `"nothing"` (`Error` says why when the server did: too soon, out of range, empty pockets); `Caught` when it noticed ("Stop thief!") and attacks you, 1 time in 20. Once every 8 s. Only items that aren't magic, no-drop or worn can be taken. Needs the Pick Pockets skill (`train_skill`). |
| `train_skill(trainer, skill, times=1)` | Train a skill at your class's guildmaster beside you, as the training window (EQ's skill number: 48 Pick Pockets, 42 Sneak, 29 Hide); a practice point and some coin each time; a skill never had starts at its first value. The new value comes as a `SkillUp`. |
| `discipline(spell_id)` | A discipline you know (`Me.Disciplines`). |
| `pet(command)`, `Pet()` | Command your pet (`"attack"`, `"back off"`, `"follow"`, `"taunt on"`, ... `PET_COMMANDS`); your pet. |
| `use_item(item)` | Right-click an item: a click effect, a potion, a tome. |
| `invite(who)`, `disband()` | Groups. |
| `buff_remove(who, slot)` | Click a beneficial buff off yourself (`None`) or one of your bots, by its slot (`Buff.Slot`; `Me.Buffs` and `BotGear.Buffs` carry slots), as the buff window does. |
| `raid_invite(who)`, `raid_remove(who)`, `raid_move(who, group)` | Raids, as the raid window: invite a player who is ungrouped or leads a group (the whole group comes in) or a bot of yours, making a raid if you have none; take a member out (None: leave); move a member to raid group 0-11 (None: no group). A headless character accepts a guildmate's or a GM's raid invite by itself and leaves anyone else's unanswered. |
| `spawn_bots(names)`, `give_to_bot(name, item, slot)` | Spawn and group your EQEmu bots; hand one an item. |
| `dz_quit()`, `duck(on)` | Leave your expedition, as /dzquit (inside it the server moves you to its safe return after a minute); crouch or stand, as the duck key (`Me.Ducking`). A request (a quest's) takes your group or raid in; a guildmate's or a GM's `/dzadd` invite is accepted by itself. |
| `task_accept(task_id)`, `task_quit(task_id)` | The task window's Accept for an offer in `Me.TaskOffers` (a shared task takes your group or raid in, as the server checks it) and Quit for a task you hold. A task's steps are done by doing them: the kill, the loot, the hand-in, the hail. |
| `heal_hold(seconds)` | No heals on you from bots for a while (0 lifts it): a raid puller on a mob's hate list before the tank has it, since a heal on someone hated puts the healer on that hate list too. |
| `recover_corpses(zone="", x=0, y=0, z=0)` | Have the server recover your corpses as a GM would, every one of them brought to you and raised 100% (only where the server's `HeadlessClients:RecoverCorpses` rule is on; refused with why otherwise). With a zone and spot, you're moved there first. |
| `wait_zoned(timeout)` | Wait for the next zone change (after dying, or a teleport). |
| `walk_time(distance)` | A sensible timeout for walking that far at your current run speed. |

## Slash commands

`bot.DoCommand(line)` runs an MQ2/EQ-style command:

`/say` (`/s`), `/g` (`/gsay`), `/gu` (`/guildsay`), `/rsay`, `/ooc`, `/shout`, `/auction` (`/auc`),
`/tell` (`/t`, `/msg`), `/target` (`id <n>`, a name, a search, or `clear`), `/attack on|off`, `/sit`,
`/stand`, `/moveto loc <y> <x> [z]`, `/moveto id <n>` or `/moveto off`, `/face`, `/invite`, `/disband`, `/cast <gem|name>`, `/stopcast`, `/memspell <gem> <name>`,
`/consider` (`/con`), `/loot`, `/doability <name>`, `/disc <spell id>`, `/pet <command>`, `/zoneto <zone>` (`/travelto`), and `/bot ^...` for EQEmu bot
commands. Plugins can add their own (see below).

## Events

Typed events, with `@bot.on(kind)`:

| Kind | You get |
|---|---|
| `chat` | A `Chat`: `Channel` (`SAY`, `TELL`, `GROUP`, ...), `From`, `To`, `Text`, `Line` |
| `message` | A `Message`: a game message (`Line`, as the client prints it) |
| `line` | Every line of chat and game text, as a string |
| `move` | A `MoveResult`, whenever a walk ends |
| `zone` | A `ZoneChange` |
| `death` | A `Death` (yours): `Killer` |
| `skill` | A `SkillUp` |
| `state` | Each frame's changes, a list of `(kind, spawn id)`: `hater_added`, `hater_removed`, `spawn_added`, `spawn_removed`, `target`, `zone`, `bots`, `inventory` |

`bot.wait_for(predicate, timeout)` waits for a frame whose changes make `predicate(changes)` true, instead of
polling: `await bot.wait_for(lambda ch: any(k == "hater_added" for k, _ in ch), 5)`. `bot.wait_closed()` waits
until the session ends.

And MQ2's `#event` patterns, matched against every line: `#*#` matches anything, `#1#` to `#9#`
capture.

```python
@bot.on("chat")
async def heard(chat):
    print(chat.Line)

@bot.event("#1# tells you, '#2#'")
async def tell(sender, text):
    await bot.tell(sender, f"You said: {text}")

@bot.event("You have been slain by #1#!")
async def slain(killer):
    print("killed by", killer)
```

Game messages the server sends as string ids are rendered from your client's `eqstr_us.txt`. Point
eqmq at it with `EQMQ_EQSTR` or `connect(..., eqstr=path)`. The file belongs to the client and isn't
shipped.

## Plugins

A plugin subclasses `MQPlugin`. It has `on_load` (once), `on_frame` (every 100 ms by default) and
`on_clean` (once, at the end). It can add slash commands and TLOs:

```python
from eqmq import MQPlugin

class Greeter(MQPlugin):
    async def on_load(self):
        self.count = 0
        self.bot.event("#1# tells you, '#2#'")(self.on_tell)
        self.bot.register_command("/greet", self.greet)
        self.bot.register_tlo("Greeter", lambda: {"Replies": self.count})

    async def on_tell(self, who, text):
        self.count += 1
        await self.bot.tell(who, f"Hello {who}!")

    async def greet(self, rest):
        return await self.bot.say(f"Hail, {rest or 'everyone'}!")

await bot.run([Greeter(bot)])          # or bot.run("path/to/plugins") to load every plugin there
```

Plugins run in your process, so they're a convention for organising code, not a sandbox. They only
ever see protocol state, never raw packets.

## The map viewer

`eqmq.viewer.MapViewer` is a plugin that serves a live map of the character's zone in the browser:

- The zone, drawn from the client's own map files, with its layers and labels.
- Every spawn, as a shape by type (circles for NPCs and pets, squares for players and bots, crosses
  for corpses) and coloured by how NPCs con to you.
- You, your target and your group, with HP, mana and experience.
- A log of the game text worth seeing (chat, experience, kills, loot, trades, deaths in the group).
- Optionally, the server's navmesh: the walkable area, with islands a character can't walk to in
  their own colours.
- An **Enemies** panel (and, in the guild's 3D player, an Enemies window): everything that has the group on its hate list or is hitting one of us, as the client's
  extended target window shows it: level, health, what is on it (mezzed, rooted, stunned, feared or fleeing, charmed, casting) and who it is after. They are ringed in red on the map.
- Point at anything for its name and **level** (a spawn: its type, health and place; a camp: its mobs, levels, spawns and respawn, and who holds it).
- On the guild's maps, a **Camps** layer: the zone's named hunting areas as circles (the camp soldier's pull radius), gold for this character's camp,
  blue for another leader's, grey for a free one, each with its name and the leaders camped there; and a **Trail** layer, where this character has
  been in the last half hour, coloured by what it was doing.
- The route a walk is taking, drawn as a line to where the character is going, and its model, race and gender, buffs and experience.
- A **Raid** panel and the raid's marks, when an AI layer sets `viewer.raid` (a function returning a dict, or None when the character is in
  no raid; served at `GET /raid`, which the page asks every 2 s): the panel shows `target`, `kind`, `objective`, `mode`, `started`,
  `elapsed_s`, `outcome`, `step`, `phases` (`[{id, state}]`, state `done`, `now`, `to come` or `skipped`), `sweep` (`{stops_done, stops,
  kills, items, minutes_left}`), `zone_clear` (`{up, start, pass, named_up, rate_per_min, eta_min, done}`), `boss` (`{name, up, hp,
  engaged, adds}`), `heading` (`{name, at: [x, y, z], why}`), `deaths` (`{leaders, bots, raised, dead_now}`), `squads` (`[{name, mt,
  puller, groups, alive, of, stops, region_stops, region_left, fighting, heading, hull: [[x, y], ...]}]`) and `decisions` (`[{t, squad,
  text, n}]`, newest first); the map marks `targets` (`[{x, y, z, n, named}]`), each squad's `hull` and `heading`, and the raid's
  `heading`; **Fit raid** zooms to `members` (`[{n, x, y, squad, alive}]`), the targets and the headings. Any key may be left out.
  Coordinates are the game's.
- Its state as server-sent events at `/events` (any origin may read it), which is what the guild's live 3D view draws from; `?v=log` opens the
  log and chat tab.

```python
from eqmq.viewer import MapViewer
await bot.run([MapViewer(bot)])        # then open http://127.0.0.1:8765
```

| Setting | |
|---|---|
| `EQMQ_MAPS` | Your client's `maps` folder (`<zone>.txt` and `_1` to `_3` layers). Never shipped. |
| `EQMQ_NAV` | The server's `maps/nav` folder, for the navmesh layer (optional). |
| `EQMQ_VIEWER_PORT` | Default 8765. |
| `EQMQ_VIEWER_HOST` | Default 127.0.0.1. |

The page only displays. It can't send the character commands.

## Things to know

- **Coordinates.** Everything takes and returns the game's `x, y, z`, but EverQuest's `/loc` prints
  `y, x, z`. `Loc` properties print in `/loc` order, so they match what players see.
- **Run speed.** `Me.RunSpeed` is how fast a walk goes now, in units per second: buffs, snares,
  horses and GM speed included, 0 while rooted. Use `walk_time(distance)` for walk timeouts rather
  than a fixed number.
- **Rate limit.** The server accepts `HeadlessClients:CommandRateLimit` commands a second (20 by
  default). A refused command says so in its `error`.
- **Combat text.** A client prints its own damage lines from the combat packets; a headless character gets the same wording as `message`/`line`
  events for what you, your group, your bots and your pets do and take: `X hits Y for N points of damage.` (with the verb for the kind of hit:
  slashes, crushes, pierces, bashes, kicks) and `X tries to hit Y, but misses!`. Spell damage arrives as the server's own messages.
- **Bots.** Your EQEmu bots stand still to cast and don't cast while moving, say `Pulling X.` and `Incoming X!` when one pulls and the mob has
  come for the group, and `^feign` lies a bot down feigning (a monk, necromancer or shadowknight). A bot of those classes that is losing a fight
  feigns by itself, and a pet near death is called off.
- **Ending a session** logs the character out at once (saved, no linkdead). `bot.close()` does it;
  so does your program exiting.
- **The server decides.** eqmq never bypasses a rule. A command is the packet a client would send,
  so casting while moving, attacking out of range or buying without money fail as they would for a
  player.

## Examples

In `examples/`:

| | |
|---|---|
| `watch.py` | Log in and print what the character sees, once a second. |
| `walk.py` | Walk to a spawn or a location and back. |
| `bot_group.py` | Spawn your EQEmu bots, group them, and fight the nearest easy mob together. |
| `run_plugins.py` | Run every plugin in a folder, e.g. `examples/plugins` (a tell greeter, a wanderer, the map viewer). |

```
python examples/watch.py --token hc_... --character Bifar
python examples/run_plugins.py --token hc_... --character Bifar --plugins examples/plugins
```

eqmq is released under the GPL, version 3 or later, like EQEmu.

## For maintainers

`docs/reference.md` is generated from the docstrings: run `python tools/gen_reference.py` after changing the
API. The protocol bindings in `eqmq/proto` come from the server's `headless.proto` (`tools/gen_proto.sh`).
