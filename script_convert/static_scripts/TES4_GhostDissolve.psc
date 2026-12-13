ScriptName TES4_GhostDissolve extends ActiveMagicEffect Hidden
{Dissolves a TES4 ghost/wraith corpse into the pile of ectoplasm Oblivion
leaves behind, using Skyrim's own ash-pile mechanism.

WHY THIS EXISTS.  An Oblivion ghost's death is VISIBILITY, not motion.
`ghost/death.kf` never lowers the body; NiVisController tracks hide the skin
and reveal the ectoplasm.  A Havok clip carries bone transforms only, so
without this the corpse stands upright in mid-air.

WHY A RACE ABILITY.  The importer puts this effect on an ability the
creature's generated RACE lists, as vanilla does for IceWraithRace
(AbIceWraithFX) and WispRace (AbWisp).  Nearly every ghost is spawned from a
leveled list, and a leveled actor never gets the scripts of the creature its
list picked, but it does get that creature's race.

WHY THE BODY IS SCALED AWAY AND NOT DISABLED.  An attached ash pile is an
ENABLE CHILD of the actor: `Disable()` on the corpse takes the pile with it.
Shrinking the actor removes the body from view while the pile stays, and
activating the pile passes the activation to the corpse, so the ghost stays
lootable for its Ectoplasm exactly as in Oblivion.

See: docs/commentary/tes5_import_actors.md#ghost-dissolve}

; The pile to drop: this creature folder's extracted ectoplasm ACTI, or
; vanilla DefaultAshPileGhost when its skeleton carries none.  Typed Form
; because AttachAshPile takes a base object OR a leveled item list.
Form Property AshPile Auto
{This creature's extracted ectoplasm ACTI (fallback: DefaultAshPileGhost).}

; How long the converted death animation runs, in seconds, so the body is
; not taken away mid-clip.
float Property DeathAnimSeconds = 1.2 Auto
{Decoded duration of this creature's death.kf.}

; What the corpse is shrunk to.  SetScale rejects zero; this collapses the
; body below a pixel at any camera distance.
float Property HiddenScale = 0.01 AutoReadOnly

Actor victim

; Guard: OnDying and OnDeath can both arrive, and a reanimated corpse can die
; twice.  Without this the actor would collect a second pile each time.
bool dissolved

Event OnEffectStart(Actor akTarget, Actor akCaster)
  victim = akTarget
EndEvent

Event OnDying(Actor akKiller)
  Dissolve()
EndEvent

; A corpse that reaches full death without OnDying still dissolves.
Event OnDeath(Actor akKiller)
  Dissolve()
EndEvent

Function Dissolve()
  If dissolved || victim == None
    Return
  EndIf
  dissolved = true

  ; Drop the ectoplasm FIRST, while the death animation plays, so there is
  ; never a frame with neither body nor pile on screen.
  If AshPile != None
    victim.AttachAshPile(AshPile)
  Else
    victim.AttachAshPile()
  EndIf

  Utility.Wait(DeathAnimSeconds)

  ; Shrink, NOT Disable(): the pile is an enable child of the actor.
  victim.SetScale(HiddenScale)
EndFunction
