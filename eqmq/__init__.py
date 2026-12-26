"""eqmq: an MQ2-shaped SDK for EQEmu headless characters.

    bot = await eqmq.connect("127.0.0.1", 9100, token=TOKEN, character="Bifar")
    print(bot.Me.Name, bot.Me.PctHPs, bot.Zone.ShortName)
    print(bot.Spawn("npc radius 50"))
"""
from .bot import (AA_REASONS, AaResult, ABILITIES, LANGUAGES, PET_COMMANDS, SDK_VERSION, Bot, CommandResult, Consider, Death, GroundSpawnSeen, LootResult, Merchant, MoveResult, NavNote, PackItem, Parcel, PickPocket, Refused, SkillUp, SpawnQueryResult, SpawnSeen,
                  ZoneChange, bot_order, bot_verb, coin_payable, connect, ground_spawn_seen, with_target)
from .events import Chat, Message
from .network import INetworkClient, ProtobufNetworkClient
from .plugin import MQPlugin, load_plugins
from .proto.headless_pb2 import (CHAT_AUCTION, CHAT_GROUP, CHAT_GUILD, CHAT_OOC, CHAT_RAID, CHAT_SAY,
                                 CHAT_SHOUT, CHAT_TELL)
from .tlo import (BAG_SLOTS_BEGIN, BANK_BAGS_BEGIN, BANK_SLOTS, CURSOR_SLOT, WORLD_CONTAINER, WORLD_SLOT, GENERAL_SLOTS, WORN_SLOTS, Buff, BookSpell, Gem, Group,
                  GroupMember, Item, Me, Raid, RaidMember, RAID_GROUPLESS, Resists, Spawn, Zone, ZoneExit, BotGear, BOT_SKIPS, Expedition, Lockout,
                  Task, TaskOffer, TaskStep, STEP_ACTIVE, STEP_DONE, STEP_HIDDEN)

__all__ = [
    "AA_REASONS", "AaResult", "ABILITIES", "LANGUAGES", "PET_COMMANDS", "Bot", "Refused", "CommandResult", "MoveResult", "NavNote", "ZoneChange", "bot_order", "bot_verb", "with_target", "coin_payable", "Consider", "LootResult", "Death", "SkillUp", "PickPocket", "SpawnQueryResult", "SpawnSeen", "GroundSpawnSeen", "ground_spawn_seen",
    "Gem", "Buff", "BookSpell", "Item", "ZoneExit", "Merchant", "Parcel", "PackItem", "BotGear",
    "WORN_SLOTS", "GENERAL_SLOTS", "CURSOR_SLOT", "WORLD_CONTAINER", "WORLD_SLOT", "BAG_SLOTS_BEGIN", "BANK_SLOTS", "BANK_BAGS_BEGIN", "connect", "INetworkClient", "ProtobufNetworkClient",
    "Me", "Expedition", "Lockout", "Task", "TaskOffer", "TaskStep", "STEP_ACTIVE", "STEP_DONE", "STEP_HIDDEN", "Spawn", "Zone", "Group", "GroupMember", "Raid", "RaidMember", "RAID_GROUPLESS", "BOT_SKIPS", "Resists", "Chat", "Message", "SDK_VERSION", "MQPlugin", "load_plugins",
    "CHAT_SAY", "CHAT_TELL", "CHAT_GROUP", "CHAT_GUILD", "CHAT_OOC", "CHAT_SHOUT", "CHAT_AUCTION", "CHAT_RAID",
]
