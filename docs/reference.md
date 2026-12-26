# eqmq reference

Generated from the code by `tools/gen_reference.py`; don't edit by hand. The README is the tour; this is the list. Names follow MacroQuest where MacroQuest has one (`Me.PctHPs`, `Spawn.Distance`), and the server's protocol is in [headless-protocol.md](https://github.com/pjwendy/Server/blob/headless/docs/headless-protocol.md).

- The session: [connect](#connect), [Bot](#bot), [CommandResult](#commandresult), [Refused](#refused), [MQPlugin](#mqplugin), [load_plugins](#load_plugins)
- Top-level objects (TLOs): [Me](#me), [Expedition](#expedition), [Lockout](#lockout), [Task](#task), [TaskStep](#taskstep), [TaskOffer](#taskoffer), [Spawn](#spawn), [Group](#group), [GroupMember](#groupmember), [Raid](#raid), [RaidMember](#raidmember), [Zone](#zone), [ZoneExit](#zoneexit)
- What you carry and cast: [Item](#item), [Buff](#buff), [Gem](#gem), [BookSpell](#bookspell), [Resists](#resists), [BotGear](#botgear), [PackItem](#packitem)
- Results and events: [MoveResult](#moveresult), [NavNote](#navnote), [LootResult](#lootresult), [Merchant](#merchant), [Parcel](#parcel), [Consider](#consider), [Death](#death), [SkillUp](#skillup), [PickPocket](#pickpocket), [ZoneChange](#zonechange), [Chat](#chat), [Message](#message)
- [Slash commands](#slash-commands)
- [Constants](#constants)

## The session

### connect

`async connect(host: str, port: int, token: str, character: str, eqstr: str | None = None, timeout: float = 60) -> Bot`

Log a headless character in and return it once its first snapshot has arrived.

eqstr: path to your client's eqstr_us.txt, to render messages sent as string ids
(or set EQMQ_EQSTR).

### Bot

| Property | |
|---|---|
| `Group` | Your group, or None when not grouped. |
| `Me` |  |
| `Raid` | The raid you are in (everyone in it, you too), or None when not in one. |
| `Target` |  |
| `Zone` |  |
| `connected` |  |

| Method | |
|---|---|
| `Bank() -> list[Item]` | What's in your bank (slots 2000-2023 and the bags in them). |
| `Book() -> list[BookSpell]` | Your spellbook, lowest level first. |
| `BookSpell(name: str) -> BookSpell \| None` |  |
| `BotGear() -> list[BotGear]` | Your spawned EQEmu bots and what each one wears. |
| `Bots() -> list[Spawn]` | Your spawned EQEmu bots in this zone, nearest first. |
| `async DoCommand(line: str) -> CommandResult` | Run an MQ2/EQ-style slash command, e.g. "/target id 123" or "/tell Eboola hi". |
| `FindItem(name: str) -> Item \| None` | The first carried item whose name contains `name`, as ${FindItem[...]}. |
| `FindItemCount(name: str) -> int` |  |
| `Haters() -> list[Spawn]` | NPCs that have you on their hate list, nearest first. |
| `Inventory() -> list[Item]` | Everything you carry: worn, general slots, bags and cursor (not the bank). |
| `NearestSpawn(n: int, search: str = ) -> Spawn \| None` | The n-th nearest match (1-based), as ${NearestSpawn[n,...]}. |
| `Pet() -> Spawn \| None` | Your pet, if you have one here. |
| `Spawn(search: str = ) -> Spawn \| None` | The nearest spawn matching the search, as ${Spawn[...]}. |
| `SpawnCount(search: str = ) -> int` |  |
| `Spawns(search: str = ) -> list[Spawn]` | All spawns matching an MQ2 search string, nearest first. |
| `TLO(name: str) -> Any` |  |
| `async aa_exp(percent: int) -> CommandResult` | The share of experience going to AA, as the client's AA window slider (0 off, 100: no more levels; Me.AASplit says what it is). |
| `async ability(which: str \| int) -> CommandResult` | Use a combat ability as the client's ability buttons do, by name or EQ skill number: kick, bash (slam), backstab, taunt, frenzy, intimidation and the monk strikes act on your target; throwing and archery are the range button (what's in the range slot, at your target); sneak, hide and feign death on you. The server checks the skill and its reuse timer (it says "Ability recovery time not yet met." if you're early). As /doability. |
| `async activate_aa(aa_id: int = 0, rank_id: int = 0, target: Spawn \| int \| None = None) -> AaResult` | Use an activated (click) alternate advancement ability the character owns, as the client's AA hotkey does: by its aa_ability id (the rank owned is used) or a rank id of it, on `target` (None: the current target, or yourself without one). An AaResult: ok, or `reason` why not ("not owned", "recast" with `ready_in` seconds, "target", "passive", "can't use", "charges", "casting", "refused": the cast didn't start, its chat says why; "unsupported" on a server without the command). Mass Group Buff (aa 35) makes the next group spell reach everyone within its area, at twice the mana. |
| `async attack(on: bool = True) -> CommandResult` |  |
| `async augment(item_slot: int, socket: int, action: int = 0, distiller_slot: int = -1) -> CommandResult` | The client's augment window. The augment to put in is on the cursor already (move_item to slot 33). item_slot is the item to be augmented, worn or carried (a bank slot isn't allowed); socket 0-5. action: 0 insert the cursor's augment, 1 remove the augment in the socket whole (it comes to the cursor; Item.AugDistiller says which distiller must be in distiller_slot, 0: none needed), 2 swap (insert the cursor's, the old one comes to the cursor; the distiller as for remove), 3 destroy the augment in the socket. The server checks the socket's type against the augment's AugType and the worn slots, and says why it won't in chat (recent_messages); the item's new Augs arrive in the next inventory. |
| `bag_holds(slot: int) -> list[Item]` | What the bag in `slot` (a general slot, the cursor or a bank slot) holds, as our inventory shows it: [] for an empty bag or no bag. A bag is never destroyed or sold with things in it (destroy, sell): the server takes them with it and says nothing of them (its Item Destroy and Merchant Sell logs name only the bag). Every Tan Chain Bridle the guild lost and bought again for 91,000 pp went that way, inside a Wrist Pouch, a Backpack, a Large Box, a corpse summon's coffin or a jeweller's kit (eq1-eq3, 8-12 Dec). |
| `async bank_coin(copper: int, to_bank: bool = True) -> CommandResult` | Coin between what you carry and your bank, beside a banker, as the bank window does: this much in copper's worth (platinum first, then gold, silver and copper; a withdrawal rounds up in a bigger coin when the smaller don't make it up). Me.BankMoney is what's in the bank. |
| `async bank_list(bot_name: str, timeout: float = 4) -> tuple[list[PackItem], int]` | What one of your bots keeps in its bank (^bank: 24 slots and the bags in them; [PackItem], slots 2000 and up), and how many more things it has room for. Anywhere. |
| `async bank_put(bot_name: str, pack_slot: int, timeout: float = 4) -> CommandResult` | One of your bots banks what's in one of its pack slots (PackItem.Slot from pack_list): into its bank, onto a stack of the same, a bag into a free slot, anything else into a bag with room. A bag must be empty. Only with a banker near the bot. |
| `async bank_take(bot_name: str, bank_slot: int, timeout: float = 4) -> CommandResult` | One of your bots takes what's in one of its bank slots (from bank_list) back into its pack (then pack_take gives it to you). Only with a banker near the bot. |
| `async bot_cast(what: str \| int, bot_name: str \| None = None, target: Spawn \| int \| None = None, settle: float = 0.2, after: float = 0.4) -> CommandResult` | Order your bots to cast (^cast): `what` is a spell type's short name ("heals", "slows", "nukes"), a spell id (as ^cast spellid) or the rest of a ^cast line ("aa 6000"); `bot_name` one bot (byname), else every spawned bot that can. |
| `async bot_command(command: str, target: "Spawn \| int \| None" = None, settle: float = 0.2, after: float = 0.4, back: "bool \| Spawn \| int" = True) -> CommandResult` | Give your bots an order that acts on a spawn (^attack, ^pull, ^cast, ^depart, ^taunt, ^follow ...) without making it your own target where the server allows: `command` is the bot command ("^attack byname Tank", the "/bot " optional), `target` what it acts on (None: your own target, sent as it is). Where the server takes "targetid <id>" on it (explicit_target_for) the order names it and your target stays where it is; elsewhere you target it, wait `settle`, order, wait `after` and target back (`back`: True what you had, a spawn or id that one, False stay on it). See bot_order. |
| `async buff_remove(who: "Spawn \| int \| None", slot: int) -> CommandResult` | Click a beneficial buff off yourself (None) or one of your bots, by its slot (Buff.Slot), as the buff window does. |
| `async buy(npc: Spawn \| int, merchant_slot: int, quantity: int = 1) -> CommandResult` | Buy from an open merchant (its Item.Slot). The server checks coin, lore and room. |
| `async buy_aa(rank_id: int) -> CommandResult` | Spend AA points on one rank of an alternate advancement ability, as the client's AA window does (rank_id is aa_ranks.id, the next rank of the ability; the server checks the level, the price and the prerequisites and says why when it won't). |
| `async cast(spell: int \| str, target: Spawn \| int \| None = None, wait: bool = False, timeout: float = 30) -> CommandResult` | Cast the spell in a gem: a gem number (1-based) or a memorised spell's name, as /cast. |
| `async chat(channel: int, text: str, to: str = , language: int = 0) -> CommandResult` | Say text on a channel, in a language (LANGUAGES: 0 Common Tongue, 12 Elder Elvish, 14 Goblin ...), as the client's /language picks it. The server takes the character's own skill in it: an NPC that answers only in a language hears it, and group chat in it trains the group's skill in it (the speaker's own too, Skills:SelfLanguageLearning); a SkillUp event with SkillID 100 + language says so. |
| `async click_door(door_id: int, timeout: float = 30.0) -> ZoneChange` | Click a door in this zone by its door id (0-255), as the client does: stand within its reach first. A door with a destination (a teleporter, a Plane of Knowledge book) zones you where it goes: returns once you're there (ARRIVED), or why not (REFUSED: the server's reason; TIMEOUT: clicked, but nothing took you anywhere: too far, or a door that only opens). |
| `async click_object(object_id: int) -> CommandResult` | Open a world container (a forge, oven, kiln, brew barrel, loom...) by its id in the zone's object table, as a click on it does: stand beside it first (the server checks). Put what you combine into its slots (WORLD_SLOT + 0...: move_item), then combine(); close_object() when done. |
| `async close(hold: bool = False) -> None` | End the session: the character logs out. A program that goes away without closing (it crashed, or it's restarting) leaves its characters held by the server, frozen with their fights, for its next connect to take back (bot.resumed); hold=True closes the same way on purpose. |
| `async close_merchant(npc: Spawn \| int) -> CommandResult` |  |
| `async close_object() -> CommandResult` | Close the world container opened (anything left in it comes back to the inventory). |
| `async combine(container_slot: int = 1000) -> CommandResult` | The Combine button: make what the recipe says from what's in a container (WORLD_CONTAINER: the world object opened with click_object; or an inventory bag's slot, for a portable one). The server rolls the skill: the product, or the loss of some components, land in the inventory and the messages in chat (recent_messages). |
| `async command(cmd: pb.Command) -> CommandResult` | Send a raw Command and wait for the server's CommandResult. |
| `async consider(spawn: Spawn \| int \| None = None, timeout: float = 5) -> Consider \| None` | /consider a spawn (default: your target). None if no answer came. |
| `async destroy(item: Item \| int) -> CommandResult` | Destroy an item (all of a stack), as the client's Destroy button: pick it up (whatever was on the cursor goes where it was) and destroy what's on the cursor. |
| `async disband() -> CommandResult` | As /disband: removes your target from the group if you lead it, else leaves. |
| `async discipline(spell_id: int) -> CommandResult` | Use a discipline you know (Me.Disciplines), as the combat abilities window: on your target, or yourself. The server applies its reuse timer. |
| `async drag_corpse(corpse: Spawn \| int) -> CommandResult` | /corpse drag: a corpse (yours, or one you're consented to) follows you as you move, within the server's drag distance (Character:DragCorpseDistance). |
| `async drive(forward: float = 0.0, strafe: float = 0.0, turn: float = 0.0, walk: bool = False, up: float = 0.0, jump: bool = False, heading: float \| None = None) -> CommandResult` | Move as the client does from its keyboard: forward, strafe (right positive) and turn (right positive) each -1..1, backing up at half speed; walk instead of run. It holds about 1.5 s: send it on every change of the keys and about twice a second while one is down. All zero stops. The character keeps to the floor and stops at walls (a stair's step up at most: no climbing), falls off ledges under gravity, and walking into a zone line zones it, as the client's. up -1..1: swim up or down in water, rise or sink while levitating or flying (nothing on the ground). jump: one jump of the client's height from the floor (its endurance taken). heading (0-512): turn to it at once, as the client's mouse look. A moveto or stop ends it. (up, jump and heading need a server from 15 Dec 2026.) |
| `async drop_corpse(corpse: Spawn \| int \| None = None) -> CommandResult` | /corpse drop: stop dragging a corpse (None: every corpse you drag). |
| `async duck(duck: bool = True) -> CommandResult` | Crouch, as the duck key (duck=False stands back up); Me.Ducking says which. Ends a walk. |
| `async dz_quit() -> CommandResult` | Leave your expedition, as /dzquit: out of it at once (Me.Expedition goes); in its zone the server moves you to its safe return (else your bind) after its removal delay (DynamicZone:ClientRemovalDelayMS, a minute here). Refused when in none. |
| `event(pattern: str) -> Callable` | MQ2 #event: @bot.event("#1# tells you, '#2#'") is called with the captures. |
| `explicit_target_for(command: str) -> bool` | The server takes "targetid <id>" on this bot command ("^attack ...", "/bot ^cast ...", or just "cast"): ^cast with explicit_bot_targets, every command with explicit_bot_targets_all as well. |
| `async face(spawn: Spawn \| int \| None = None) -> CommandResult` | Turn to face a spawn (None: your target), as /face. Melee needs you facing your target. |
| `free_book_slot() -> int \| None` |  |
| `async give(npc: Spawn \| int, item: Item \| int, quantity: int = 0, more: list[tuple[Item \| int, int]] \| None = None, coin: tuple[int, int, int, int] \| None = None) -> CommandResult` | Hand an item from your inventory (all of a stack by default) to an NPC beside you, as the trade window does: its script takes it (a quest's hand-in). Not while it's fighting. A player of your guild that is a headless session in the same zone works too, one item and no coin (the server plays both sides of the trade window; no-drop items only where the server's World:FVNoDropFlag lets them be traded, attuned ones never). more: further (item or slot, quantity) in the same trade, up to seven (a hand-in of several: the script looks at the whole trade). coin: (platinum, gold, silver, copper) put in the trade's coin slots with the items, to an NPC only (a quest's "a bear skin and 15 gold": scripts compare each coin exactly, so give (0, 15, 0, 0), not (1, 5, 0, 0)). A coin you're short of is made from a bigger one, as the client's change does; not enough coin (coin_payable): nothing is given, an error. Needs a server from 4 Dec 2026 (an older one gives the items without the coin). |
| `async give_to_bot(bot_name: str, item: Item \| int, slot: int \| None = None, timeout: float = 5) -> CommandResult` | Hand an item from your inventory to one of your bots (^inventorygive), optionally into a worn slot. Whatever it wore there comes back to your cursor. Not while engaged. |
| `async gm_zone(short_name: str, timeout: float = 90) -> ZoneChange` | Zone with the GM command #zone (needs GM status) and wait until in the new zone. |
| `async group(text: str, language: int = 0) -> CommandResult` |  |
| `guarded_refusal(item: Item \| int, what: str) -> CommandResult \| None` | A refusal when the item (an Item, or the slot it is in: the cursor's thing for CURSOR_SLOT) is one of `guarded`; None otherwise. destroy, sell, give_to_bot and pack_give ask it first. |
| `async hail(spawn: Spawn \| int \| None = None) -> CommandResult` | Hail a spawn (None: your target), as the client's Hail key: target it, then say "Hail, <its name>" (a quest NPC answers). |
| `async heal_hold(seconds: float) -> CommandResult` | No heal on yourself from bots for `seconds` (at most 600; 0 lifts it): a raid puller on a hate list before the main tank has its mob, since a heal on someone hated puts the healer on every hate list that has them. Bots skip you as a heal target, and their group heals while you're in reach. |
| `async invite(who: Spawn \| str \| None = None) -> CommandResult` | Invite a player or one of your bots to your group (None: your target), as /invite. |
| `async locate_ground_spawn(item_id: int) -> GroundSpawnSeen \| None` | Is a ground spawn of this item up in your zone, and where: the nearest one (x, y, z, distance), or None when none is up (picked by someone, back after its respawn time). The protocol sends no list of the zone's ground spawns: this is pick_up's click from where you stand, whose refusal names the nearest one; within reach (25) the click is the pick-up itself (picked: on the cursor, put it away). |
| `async loot(corpse: Spawn \| int, timeout: float = 10, peek: bool = False, only: list[str] \| None = None) -> LootResult` | Loot everything from a corpse (walk within ~10 units first). peek: take nothing, only see what's on it (Left; the coin is taken, as opening it does). only: take just these items (a name each), the rest left on it (a raid's drops shared out). The server refuses every item while something is on the cursor (empty it first). |
| `async memorize(gem: int, spell: int \| str \| None, wait: bool = True, timeout: float = 15) -> CommandResult` | Memorise a spell from your book into gem (1-based); None forgets it. As /memspell. |
| `async move_item(from_slot: int, to_slot: int, quantity: int = 0) -> CommandResult` | Move an item, swapping with whatever is there: equip it, or put a bag in a general slot. |
| `async moveto(x: float, y: float, z: float \| None = None, wait: bool = False, timeout: float = 300, avoid: bool = False) -> CommandResult \| MoveResult` | Walk to a point (in-game x, y, z; /loc prints y first) along the navmesh at run speed. |
| `off(kind: str, fn: Callable) -> None` | Unregister a handler added with on(). |
| `on(kind: str) -> Callable` | Register a handler: "chat" gets a Chat, "message" a Message, "line" every line, "move" a MoveResult, "zone" a ZoneChange, "death" a Death (yours), "skill" a SkillUp (also a line, as the client prints it), "state" each frame's changes (a list of (kind, spawn id): hater_added, hater_removed, spawn_added, spawn_removed, target, zone, bots, inventory). |
| `async open_door(door_id: int) -> CommandResult` | Click a door (by its door id) only if it's shut, as a key holder keeping it open for others does: a click on an open door shuts it. Stand within its reach; a keyed door wants its key in the bags or on the keyring (the server checks). |
| `async open_merchant(npc: Spawn \| int, timeout: float = 5) -> Merchant \| None` | Open a merchant's window (stand within ~20 units, as the client must). None if it didn't open. |
| `async pack_give(bot_name: str, item: Item \| int, timeout: float = 4) -> CommandResult` | Put an item from your inventory into one of your bots' packs (^pack: its general slots and the bags in them, carried, not worn): onto a stack of the same, a bag into a free slot, anything else into a bag with room. A bag must be empty. Not while engaged or trading. |
| `async pack_list(bot_name: str, timeout: float = 4) -> tuple[list[PackItem], int]` | What one of your bots carries in its pack ([PackItem], best read once per town trip), and how many more things it has room for. |
| `async pack_take(bot_name: str, slot: int, timeout: float = 4) -> CommandResult` | Take back what's in a pack slot (PackItem.Slot) of one of your bots: it comes to your cursor (put it away with move_item). A bag only when it's empty; not a lore item you already have. |
| `async pet(command: str \| int) -> CommandResult` | Command your pet, as /pet: "attack" (your target), "back off", "follow", "guard", "taunt on", "hold", "sit", ... (PET_COMMANDS), or EQEmu's pet command number. |
| `async pick_up(item_id: int) -> CommandResult` | Pick up a ground spawn (an item lying on the floor: the ground_spawns table, a key in a wing, a tradeskill part) of this item, the nearest up, as a click on it: stand within 25 of it first; refused with where the nearest one is otherwise. It comes to the cursor, as for a player: put it away after (move_item to a free slot). |
| `async pickpocket(spawn: Spawn \| int \| None = None, timeout: float = 5) -> PickPocket` | Pick pockets, as the client's Pick Pockets button: an NPC (default: your target; one given is targeted first) within 20 units, not a pet or a player, a humanoid, monster, giant or lycanthrope no more than 5 levels above you. The server rolls it: an item it carries that isn't magic, no-drop, worn or one you can't hold (lore) goes to your first free bag slot, or some of its coin to your purse, or nothing; 1 time in 20 it notices ("Stop thief!") and attacks you (Caught). Once every 8 seconds ("Ability recovery time not yet met." before that: Error). Needs the Pick Pockets skill (rogues; train it once at your guildmaster with train_skill); each try can raise it. |
| `async raid_invite(who: Spawn \| str \| None = None) -> CommandResult` | Invite into your raid (making one with you and your group if you have none), as the raid window's invite: a player who is ungrouped or leads a group (the group comes too), or a bot of yours (ungrouped or leading a bot group). A headless character accepts a guildmate's invite by itself. None: your target. |
| `async raid_move(who: Spawn \| str, group: int \| None) -> CommandResult` | Put a raid member in raid group 0-11, or in no group (None), as dragging a name in the raid window (the raid leader's right). |
| `async raid_remove(who: Spawn \| str \| None = None) -> CommandResult` | Take a member out of the raid (the raid leader's right); None: leave the raid yourself. |
| `async recover_corpses(zone: str = , x: float = 0.0, y: float = 0.0, z: float = 0.0) -> CommandResult` | Have the server recover your corpses, as a GM would (server rule HeadlessClients:RecoverCorpses; refused, with why, when it's off): every corpse of yours, from wherever it lies, buried ones too, brought to your feet and given a 100% resurrection; loot them after. In `zone` at (x, y, z): moved there first (another zone: only the move, so call it again once you're in); empty and 0: where you stand. "no corpses to recover" when there are none. |
| `register_command(name: str, handler: Callable) -> None` | Add a slash command for DoCommand: handler(rest_of_line), sync or async. |
| `register_tlo(name: str, getter: Callable[[], Any]) -> None` | Add a Top-Level Object, read with bot.TLO(name). |
| `async retrieve_parcel(npc: Spawn \| int, parcel: "Parcel") -> CommandResult` | Take a parcel (Merchant.Parcels) from an open parcel merchant's window into your bags. |
| `async route_length(x: float, y: float, z: float \| None = None, timeout: float = 5) -> float \| None` | How far a walk to (in-game x, y, z) would be along the navmesh, without walking; None if there's no way there. A walk under way carries on. |
| `async route_path(x: float, y: float, z: float \| None = None, timeout: float = 5) -> list[tuple[float, float, float]] \| None` | The points of the walk to (in-game x, y, z) along the navmesh, in order (at most about 120), without walking; None if there's no way there. |
| `async run(plugins: list[MQPlugin] \| str \| None = None, frame_ms: int = 100) -> None` | Run plugins until the bot disconnects: on_load, then on_frame every frame, then on_clean. |
| `async say(text: str, language: int = 0) -> CommandResult` |  |
| `async scribe(scroll: Item, book_slot: int \| None = None) -> CommandResult` | Scribe a spell scroll from your inventory into the spellbook, as the client: pick it up, write it into a free page. |
| `async sell(npc: Spawn \| int, item: Item \| int, quantity: int = 0) -> CommandResult` | Sell an item from your inventory (all of a stack by default) to an open merchant. Never a bag with things in it: the server sells it with them, paying for the bag alone (Client::Handle_OP_ShopPlayerSell has no check; the client's own window does). |
| `async send_money(npc: Spawn \| int, to: str, platinum: int, note: str = ) -> CommandResult` | Send platinum you carry as a parcel to a character, at a parcel merchant whose window is open (the server stages it from your purse, as the client's coin move into the parcel window does). One parcel every 30 seconds, as for items. |
| `async send_parcel(npc: Spawn \| int, item: Item \| int, to: str, note: str = , quantity: int = 0) -> CommandResult` | Send an item from your inventory (all of a stack by default) as a parcel to a character, at a parcel merchant whose window is open. Not attuned items, nor no-drop ones unless the server's World:FVNoDropFlag lets them be traded. The server allows one parcel every 30 seconds (Parcel:ParcelDeliveryDelay); a refusal comes as the merchant's tell. |
| `async sit(sit: bool = True) -> CommandResult` |  |
| `async spawn_bots(names: list[str], group: bool = True, pause: float = 1.5) -> list[Spawn]` | Spawn your EQEmu bots (^botspawn) and, by default, invite them so they follow you. |
| `async spawn_query(zone_id: int, names: list[str] \| tuple[str, ...]) -> SpawnQueryResult \| None` | Which NPCs of these names are alive in zone `zone_id` (instance 0) right now, any zone, not only this character's: the server's own answer, where a respawn timer in the database says only "may be up". Names as npc_types has them or their clean names ("Cazic_Thule", "cazic thule"); case, '#', '_' and the spawn number are ignored. A zone that isn't up answers zone_up False. None when the server didn't answer (a server without the query: its SpawnQueryCommand is from 8 Dec 2026). |
| `async stand() -> CommandResult` |  |
| `async start(timeout: float = 60) -> None` | Connect, authenticate and wait for the first snapshot. |
| `async stop() -> CommandResult` | Stop walking. |
| `async stopcast() -> CommandResult` |  |
| `async surface(timeout: float = 30) -> MoveResult` | Under water: swim straight up to the surface for air (Me.Air: seconds left). The MoveResult when there, or REFUSED with why not (not under water, something solid above). |
| `async target(spawn: Spawn \| int \| None) -> CommandResult` | Target a spawn (or None to clear). The result means 'asked'; check bot.Target after. Targeting yourself (a port, a bind, a corpse summon cast on you) turns auto-attack off first: left on, every round says "Try attacking someone other than yourself". |
| `async task_accept(task_id: int) -> CommandResult` | Accept a task the last task selector offered you (Me.TaskOffers), as the task window's Accept. Refused when it isn't offered; the server then checks its NPC (gone, or over 60 away: nothing happens) and, for a shared task, the group or raid. Me.Tasks shows it once taken. |
| `async task_quit(task_id: int) -> CommandResult` | Drop a task you hold (Me.Tasks), as the task window's Quit (a shared task's through world). Refused when you hold no such task. |
| `async tell(to: str, text: str, language: int = 0) -> CommandResult` |  |
| `async train_skill(trainer: Spawn \| int, skill: int, times: int = 1) -> CommandResult` | Train a skill at your class's guildmaster (stand within reach of it), as the training window: `skill` is EQ's skill number (48 Pick Pockets, 42 Sneak, 29 Hide...), trained `times` times (at most 50), a practice point and some coin each; a skill you have never had starts at its first value. The server checks the trainer, your class, your points and the cap; the new value comes as a SkillUp event ("skill" handlers). |
| `async use_item(item: Item \| int) -> CommandResult` | Right-click an item (or a slot): its click effect, a potion or food, or a tome, which teaches you its discipline. |
| `async wait_closed() -> None` |  |
| `async wait_for(predicate: Callable[[list], object], timeout: float \| None = None)` | Wait until predicate(changes) is true for a frame (changes: StateMirror.apply's list; the TLOs are the new frame's when it runs), instead of polling: e.g. wait_for(lambda ch: any(k == "hater_added" for k, _ in ch), 5). Returns its value, None on a timeout or a disconnect. The predicate is also tried once now, with no changes. |
| `wait_zoned(timeout: float = 90) -> "asyncio.Task[ZoneChange]"` | Wait for the next zone change to finish: ARRIVED or REFUSED ("TIMEOUT" if neither). |
| `walk_time(distance: float, margin: float = 30.0) -> float` | A timeout for walking `distance` units at your run speed: routes wind (half as far again as the straight line), plus `margin` seconds for doors, lifts and the start. With no speed known (rooted, or an older server) it assumes 10 units a second. |
| `async zone_plan(short_name: str, number: int = 0, timeout: float = 5) -> tuple[float, float] \| None` | The walk zone_to would take to this zone's zone line for a neighbouring zone, without walking: (its length, how much of it is a swim), or None if there's no way there. A walk under way carries on. |
| `async zone_to(short_name: str, timeout: float \| None = None, number: int = 0) -> ZoneChange` | Walk to this zone's zone line for a neighbouring zone (see Zone.Exits) and through it: the one with the shortest walk from here, or zone point `number` (a zone with several ways into another). |

### CommandResult

| Field | Type | |
|---|---|---|
| `ok` | `bool` |  |
| `error` | `str` |  |
| `spawns` | `SpawnQueryResult \| None` | a spawn_query's answer |

### Refused

The server refused the session (reason is the RefusedReason name).

### MQPlugin

| Property | |
|---|---|
| `name` |  |

| Method | |
|---|---|
| `async on_clean() -> None` | Called once when the bot stops running. |
| `async on_frame() -> None` | Called every frame while connected. Keep it quick; start tasks for long work. |
| `async on_load() -> None` | Called once before the first frame. |

### load_plugins

`load_plugins(directory: str, bot: "Bot") -> list[MQPlugin]`

Instantiate every MQPlugin subclass found in directory/*.py (files starting with _ are skipped).

## Top-level objects (TLOs)

### Me

| Field | Type | |
|---|---|---|
| `ID` | `int` |  |
| `Name` | `str` |  |
| `Level` | `int` |  |
| `ClassID` | `int` |  |
| `RaceID` | `int` |  |
| `CurrentHPs` | `int` |  |
| `MaxHPs` | `int` |  |
| `CurrentMana` | `int` |  |
| `MaxMana` | `int` |  |
| `CurrentEndurance` | `int` |  |
| `MaxEndurance` | `int` |  |
| `X` | `float` |  |
| `Y` | `float` |  |
| `Z` | `float` |  |
| `Heading` | `float` |  |
| `TargetID` | `int` |  |
| `Sitting` | `bool` |  |
| `Combat` | `bool` | auto-attack on |
| `CastingID` | `int` | 0 if not casting |
| `Gems` | `tuple` | Gem, by slot |
| `Buffs` | `tuple` | Buff |
| `Platinum` | `int` |  |
| `Gold` | `int` |  |
| `Silver` | `int` |  |
| `Copper` | `int` |  |
| `Haters` | `tuple` | spawn ids of NPCs with you on their hate list |
| `Weight` | `int` | carried weight |
| `Capacity` | `int` | carry more than this (your STR) and you're encumbered |
| `RaceBit` | `int` | your bit in Item.Races |
| `ExpPct` | `float` | progress through your level, 0-100 (MQ2 Me.PctExp) |
| `AAExpPct` | `float` | progress to your next AA point, 0-100 (MQ2 Me.PctAAExp) |
| `AAPoints` | `int` | unspent AA points |
| `AASplit` | `int` | share of experience going to AA, 0-100 |
| `RunSpeed` | `float` | how fast a walk goes now, units per second (0: rooted, or an older server) |
| `Disciplines` | `tuple` | spell ids of the disciplines you know (bot.discipline()) |
| `GameHour` | `int` | the zone's EQ hour, 1-24 (0: an older server); an EQ hour is 3 real minutes |
| `Air` | `int` | seconds of air left under water (full whenever you can breathe; at none you drown) |
| `MaxAir` | `int` | seconds of air at most (Stamina, Lung Capacity) |
| `InWater` | `bool` | in water (the server's water map at our position: swimming, head above or under) |
| `Mounted` | `bool` | on a mount (a horse, a drogmor): the server moves us at its speed; it meditates as sitting |
| `BankMoney` | `int` | the coin in our bank, in copper (bot.bank_coin moves it, beside a banker) |
| `Gender` | `int` | 0 male, 1 female, 2 neutral |
| `Resists` | `Resists` | magic, cold, fire, poison, disease now |
| `GearResists` | `Resists` | the same without our buffs: base, gear, AAs (all zero from an older server) |
| `Expedition` | `'Expedition \| None'` | the expedition you are a member of (None: none, or an older server) |
| `Lockouts` | `tuple` | Lockout, your expedition lockouts not yet run out |
| `Ducking` | `bool` | crouched (bot.duck()) |
| `TaskOffers` | `tuple` | TaskOffer, the last task selector's offers to you until one is accepted (bot.task_accept) |
| `Tasks` | `tuple` | Task, the tasks you hold |

| Property | |
|---|---|
| `Casting` |  |
| `Encumbered` |  |
| `Engaged` | In combat: some NPC has you on its hate list. |
| `Loc` |  |
| `Money` | All carried coin, in copper. |
| `Night` | EQ night, 21:00 to 7:00 (when the night spawns of Kithicor and others are up). |
| `PctEndurance` |  |
| `PctHPs` |  |
| `PctMana` |  |
| `Standing` |  |

| Method | |
|---|---|
| `Buff(name: str) -> Buff \| None` | Your buff whose name contains `name` (case-insensitive). |
| `Gem(n: int \| str) -> Gem \| None` | Gem n (1-based), or the gem holding a spell by name (case-insensitive). |
| `from_pb(m: pb.Self) -> "Me"` |  |

### Expedition

The expedition (dynamic zone) you are a member of: an instance of `Zone` a quest made for its members (CreateExpedition). In its
zone, Zone.InstanceID is InstanceID. bot.dz_quit() leaves it, as /dzquit.

| Field | Type | |
|---|---|---|
| `ID` | `int` |  |
| `Name` | `str` |  |
| `Zone` | `str` | its zone's short name |
| `ZoneID` | `int` |  |
| `InstanceID` | `int` |  |
| `Leader` | `str` |  |
| `Members` | `tuple` | every member's name, yours too (clients only: bots aren't members) |
| `SecondsLeft` | `int` | till the instance ends (its members are then moved to the safe return) |
| `Locked` | `bool` | no new members |
| `MinPlayers` | `int` |  |
| `MaxPlayers` | `int` |  |

| Method | |
|---|---|
| `from_pb(e) -> "Expedition"` |  |

### Lockout

An expedition lockout not yet run out, as /dzlistlockouts: Event "Replay Timer" (Replay) is the expedition's own.

| Field | Type | |
|---|---|---|
| `Expedition` | `str` |  |
| `Event` | `str` |  |
| `SecondsLeft` | `int` |  |
| `Replay` | `bool` |  |

### Task

A task you hold (solo, shared or a quest) and its steps. It ends when its last required step is done (the server rewards it then).

| Field | Type | |
|---|---|---|
| `TaskID` | `int` |  |
| `Title` | `str` |  |
| `Type` | `int` | TASK_TYPES |
| `SecondsLeft` | `int` | -1: no time limit |
| `Steps` | `tuple` | TaskStep |
| `Description` | `str` |  |

| Property | |
|---|---|
| `Open` | The steps to do now: active and not optional. |

| Method | |
|---|---|
| `from_pb(t) -> "Task"` |  |

### TaskStep

One step (activity) of a task you hold, as the task window shows it. The next Step's open when every one of this Step is done.

| Field | Type | |
|---|---|---|
| `ActivityID` | `int` |  |
| `Step` | `int` |  |
| `Type` | `int` | STEP_TYPES: 1 deliver, 2 kill, 3 loot, 4 speak, 5 explore, 11 touch (a zone entered, a switch clicked), ... |
| `State` | `int` | STEP_HIDDEN (not open yet), STEP_ACTIVE, STEP_DONE |
| `Done` | `int` |  |
| `Goal` | `int` |  |
| `Target` | `str` | the NPC or place named |
| `Description` | `str` |  |
| `Items` | `str` | the items asked (names) |
| `Npcs` | `str` | the NPCs that count: '\|'-separated names (underscores for spaces) or ids |
| `ItemIDs` | `str` | the item ids that count, '\|'-separated |
| `ZoneIDs` | `tuple` | the zones it counts in (empty: any) |
| `ZoneVersion` | `int` |  |
| `Optional` | `bool` |  |
| `DzSwitchID` | `int` |  |
| `Area` | `'tuple \| None'` | an explore step's box: (min_x, min_y, min_z, max_x, max_y, max_z) |

| Property | |
|---|---|
| `Active` |  |
| `Complete` |  |
| `Kind` |  |

| Method | |
|---|---|
| `from_pb(s) -> "TaskStep"` |  |

### TaskOffer

A task an NPC's task selector offers you (the task window's list): bot.task_accept(TaskID) takes it, within 60 of the NPC. A shared
task (Type 1) takes your group or raid in, as the server checks it (members MinPlayers-MaxPlayers, their levels and lockouts).

| Field | Type | |
|---|---|---|
| `TaskID` | `int` |  |
| `Title` | `str` |  |
| `NpcID` | `int` | the offering NPC's spawn id |
| `Npc` | `str` |  |
| `Type` | `int` | 0 a task (solo), 1 shared, 2 a quest (TASK_TYPES) |
| `MinPlayers` | `int` |  |
| `MaxPlayers` | `int` |  |
| `MinLevel` | `int` |  |
| `MaxLevel` | `int` |  |

### Spawn

| Field | Type | |
|---|---|---|
| `ID` | `int` |  |
| `Name` | `str` |  |
| `Type` | `str` | "PC", "NPC", "Pet", "Bot", "Corpse" |
| `Level` | `int` |  |
| `ClassID` | `int` |  |
| `RaceID` | `int` |  |
| `X` | `float` |  |
| `Y` | `float` |  |
| `Z` | `float` |  |
| `Heading` | `float` |  |
| `PctHPs` | `int` |  |
| `OwnerID` | `int` |  |
| `Headless` | `bool` |  |
| `TargetID` | `int` | who it has targeted; for an NPC in combat, who it's hitting |
| `PctMana` | `int` | 0 for spawns without mana |
| `Gender` | `int` | 0 male, 1 female, 2 neutral (the model to draw) |
| `Primary` | `int` | the model of what it holds in its primary hand (IT&lt;n>), 0 if none |
| `Secondary` | `int` | the same for its secondary hand |
| `CastingID` | `int` | the spell it is casting, 0 if none |
| `Status` | `int` | bits: 1 mezzed, 2 rooted, 4 stunned, 8 feared or fleeing, 16 charmed, 32 in water |
| `AggroRange` | `float` | an NPC: the radius it notices you in (0: it never aggros) |
| `AssistRange` | `float` | an NPC: the radius in which it calls others to help |
| `Aggro` | `int` | an NPC with an aggro range: bits 1 hostile on sight (KOS), 2 may aggro (threatening), 4 aggros even a character it cons grey to |
| `Buffs` | `tuple` | an NPC that is fighting (or has us on its hate list): the spells on it (Buff), our slows, roots, mezzes and damage over time |
| `BotSkip` | `int` | one of our own bots: why its AI last didn't cast, in the last 3 s (BOT_SKIPS; 0 nothing refused) |
| `BotSkipType` | `int` | one of our own bots: the bot spell type it refused (1 regular heal, ...; 65535: not a spell's reason) |
| `Loot` | `int` | an NPC's corpse: 1 ours to loot, 2 another group's kill (the server refuses it: "you can't loot it right now"); 0 can't tell |
| `PlayerCorpse` | `bool` | a corpse that was a player's (Type "Corpse" for both: a player's or an NPC's) |

| Property | |
|---|---|
| `AggrosGrey` | It aggros you even when you con grey to it (always-aggro, undead, or at the level the server's aggro rules ignore con from). |
| `Casting` |  |
| `Charmed` |  |
| `CleanName` |  |
| `Distance` | 2D distance from you, as MQ2's Spawn.Distance. |
| `Distance3D` |  |
| `Feared` |  |
| `InWater` | In water (the server's water map at its position: swimming). |
| `KOS` | Hostile on sight to you (its faction toward you scowls): it attacks when it notices you, unless it cons grey to you and isn't one that aggros grey. |
| `Loc` |  |
| `MayAggro` | Its faction toward you is threatening: a quarter chance each time it looks. |
| `Mezzed` |  |
| `Rooted` |  |
| `Stunned` |  |

| Method | |
|---|---|
| `WillAggro(my_level: int, invisible: bool = False) -> bool` | It would aggro you if you came within AggroRange, by the server's rules as far as the spawn tells: hostile to you, not blind to you (invisible), and either not grey to you or one that aggros grey. A 'threatening' one is not counted (it is a chance, MayAggro). |
| `from_pb(s: pb.Spawn, me_x: float, me_y: float, me_z: float) -> "Spawn"` |  |

### Group

As MQ2's Group TLO. Member(0) is you; Members counts everyone else.

| Field | Type | |
|---|---|---|
| `All` | `tuple[GroupMember, ...]` |  |

| Property | |
|---|---|
| `Leader` |  |
| `Members` |  |

| Method | |
|---|---|
| `Member(n: int \| str) -> GroupMember \| None` | Member(0) is you, Member(1..5) the others; or look one up by name. |
| `from_pb(m: pb.Self) -> "Group \| None"` |  |

### GroupMember

| Field | Type | |
|---|---|---|
| `Name` | `str` |  |
| `ID` | `int` | spawn id, 0 if not in this zone |
| `Leader` | `bool` |  |
| `Bot` | `bool` | an EQEmu bot |
| `Buffs` | `tuple` | Buff, what is on them now (their own are Me.Buffs) |

### Raid

As MQ2's Raid TLO: everyone in the raid we are in, ourselves too.

| Field | Type | |
|---|---|---|
| `All` | `tuple[RaidMember, ...]` |  |

| Property | |
|---|---|
| `Groups` | Each raid group in use (0-11) and its members; those in no group are left out (see Ungrouped). |
| `Leader` |  |
| `Members` |  |
| `Ungrouped` |  |

| Method | |
|---|---|
| `Group(n: int) -> tuple[RaidMember, ...]` | The members of raid group n (0-11), its leader first. |
| `Member(name: str) -> RaidMember \| None` |  |
| `from_pb(m: pb.Self) -> "Raid \| None"` |  |

### RaidMember

| Field | Type | |
|---|---|---|
| `Name` | `str` |  |
| `ID` | `int` | spawn id, 0 if not in this zone |
| `Group` | `int` | raid group 0-11; RAID_GROUPLESS (or anything 12 and up) when in no group |
| `GroupLeader` | `bool` |  |
| `RaidLeader` | `bool` |  |
| `Bot` | `bool` | an EQEmu bot |
| `Class` | `int` |  |
| `Level` | `int` |  |

### Zone

| Field | Type | |
|---|---|---|
| `ID` | `int` |  |
| `InstanceID` | `int` |  |
| `ShortName` | `str` |  |
| `Name` | `str` | long name, as MQ2's Zone.Name |
| `Exits` | `tuple` | ZoneExit, one per neighbouring zone |

| Method | |
|---|---|
| `Exit(short_name: str) -> "ZoneExit \| None"` |  |
| `from_pb(z: pb.ZoneInfo) -> "Zone"` |  |

### ZoneExit

| Field | Type | |
|---|---|---|
| `Zone` | `str` | short name of the zone it leads to |
| `ZoneID` | `int` |  |
| `X` | `float` | where the zone line is; +-999999 means "anywhere along this axis" |
| `Y` | `float` |  |
| `Z` | `float` |  |

## What you carry and cast

### Item

| Field | Type | |
|---|---|---|
| `Slot` | `int` |  |
| `ID` | `int` |  |
| `Name` | `str` |  |
| `Charges` | `int` |  |
| `Container` | `bool` |  |
| `AC` | `int` |  |
| `HP` | `int` |  |
| `Mana` | `int` |  |
| `Endurance` | `int` |  |
| `STR` | `int` |  |
| `STA` | `int` |  |
| `AGI` | `int` |  |
| `DEX` | `int` |  |
| `WIS` | `int` |  |
| `INT` | `int` |  |
| `CHA` | `int` |  |
| `Damage` | `int` |  |
| `Delay` | `int` |  |
| `Slots` | `int` | bitmask of worn slots it fits |
| `ReqLevel` | `int` |  |
| `Weight` | `float` |  |
| `Price` | `int` | copper: its value, or for a merchant's item what it costs |
| `NoDrop` | `bool` |  |
| `Lore` | `bool` |  |
| `Magic` | `bool` |  |
| `BagSlots` | `int` |  |
| `BagSize` | `int` |  |
| `ItemType` | `int` |  |
| `Usable` | `bool` | its holder (you, or the bot wearing it) can wear it at its level |
| `Classes` | `int` | bitmask: bit (class - 1) |
| `Races` | `int` | bitmask of EQ race bits (see RaceBit on Me / BotGear) |
| `ScrollSpell` | `int` | a spell scroll: the spell it teaches |
| `ScrollLevel` | `int` | ... the level your class learns it (0: not your class) |
| `BagWR` | `int` | containers: weight reduction, percent |
| `BagType` | `int` | containers: EQ bag type (0-8 storage; 9 and up tradeskill: mixing bowl, forge...) |
| `AugType` | `int` | an augment: the socket types it fits, a bitmask (bit n-1: socket type n); 0 for anything else |
| `AugRestrict` | `int` | an augment: what it may go in (0 anything, 1 armour, 2 weapons, 3 one-handed, 4 two-handed ...) |
| `AugDistiller` | `int` | an augment: the item id of the distiller that removes it whole (0: none needed) |
| `AugSockets` | `tuple` | an item with sockets: the type of each of the six (0: none there) |
| `Augs` | `tuple` | ... and the item id in each (0: empty); () when none is in |

| Property | |
|---|---|
| `Banked` |  |
| `IsAugment` |  |
| `StorageBag` | A container for carrying things (a bag, pouch, backpack, chest, quiver), not a tradeskill one. |
| `Worn` |  |

| Method | |
|---|---|
| `Fits(slot: int) -> bool` | Can it be worn in this slot? Never an augment: its slots are the items it goes into, not where it's worn (no client equips one; the guild's leaders and bots wore Bluegreen Rocks on their fingers until 9 Nov). |
| `FreeSockets() -> list[int]` | Indexes (0-5) of the sockets with nothing in them. |
| `UsableBy(class_id: int, race_bit: int, level: int) -> bool` | Whether someone of this class, race and level could wear it. |
| `from_pb(i: pb.Item) -> "Item"` |  |

### Buff

| Field | Type | |
|---|---|---|
| `ID` | `int` |  |
| `Name` | `str` |  |
| `Ticks` | `int` | 6-second ticks left; -1 permanent |
| `Slot` | `int` | its slot in the buff window, 0 first (a dispel takes the first it can; a new buff goes in the first free one) |

| Property | |
|---|---|
| `Duration` | Seconds left (inf if permanent). |

### Gem

| Field | Type | |
|---|---|---|
| `Slot` | `int` | 1-based, as /cast 1 and MQ2's Me.Gem[1] |
| `ID` | `int` |  |
| `Name` | `str` |  |
| `Ready` | `bool` | not refreshing, not casting, not memorising |

### BookSpell

| Field | Type | |
|---|---|---|
| `ID` | `int` |  |
| `Name` | `str` |  |
| `Level` | `int` |  |
| `Slot` | `int` | its page in the book |

### Resists

Resists now (base, gear, buffs, AAs), as the inventory window shows them.

| Field | Type | |
|---|---|---|
| `Magic` | `int` |  |
| `Cold` | `int` |  |
| `Fire` | `int` |  |
| `Poison` | `int` |  |
| `Disease` | `int` |  |

| Method | |
|---|---|
| `from_pb(r: pb.Resists) -> "Resists"` |  |

### BotGear

One of your EQEmu bots and what it wears (Item.Slot is the worn slot).

| Field | Type | |
|---|---|---|
| `ID` | `int` |  |
| `Name` | `str` |  |
| `ClassID` | `int` |  |
| `RaceID` | `int` |  |
| `Level` | `int` |  |
| `RaceBit` | `int` |  |
| `Equipment` | `tuple` |  |
| `Resists` | `Resists` |  |
| `Buffs` | `tuple` | Buff, what is on it now, with slots |
| `GearResists` | `Resists` | without its buffs: base, gear, AAs (all zero from an older server) |

| Method | |
|---|---|
| `Worn(slot: int) -> "Item \| None"` |  |
| `from_pb(b: pb.BotGear) -> "BotGear"` |  |

### PackItem

Something one of your bots carries in its pack (Bot.pack_list): its slot there, the item, how many,
and whether it's a bag (the bags hold the rest).

| Field | Type | |
|---|---|---|
| `Slot` | `int` |  |
| `ID` | `int` |  |
| `Count` | `int` |  |
| `Name` | `str` |  |
| `Bag` | `bool` |  |

## Results and events

### MoveResult

How a /moveto ended: "ARRIVED", "STOPPED", "STUCK", "NO_PATH", "ZONE_LINE", "LOCKED" (a door
on the way that it has no key for) or "REFUSED" (the server didn't take the command: Error says
why, e.g. the rate limit, casting, or not being in a zone yet).

| Field | Type | |
|---|---|---|
| `Status` | `str` |  |
| `X` | `float` |  |
| `Y` | `float` |  |
| `Z` | `float` |  |
| `Error` | `str` |  |
| `Nav` | `tuple[NavNote, ...]` | what the walk found wrong with the navmesh, if anything |

| Property | |
|---|---|
| `Loc` |  |

### NavNote

Where a walk found the zone's navmesh wanting (MoveResult.Nav). Kind: "no_mesh_here" (none
where we stood), "no_mesh_there" (none at the destination), "not_connected" (no way between:
Closest is where it gets nearest), "stuck" (walked into something it says isn't there), or a gap
the walk went round: "off_mesh", "straight_walk" (To: where it stepped or walked to); and doors it
couldn't open: "locked", "door_wont_open".
Points are (x, y, z).

| Field | Type | |
|---|---|---|
| `Kind` | `str` |  |
| `At` | `tuple[float, float, float]` |  |
| `To` | `tuple[float, float, float]` |  |
| `Closest` | `tuple[float, float, float]` |  |

### LootResult

| Field | Type | |
|---|---|---|
| `CorpseID` | `int` |  |
| `ok` | `bool` |  |
| `Error` | `str` |  |
| `Items` | `tuple` | what came off the corpse |
| `Platinum` | `int` |  |
| `Gold` | `int` |  |
| `Silver` | `int` |  |
| `Copper` | `int` |  |
| `Left` | `tuple` | what's still on it (no room for it, or it wouldn't come) |

### Merchant

An open merchant window: what it sells (Item.Slot is the merchant slot, Item.Price the cost).
A parcel merchant also lists the parcels waiting for you.

| Field | Type | |
|---|---|---|
| `NpcID` | `int` |  |
| `Items` | `tuple` |  |
| `ParcelMerchant` | `bool` |  |
| `Parcels` | `tuple` | Parcel |

| Method | |
|---|---|
| `Find(name: str) -> "Item \| None"` |  |

### Parcel

A parcel waiting for you at the parcel merchants (any of them). ItemID 99990 is coin
(Quantity: copper).

| Field | Type | |
|---|---|---|
| `Slot` | `int` |  |
| `ItemID` | `int` |  |
| `Name` | `str` |  |
| `Quantity` | `int` |  |
| `From` | `str` |  |
| `Note` | `str` |  |
| `Sent` | `int` | unix time |

### Consider

A /consider answer. Color is "green", "lightblue", "blue", "white", "yellow", "red" or "grey".

| Field | Type | |
|---|---|---|
| `SpawnID` | `int` |  |
| `Color` | `str` |  |
| `Faction` | `str` |  |
| `PctHPs` | `int` |  |

| Property | |
|---|---|
| `Safe` | An easy fight: green, light blue or blue. |

### Death

| Field | Type | |
|---|---|---|
| `Killer` | `str` |  |
| `CorpseID` | `int` |  |
| `SpellID` | `int` |  |
| `Damage` | `int` |  |

### SkillUp

A skill (or language: SkillID 100 and up) went up to Value.

| Field | Type | |
|---|---|---|
| `SkillID` | `int` |  |
| `Name` | `str` |  |
| `Value` | `int` |  |

| Property | |
|---|---|
| `Line` | What the client prints for it. |

### PickPocket

What a pick pockets came to (Bot.pickpocket): Result "item" (Item is its name, put in your first free bag slot by the server),
"platinum", "gold", "silver" or "copper" (Coin of them, in your purse), or "nothing" (failed, or nothing to take; Error says why
when the server said, or no answer came). Caught: the victim noticed ("Stop thief!") and has you on its hate list.

| Field | Type | |
|---|---|---|
| `SpawnID` | `int` |  |
| `Result` | `str` |  |
| `Coin` | `int` |  |
| `Item` | `str` |  |
| `Skill` | `int` |  |
| `Caught` | `bool` |  |
| `Error` | `str` |  |

### ZoneChange

A zone change: "LEAVING" (on the way), "ARRIVED" (in Zone, state is fresh) or "REFUSED".

| Field | Type | |
|---|---|---|
| `Status` | `str` |  |
| `Zone` | `str` | short name |
| `ZoneID` | `int` |  |
| `Detail` | `str` |  |

### Chat

| Field | Type | |
|---|---|---|
| `Channel` | `str` | "SAY", "TELL", "GROUP", ... |
| `From` | `str` |  |
| `To` | `str` |  |
| `Text` | `str` |  |
| `Line` | `str` | as the client prints it |

### Message

| Field | Type | |
|---|---|---|
| `Type` | `int` | chat colour / message type |
| `Line` | `str` |  |
| `StringID` | `int` |  |

## Other classes

### AaResult

Bot.activate_aa's answer. ok, or why not: `reason` is one of AA_REASONS ("not owned", "recast", "target", ...), "unsupported" (a
server without the command: AltActivateCommand is from 17 Dec 2026), or "" for another failure (not connected, no answer);
`ready_in` is the seconds until the ability is ready again on a "recast" refusal.

| Field | Type | |
|---|---|---|
| `ok` | `bool` |  |
| `error` | `str` |  |
| `spawns` | `SpawnQueryResult \| None` |  |
| `reason` | `str` |  |
| `ready_in` | `float` |  |

| Method | |
|---|---|
| `of(res: CommandResult) -> "AaResult"` |  |

### GroundSpawnSeen

Where the nearest ground spawn of an item that's up lies in your zone (Bot.locate_ground_spawn). picked: it was within reach,
so the click picked it up (it's on the cursor now: put it away).

| Field | Type | |
|---|---|---|
| `item_id` | `int` |  |
| `x` | `float` |  |
| `y` | `float` |  |
| `z` | `float` |  |
| `distance` | `float` |  |
| `picked` | `bool` |  |

### SpawnQueryResult

Bot.spawn_query's answer: whether the zone (instance 0) is up, and the matching NPCs alive in it.

| Field | Type | |
|---|---|---|
| `zone_id` | `int` |  |
| `zone_up` | `bool` |  |
| `npcs` | `tuple` |  |

### SpawnSeen

One NPC a SpawnQuery found alive in its zone right now.

| Field | Type | |
|---|---|---|
| `spawn_id` | `int` |  |
| `npc_type_id` | `int` |  |
| `name` | `str` |  |
| `x` | `float` |  |
| `y` | `float` |  |
| `z` | `float` |  |
| `hp_pct` | `int` |  |
| `engaged` | `bool` |  |

## Slash commands

`await bot.DoCommand(line)` runs these, MacroQuest-style; a plugin adds its own with `bot.register_command(name, handler)`. GM commands are said: `/say #zone qeynos` (if the account's status allows them). EQEmu bot commands go through `/bot`: `/bot follow` is said as `^follow`.

`/attack`, `/auc`, `/auction`, `/bot`, `/cast`, `/con`, `/consider`, `/disband`, `/disc`, `/discipline`, `/doability`, `/duck`, `/dzquit`, `/face`, `/g`, `/gsay`, `/gu`, `/guildsay`, `/hail`, `/invite`, `/jump`, `/loot`, `/memspell`, `/moveto`, `/msg`, `/ooc`, `/pet`, `/rsay`, `/s`, `/say`, `/shout`, `/sit`, `/stand`, `/stopcast`, `/t`, `/target`, `/tell`, `/travelto`, `/zoneto`

## Constants

| Name | Value |
|---|---|
| `AA_REASONS` | `('no such ability', 'not owned', 'passive', "can't use", 'charges', 'recast',...` |
| `ABILITIES` | `{'backstab': 8, 'bash': 10, 'slam': 10, 'dragon punch': 21, 'tail rake': 21, ...` |
| `BAG_SLOTS_BEGIN` | `4010` |
| `BANK_BAGS_BEGIN` | `6210` |
| `BANK_SLOTS` | `(2000, 2001, 2002, 2003, 2004, 2005, 2006, 2007, 2008, 2009, 2010, 2011, 2012...` |
| `BOT_SKIPS` | `{0: '', 1: 'incapacitated', 2: 'held', 3: 'catching up', 4: 'no mana', 5: 'ou...` |
| `CHAT_AUCTION` | `4` |
| `CHAT_GROUP` | `2` |
| `CHAT_GUILD` | `0` |
| `CHAT_OOC` | `5` |
| `CHAT_RAID` | `15` |
| `CHAT_SAY` | `8` |
| `CHAT_SHOUT` | `3` |
| `CHAT_TELL` | `7` |
| `CURSOR_SLOT` | `33` |
| `GENERAL_SLOTS` | `(23, 24, 25, 26, 27, 28, 29, 30, 31, 32)` |
| `LANGUAGES` | `{0: 'Common Tongue', 1: 'Barbarian', 2: 'Erudian', 3: 'Elvish', 4: 'Dark Elvi...` |
| `PET_COMMANDS` | `{'health': 0, 'leader': 1, 'attack': 2, 'qattack': 3, 'follow': 4, 'guard': 5...` |
| `RAID_GROUPLESS` | `4294967295` |
| `SDK_VERSION` | `'eqmq/0.29'` |
| `STEP_ACTIVE` | `1` |
| `STEP_DONE` | `2` |
| `STEP_HIDDEN` | `0` |
| `WORLD_CONTAINER` | `1000` |
| `WORLD_SLOT` | `4000` |
| `WORN_SLOTS` | `{'charm': 0, 'ear1': 1, 'head': 2, 'face': 3, 'ear2': 4, 'neck': 5, 'shoulder...` |
