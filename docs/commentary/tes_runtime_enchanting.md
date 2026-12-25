# tes_runtime/legacy/enchanting.cpp - enchanting altars and Morrowind's enchanters

**Code:** `tes_runtime/legacy/enchanting.{h,cpp}`, `spellmaking_math.cpp` (`MorrowindEnchantCost`),
`legacy/conversation.cpp` (the service row), `script_convert/command_rows.py` (`ShowEnchantment`).

Both open Skyrim's own enchanting menu with no table in use
([the bench](tes_runtime_alchemy.md#crafting-bench)).

- [The altar](#altar)
- [The enchanter](#enchanter)
- [The price](#price)
- [Engine facts](#engine-facts)

<a id="altar"></a>
## The altar

Oblivion's Altar of Enchanting runs `ShowEnchantment`. The converted script sends the mod event
`LegacyRuntimeEnchanting`, and the runtime opens the menu for the player, at the player's own skill.

<a id="enchanter"></a>
## The enchanter

In Morrowind a paid enchanter does the work: it never fails, and teaches the player nothing. So while the menu is
open:

- The player's Enchanting is moved to the NPC's value, so items come out as strong as the NPC can make them. It is
  moved back when the menu closes. The player's perks still count.
- The craft button is refused when the price is more than the player carries. Else Skyrim's question
  ("Enchant item?") shows the price under it.
- The gold is paid, to the NPC, when the item is made. That is the moment the menu trains the player's skill, and
  that training is dropped, for disenchanting too.

<a id="price"></a>
## The price

A Morrowind effect costs what OpenMW's `Enchanting::getEffectCosts` gives, times `fEnchantmentValueMult`: a worn
effect counts as 100 seconds, which makes it dear, as in Morrowind. Any other effect costs what Skyrim itself says it
is worth. The sum is bartered with the NPC like a purchase.

<a id="engine-facts"></a>
## Engine facts

`EnchantConstructMenu`'s vtable slot 5 takes every user event. For the craft event it checks the chosen item, soul
and enchantments, then builds a message box from the setting `sEnchantItem`, copying its text; the hook puts the
price in the setting for that one call. Yes runs the crafting function, which ends in the player's `AdvanceSkill`
(a virtual, hooked already for the skill caps). The offsets are in `tes/ids.h` and are the same on 1.5.97, 1.6.1170,
1.7.104 and VR.

After the training the menu reports the bench in use, and there is none:
[the player stands in](tes_runtime_alchemy.md#lent-bench).
