# LegacyRuntime: the Fallout part

This folder is the Fallout 3 / New Vegas part of [LegacyRuntime](../README.md).
It was its own DLL, FalloutRuntime, until the runtimes merged; the text below
still calls it that.

**Makes Fallout 3 and New Vegas guns work like guns.** Skyrim only knows
swords, bows and crossbows; FalloutRuntime teaches it pistols, rifles and
automatic weapons.

## What it does for you

- **Guns are held and animated as guns.** Each converted weapon uses its own
  Fallout stance and animations instead of being treated like a crossbow.
- **Real gunfire.** Each shot fires when the gun's animation fires it, so an
  automatic weapon sprays at its real rate instead of Skyrim's one-bolt pace.
- **Magazines and reloading.** Guns fire until their magazine is empty, then
  reload. Press the reload key (default **mouse button 4**) to reload early.
- **The right ammo.** A gun only fires ammunition it accepts. If you're
  holding the wrong kind, it swaps to one you carry; with none, you hear the
  empty click.
- **Iron sights.** Hold the zoom key (default **right mouse**) to raise the gun
  and aim down its sights.
- **Moving parts.** Slides, bolts and magazines move when the gun fires and
  reloads.
- **Pip-Boy sleeves.** Outfits show their cut-away left sleeve under the
  Pip-Boy and their full sleeve without it, as in Fallout.

### Changing the keys

Set them under `[Guns]` in `Data\SKSE\Plugins\LegacyRuntime\LegacyRuntime.ini` with the
[virtual-key code](https://learn.microsoft.com/windows/win32/inputdev/virtual-key-codes)
of the key you want, in decimal:

```ini
[Guns]
ReloadKey=82
ZoomKey=2
```

## Should I keep it enabled?

Yes, if you play Fallout 3 or New Vegas. Without it, Fallout guns can't be
fired properly. It does nothing in other games.

**Still in progress:** the on-screen ammo counter is not switched on yet.

**Dismemberment:** a killing blow from a Fallout weapon can sever or blow off
a crippled limb, on humans and Fallout creatures alike. As in New Vegas, a severed
limb drops where it was with its clothing and a bloody end, the body shows a stump,
and explosions (a Fat Man nuke, grenades) take off the limbs nearest the blast.
Blood sprays from both ends and lands on what is around; robots spark. Bodies with no stumps of their
own (Skyrim's, Oblivion's) borrow New Vegas's, fitted to the body and what it wears. On by default with a Fallout game installed; turn it off with `Enabled=0` under
`[Dismemberment]` in `LegacyRuntime.ini`.

---

## For developers

- **Gun routing** (`../legacy/guns.cpp`): a WEAP listed in a `<plugin>.guns.json` sidecar
  gets hand type 13 and the `iGun*` graph variables the patched humanoid graphs
  branch on. [asset_convert_falloutnv.md](../../docs/commentary/asset_convert_falloutnv.md#gun-graph)
- **The shot, reload key and ammo** (`../legacy/fire.cpp`), **iron sights** (`zoom.cpp`)
  and **gun parts** (`parts.cpp`) ride on the routing.
  [tes_runtime_guns.md](../../docs/commentary/tes_runtime_guns.md)
- **Pip-Boy sleeves and unclaimed addons** (`pipboy.cpp`): after the biped
  attaches worn models, an actor wearing a Pip-Boy ARMO that
  `<plugin>.armor.json` lists gets its `PipBoyOn*` shapes shown and
  `PipBoyOff*` hidden; an outfit's addon in a slot the ARMO does not claim
  (power armor's left gauntlet) draws like skin, so a left glove can replace
  it without unequipping the outfit. A worn Pip-Boy, glove or gauntlet keeps
  its own slot over the outfit's parts whatever the equip order, as in New
  Vegas (the placement, `Biped::PlaceAddon`, is wrapped).
  [asset_convert_falloutnv.md](../../docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves)
- **HUD ammo counter** (`../legacy/hud.cpp`): a held gun's "loaded/reserve", and for a
  pair a second counter on the left for the left gun.
- **Limb severing** (`../legacy/sever.cpp`, effects in `../legacy/sever_effects.cpp`):
  New Vegas's hit path on every hit, alive or dead: the struck part's limb condition, the
  part's damage multiplier on ranged hits, and after a hit that leaves the body dead the
  `CheckDismemberOrExplode` roll on a crippled limb (corpses included); the limb's triangles
  come off every worn shape (`../legacy/sever_mesh.cpp`: by the FO3 section authored on them, else by the plane of the
  stump's cap), with the limb, debris, explosion, blood spray and stains.
  A sever clones the actor's own limb and its skinned shapes as a havok piece in place
  (`../legacy/sever_limb.cpp`); a body without caps borrows the sidecar's `cap_bodies`
  (`BSModelDB::Demand`), stretched to its own outline. Explosions strike the two parts nearest the blast. Creatures resolve through the sidecar's `aliases`. Cuts and limb conditions persist in
  the co-save (records `SEVR`, `SEVL`). `[Dismemberment] Enabled`.
  [asset_convert_falloutnv.md](../../docs/commentary/asset_convert_falloutnv.md#dismemberment)

Reads `Data\SKSE\Plugins\LegacyRuntime\*.guns.json`, `*.armor.json`,
`*.terminals.json`, `*.bodyparts.json` and `LegacyRuntime.ini`'s `[Guns]` and `[Dismemberment]`. Log: `LegacyRuntime.log`.
Entry: `fallout_part.cpp`; `..\legacy\build.bat` builds it into
`..\dist\LegacyRuntime.dll`.
