ScriptName TES4Polyfill Hidden
{Utility functions for converted TES4 Oblivion scripts.
All functions are Global — no instance needed.
Provides equivalents for Oblivion functions with no direct Papyrus mapping.}

; ==========================================================================
; Random
; ==========================================================================

Int Function GetRandomPercent() Global
  Return Utility.RandomInt(0, 99)
EndFunction

; ==========================================================================
; Cell / Location
; ==========================================================================

Bool Function IsInCell(ObjectReference akRef, Cell akCell) Global
  Return akRef.GetParentCell() == akCell
EndFunction

Bool Function IsInSameCell(ObjectReference akRef1, ObjectReference akRef2) Global
  Return akRef1.GetParentCell() == akRef2.GetParentCell()
EndFunction

; True while a TES4 `begin GameMode` block on this placed reference would run.
;
; Is3DLoaded() alone is WRONG here: an initially-disabled reference (record flag
; 0x800) has no 3D, so an Is3DLoaded()-gated poll can never start — and the poll
; body is frequently the only thing that ever calls Enable() on that very
; reference.  That deadlock is unbreakable: the script that enables the ref only
; runs once the ref is enabled.  It stranded 200 placed refs in Nehrim, Celebro
; (the intro companion, MQ00CelebroScript `if GetStage MQ00 == 5 / enable`)
; among them, so the intro NPC never appeared at all.
;
; Oblivion's own rule is cell-scoped, not 3D-scoped: GameMode ran for every ref
; in an active cell, disabled ones included — which is exactly how the vanilla
; self-enable idiom works.  So test parent-cell attachment, which is true for a
; disabled ref and false for anything outside the active grid.  That preserves
; the anti-storm property the 3D gate was introduced for (references in detached
; cells still never tick); it only stops treating "invisible" as "not there".
; The GameMode poll gate, used by every converted OnUpdate.
;
; NOT a bare Is3DLoaded().  An item INSIDE A CONTAINER has no 3D and no
; parent cell, and calling Is3DLoaded() on it raises
;   "Unable to call Is3DLoaded - no native object bound to the script object"
; which ABORTS THE WHOLE EVENT at that line -- including the
; RegisterForSingleUpdate that keeps the poll alive, so the script is dead for
; the rest of the save.  Seen in the user's Papyrus log (2026-08-17) on the
; CharacterGen Blades equipment held by Glenroy and Renault.
;
; GetParentCell() is safe on an inventory item (it simply returns None), so
; testing that FIRST lets us skip the unsafe call entirely for held items.
;
; AND NOT Is3DLoaded() ALONE EITHER — the two requirements above are
; independent, and satisfying only the container one re-opens the self-disable
; deadlock.  A script whose own poll body calls Disable() (or that sits on an
; initially-disabled 0x800 ref) drops its 3D at that instant, so a 3D-gated
; re-arm never fires again and every later state of that script is unreachable.
;
; Nehrim MQ00LichtScript is the worked example: state 0 Disable()s the light,
; state 1 (five seconds later) is the only SetStage MQ00 2 in the plugin, and
; stage 2's result script is the only EnablePlayerControls.  With a 3D gate the
; quest pins at stage 1 and the player never regains control.
Bool Function SafeGameModeGate(ObjectReference akRef) Global
  If (akRef == None)
    Return False
  EndIf
  ; No parent cell => in a container / not placed in the world.
  Cell parentCell = akRef.GetParentCell()
  If (parentCell == None)
    Return False
  EndIf
  ; Cell-scoped, matching TES4: an attached cell ticks its refs whether or not they
  ; are visible.  Loaded 3D counts only where the player is (a cell still attaching):
  ; the street keeps its 3D while the player is indoors.
  If parentCell.IsAttached()
    Return True
  EndIf
  Return akRef.Is3DLoaded() && WithPlayer(akRef, parentCell)
EndFunction

; Whether `akRef`, in `akCell`, is in the player's interior or worldspace.
Bool Function WithPlayer(ObjectReference akRef, Cell akCell) Global
  Actor player = Game.GetPlayer()
  WorldSpace world = akRef.GetWorldSpace()
  Return akCell == player.GetParentCell() || (world && world == player.GetWorldSpace())
EndFunction

; ==========================================================================
; Actor Value Mapping (TES4 AV names → TES5 AV names)
; ==========================================================================

; SKYRIM HAS NO ATTRIBUTES. Strength, Intelligence, Willpower, Agility, Speed,
; Endurance, Personality and Luck do not exist as actor values, and no TES5
; actor value is a faithful stand-in — every candidate sits on a different
; scale, so comparing a 0-100 attribute threshold against one is arbitrary.
;
; These used to be aliased onto the nearest-looking AV (Strength->UnarmedDamage,
; Endurance->HealRate, Agility->SpeedMult, Personality->Speechcraft) and that
; silently broke every Morroblivion guild. The Fighters Guild advancement
; script gates each promotion on `Player.GetAV Strength >= 30 && Player.GetAV
; Endurance >= 30`; UnarmedDamage sits near 0 so the check could never pass at
; any level, while SpeedMult sits near 100 so the Thieves Guild's Agility gate
; passed unconditionally. Neither is the authored behaviour.
;
; IsTES4Attribute lets the readers below no-op instead: a read returns a value
; that satisfies any authored threshold (attribute gates cap at 100 in TES4 —
; the highest in the guild scripts is 35) so the gate falls open, and a write
; is discarded rather than corrupting a live Skyrim value. Falling open is the
; faithful outcome: an Oblivion attribute gate exists to keep an
; under-developed character out, and a Skyrim character has no way to raise an
; attribute at all, so enforcing it would lock the content away permanently
; rather than merely early.
Bool Function IsTES4Attribute(String avName) Global
  Return avName == "Strength" || avName == "Intelligence" || \
         avName == "Willpower" || avName == "Agility" || \
         avName == "Speed" || avName == "Endurance" || \
         avName == "Personality" || avName == "Luck"
EndFunction

; Value returned for a removed attribute. Above every authored TES4 attribute
; threshold (the ceiling is 100) so `>=` gates pass, and positive so the rarer
; `> 0` / `!= 0` forms behave the same way.
Float Function TES4AttributeStub() Global
  Return 100.0
EndFunction

; The higher of two actor values: an Oblivion skill Skyrim split in two (Blade
; and Blunt covered one- and two-handed weapons alike).
; See: docs/plans/character_sheet.md#bug-blade-blunt
Float Function HigherActorValue(Actor akActor, String asFirst, String asSecond) Global
  Float first = akActor.GetActorValue(asFirst)
  Float second = akActor.GetActorValue(asSecond)
  If first > second
    Return first
  EndIf
  Return second
EndFunction

; An actor's Health as Oblivion reads it: a dead actor has none left. A Skyrim
; killmove kills without taking any Health.
; See: docs/commentary/script_convert.md#a-killmove-takes-no-health
Float Function HealthLeft(Actor akActor) Global
  Float health = akActor.GetActorValue("Health")
  If health >= 0.0 && akActor.IsDead()
    Return -1.0
  EndIf
  Return health
EndFunction

; Whether the player is in third person; any other view (a menu, the death camera)
; keeps the answer from before.
; See: docs/commentary/script_convert.md#a-revived-player-leaves-the-death-camera
Bool Function InThirdPerson(Bool abBefore) Global
  Int view = Game.GetCameraState()
  Return view == 9 || (view != 0 && abBefore)
EndFunction

; Revives the player and ends the death camera, which slows the world to 0.8 as
; long as it lasts; the engine ends it only for one who bled out.
; See: docs/commentary/script_convert.md#a-revived-player-leaves-the-death-camera
Function RevivePlayer(Bool abThirdPerson) Global
  Game.GetPlayer().Resurrect()
  If Game.GetCameraState() == 11
    Game.ForceFirstPerson()
    If abThirdPerson
      Game.ForceThirdPerson()
    EndIf
  EndIf
EndFunction

String Function MapActorValue(String avName) Global
  ; Skills (renamed and/or merged in TES5). "Speechcraft" and "Marksman" are
  ; the engine's internal AV names for the skills Skyrim's UI calls Speech and
  ; Archery — both resolve; the UI names do not.
  If avName == "Armorer"
    Return "Smithing"
  ElseIf avName == "Athletics"
    Return "Stamina"
  ElseIf avName == "Blade"
    Return "OneHanded"
  ElseIf avName == "Blunt"
    Return "OneHanded"
  ElseIf avName == "HandToHand"
    Return "UnarmedDamage"
  ElseIf avName == "Mysticism"
    Return "Alteration"
  ElseIf avName == "Mercantile"
    Return "Speechcraft"
  ElseIf avName == "Security"
    Return "Lockpicking"
  ElseIf avName == "Acrobatics"
    Return "Stamina"
  ElseIf avName == "Fatigue"
    Return "Stamina"
  ElseIf avName == "Encumbrance"
    Return "CarryWeight"
  ElseIf avName == "Responsibility"
    Return "Morality"
  Else
    Return avName
  EndIf
EndFunction

Float Function GetTES4ActorValue(Actor akActor, String avName) Global
  If IsTES4Attribute(avName)
    Return TES4AttributeStub()
  EndIf
  Return akActor.GetActorValue(MapActorValue(avName))
EndFunction

Function SetTES4ActorValue(Actor akActor, String avName, Float afValue) Global
  If IsTES4Attribute(avName)
    Return
  EndIf
  akActor.SetActorValue(MapActorValue(avName), afValue)
EndFunction

Function ModTES4ActorValue(Actor akActor, String avName, Float afValue) Global
  If IsTES4Attribute(avName)
    Return
  EndIf
  akActor.ModActorValue(MapActorValue(avName), afValue)
EndFunction

Function ForceTES4ActorValue(Actor akActor, String avName, Float afValue) Global
  If IsTES4Attribute(avName)
    Return
  EndIf
  akActor.ForceActorValue(MapActorValue(avName), afValue)
EndFunction

; ==========================================================================
; Position / Angle Axis Helpers
; TES4: GetPos X → Papyrus: GetPositionX()
; ==========================================================================

; TES4 SetScale's argument as Oblivion.exe applies it: clamped to 0.5..2.0.
; See docs/commentary/script_convert.md#setscale-is-clamped
Float Function OblivionScale(Float afScale) Global
  If afScale < 0.5
    Return 0.5
  ElseIf afScale > 2.0
    Return 2.0
  EndIf
  Return afScale
EndFunction

Float Function GetPos(ObjectReference akRef, String axis) Global
  If axis == "X" || axis == "x"
    Return akRef.GetPositionX()
  ElseIf axis == "Y" || axis == "y"
    Return akRef.GetPositionY()
  ElseIf axis == "Z" || axis == "z"
    Return akRef.GetPositionZ()
  EndIf
  Return 0.0
EndFunction

Function SetPos(ObjectReference akRef, String axis, Float afValue) Global
  Float x = akRef.GetPositionX()
  Float y = akRef.GetPositionY()
  Float z = akRef.GetPositionZ()
  If axis == "X" || axis == "x"
    x = afValue
  ElseIf axis == "Y" || axis == "y"
    y = afValue
  ElseIf axis == "Z" || axis == "z"
    z = afValue
  EndIf
  akRef.SetPosition(x, y, z)
EndFunction

Float Function GetAngle(ObjectReference akRef, String axis) Global
  If axis == "X" || axis == "x"
    Return akRef.GetAngleX()
  ElseIf axis == "Y" || axis == "y"
    Return akRef.GetAngleY()
  ElseIf axis == "Z" || axis == "z"
    Return akRef.GetAngleZ()
  EndIf
  Return 0.0
EndFunction

Function SetAngle(ObjectReference akRef, String axis, Float afValue) Global
  Float x = akRef.GetAngleX()
  Float y = akRef.GetAngleY()
  Float z = akRef.GetAngleZ()
  If axis == "X" || axis == "x"
    x = afValue
  ElseIf axis == "Y" || axis == "y"
    y = afValue
  ElseIf axis == "Z" || axis == "z"
    z = afValue
  EndIf
  akRef.SetAngle(x, y, z)
EndFunction

; JIP LN's GetDistance2D: how far apart two references of one worldspace or interior are on the map, height left out;
; farther than any test asks when they share neither.
Float Function GetDistance2D(ObjectReference akRef, ObjectReference akTarget) Global
  If !akRef || !akTarget || akRef.GetWorldSpace() != akTarget.GetWorldSpace()
    Return 1000000000.0
  EndIf
  If !akRef.GetWorldSpace() && akRef.GetParentCell() != akTarget.GetParentCell()
    Return 1000000000.0
  EndIf
  Float x = akRef.GetPositionX() - akTarget.GetPositionX()
  Float y = akRef.GetPositionY() - akTarget.GetPositionY()
  Return Math.sqrt(x * x + y * y)
EndFunction

; A script's own `GetDistance akTarget`, for a "farther than" test.  A pass spans
; frames: its owner can walk through a door into a cell that is not loaded before
; the test runs, and the distance to anything outside is then infinite.  TES4 runs
; no GameMode there, so that answer reads as 0 (not far).
; See: docs/commentary/script_convert.md#own-distance-after-a-door
Float Function OwnDistance(ObjectReference akSelf, ObjectReference akTarget) Global
  Float d = akSelf.GetDistance(akTarget)
  If d > 1000000000.0
    Cell own = akSelf.GetParentCell()
    If own && !own.IsAttached()
      Return 0.0
    EndIf
  EndIf
  Return d
EndFunction

; `akRef.GetDistance(akTarget) <= R` inside a converted poll that moves things.
; TES4 tested it every frame; a pass samples, so a ref gliding between passes
; can skip past a marker the source never missed.  This answers the distance
; from akTarget to the straight path akRef covered since this site last ran
; (one GetDistance and one position per site: each native costs the pass a
; frame, and a runner moves meanwhile, so a distance is never set against a
; position to place the path).  afMemo holds eight floats per site: x, y, z,
; the pass it ran in and where akTarget stands, which is read once and again
; when the distance no longer fits it.  aiShare is the first site testing the
; same ref; once it ran this pass, its position is reused.  Only a check made in the
; previous pass (aiPass - 1) starts a path; a ref that did not move answers its
; plain distance, and a jump longer than a cell (a MoveTo) is no path.
; See: docs/commentary/script_convert.md#a-moving-ref-is-tested-along-its-path
Float Function SweptDistance(ObjectReference akRef, ObjectReference akTarget, Float[] afMemo, Int aiSite, Int aiShare, Int aiPass) Global
  Float d = akRef.GetDistance(akTarget)
  If akRef == None || akTarget == None || !afMemo || d > 1000000000.0
    Return d
  EndIf
  Int i = aiSite * 8
  Int s = aiShare * 8
  Float x
  Float y
  Float z
  If aiShare != aiSite && afMemo[s + 3] as Int == aiPass
    x = afMemo[s]
    y = afMemo[s + 1]
    z = afMemo[s + 2]
  Else
    x = akRef.GetPositionX()
    y = akRef.GetPositionY()
    z = akRef.GetPositionZ()
  EndIf
  Bool path = afMemo[i + 3] >= 1.0 && afMemo[i + 3] as Int == aiPass - 1
  Float ux = x - afMemo[i]
  Float uy = y - afMemo[i + 1]
  Float uz = z - afMemo[i + 2]
  Float len2 = ux * ux + uy * uy + uz * uz
  Float off = _Span(x - afMemo[i + 4], y - afMemo[i + 5], z - afMemo[i + 6])
  If !path || Math.abs(off - d) > Math.sqrt(len2) + 2.0
    afMemo[i + 4] = akTarget.GetPositionX()
    afMemo[i + 5] = akTarget.GetPositionY()
    afMemo[i + 6] = akTarget.GetPositionZ()
  EndIf
  If path && len2 > 1.0 && len2 < 16777216.0
    Float tx = afMemo[i + 4] - afMemo[i]
    Float ty = afMemo[i + 5] - afMemo[i + 1]
    Float tz = afMemo[i + 6] - afMemo[i + 2]
    Float along = (tx * ux + ty * uy + tz * uz) / len2
    If along > 0.0 && along < 1.0
      Float swept = _Span(tx - along * ux, ty - along * uy, tz - along * uz)
      If swept < d
        d = swept
      EndIf
    EndIf
  EndIf
  afMemo[i] = x
  afMemo[i + 1] = y
  afMemo[i + 2] = z
  afMemo[i + 3] = aiPass
  Return d
EndFunction

; The length of a vector.
Float Function _Span(Float x, Float y, Float z) Global
  Return Math.sqrt(x * x + y * y + z * z)
EndFunction

; Whether LegacyRuntime moves akRef on its own tick; an actor keeps the glides.
; See: docs/commentary/script_convert.md#gamemode-steps-are-rates
Bool Function RuntimeMoves(ObjectReference akRef) Global
  Return !(akRef as Actor) && SKSE.GetPluginVersion("LegacyRuntime") >= 1
EndFunction

; A SetPos/SetAngle inside a converted GameMode poll.  TES4 moved objects by
; calling them every frame; Skyrim's SetPosition/SetAngle reload the 3D, which
; fades back in, so called every poll the object never finishes fading.  Each
; step is a TranslateTo glide arriving as the next poll starts instead -- the
; MorrowindRuntime GlideTo, confirmed smooth in game.
; akRefs/afGoals are this pass's poses, twelve floats per slot: the goal
; (position X Y Z, angle X Y Z) then where the reference stood when the pass
; first touched it.  A second axis set in the same pass chains from the first
; rather than reading back a glide that has only just started, and no pose is
; read from the engine twice.
; aiAxis: 0-2 position, 3-5 angle.  afSeconds is the measured gap since the
; last pass, so the glide ends as the next one begins even when the VM is late;
; a near-zero gap (two passes armed at once) floors at half the fastest poll.
; With LegacyRuntime a non-actor's target goes to its 30 Hz tick
; instead ("TES4Track"), which reaches it over 1.5 pass gaps.
; See: docs/commentary/script_convert.md#gamemode-steps-are-rates
Function GlideAxis(ObjectReference akRef, Int aiAxis, Float afValue, ObjectReference[] akRefs, Float[] afGoals, Float afSeconds) Global
  If akRef == None
    Return
  EndIf
  If RuntimeMoves(akRef)
    akRef.SendModEvent("TES4Track", aiAxis as String, afValue)
    Return
  EndIf
  Int slot = akRefs.Find(akRef)
  If slot < 0
    slot = akRefs.Find(None)
    If slot < 0
      slot = akRefs.Length - 1
    EndIf
    akRefs[slot] = akRef
    Int i = slot * 12
    afGoals[i] = akRef.GetPositionX()
    afGoals[i + 1] = akRef.GetPositionY()
    afGoals[i + 2] = akRef.GetPositionZ()
    afGoals[i + 3] = akRef.GetAngleX()
    afGoals[i + 4] = akRef.GetAngleY()
    afGoals[i + 5] = akRef.GetAngleZ()
    While i < slot * 12 + 6
      afGoals[i + 6] = afGoals[i]
      i += 1
    EndWhile
  EndIf
  Int b = slot * 12
  afGoals[b + aiAxis] = afValue
  Float x = afGoals[b]
  Float y = afGoals[b + 1]
  Float z = afGoals[b + 2]
  If !akRef.Is3DLoaded()
    akRef.SetPosition(x, y, z)
    akRef.SetAngle(afGoals[b + 3], afGoals[b + 4], afGoals[b + 5])
    Return
  EndIf
  If afSeconds < 0.05
    afSeconds = 0.05
  EndIf
  Float dx = x - afGoals[b + 6]
  Float dy = y - afGoals[b + 7]
  Float dz = z - afGoals[b + 8]
  Float distance = Math.sqrt(dx * dx + dy * dy + dz * dz)
  ; A rotation ends when the position arrives, so a pure rotation glides over
  ; a 0.01-unit Z nudge, alternating up and down so it never drifts.
  If distance < 0.005
    If Math.Floor(z * 100.0 + 0.5) % 2 == 0
      z += 0.01
    Else
      z -= 0.01
    EndIf
    distance = 0.01
  EndIf
  akRef.TranslateTo(x, y, z, NearAngle(afGoals[b + 9], afGoals[b + 3]), NearAngle(afGoals[b + 10], afGoals[b + 4]), NearAngle(afGoals[b + 11], afGoals[b + 5]), distance / afSeconds, 0.0)
EndFunction

; afTo moved by whole turns to lie within 180 degrees of afFrom, so a glide
; takes the short way round.
Float Function NearAngle(Float afFrom, Float afTo) Global
  Float d = afTo - afFrom
  While d > 180.0
    d -= 360.0
  EndWhile
  While d < -180.0
    d += 360.0
  EndWhile
  Return afFrom + d
EndFunction

; A SetPos/SetAngle that steps from the object's own pose, inside a converted
; GameMode poll: TES4 turned or moved it that much every frame.  afRate is the
; step as a rate per second.  LegacyRuntime turns it at that rate on its own 30 Hz
; tick, re-aimed each tick like MorrowindRuntime's Rotate, so the motion does
; not wait on the next Papyrus pass; each pass renews the rate and LegacyRuntime
; stops the object once passes stop.  An actor (the player's view in a
; cutscene) and a game without LegacyRuntime take a GlideAxis glide instead.
; See: docs/commentary/script_convert.md#gamemode-steps-are-rates
Function SpinAxis(ObjectReference akRef, Int aiAxis, Float afValue, Float afRate, ObjectReference[] akRefs, Float[] afGoals, Float afSeconds) Global
  If akRef == None
    Return
  EndIf
  If RuntimeMoves(akRef)
    akRef.SendModEvent("TES4Spin", aiAxis as String, afRate)
  Else
    GlideAxis(akRef, aiAxis, afValue, akRefs, afGoals, afSeconds)
  EndIf
EndFunction

; Seconds until a spin or a move at afRate ends: when akRef's axis is above (or
; below) afLimit, plus the frame's step TES4 took beyond it; negative when it has
; run past.  9999 when it moves away from the limit.
; See: docs/commentary/script_convert.md#a-spin-ends-at-its-limit
Float Function SpinLeft(ObjectReference akRef, Int aiAxis, Float afRate, Bool abAbove, Float afLimit) Global
  If akRef == None || afRate == 0.0
    Return 9999.0
  EndIf
  Bool turns = aiAxis > 2
  Bool rises = afRate > 0.0
  Float now = AxisOf(akRef, aiAxis)
  Bool past = (abAbove && now > afLimit) || (!abAbove && now < afLimit)
  Float togo = afLimit - now
  If abAbove != rises
    If !turns && !past
      Return 9999.0
    EndIf
    togo = 0.0 - now
  EndIf
  If !rises
    togo = 0.0 - togo
  EndIf
  If turns
    togo = togo - Math.Floor(togo / 360.0) * 360.0
    If past
      togo -= 360.0
    EndIf
  EndIf
  Float seconds = togo / Math.abs(afRate)
  If past && (seconds > 0.0 || seconds < -1.5)
    seconds = 0.0 ; it began beyond the limit: TES4 moved it one frame
  EndIf
  Return seconds + 1.0 / 30.0
EndFunction

; A position (0-2) or an angle (3-5), the angle within 0 to 360 as TES4 gave it: Skyrim's
; counts on when an object is turned past a full turn.
; See: docs/commentary/script_convert.md#an-angle-stays-within-a-turn
Float Function AxisOf(ObjectReference akRef, Int aiAxis) Global
  If akRef == None
    Return 0.0
  ElseIf aiAxis == 0
    Return akRef.GetPositionX()
  ElseIf aiAxis == 1
    Return akRef.GetPositionY()
  ElseIf aiAxis == 2
    Return akRef.GetPositionZ()
  EndIf
  Float angle = akRef.GetAngleZ()
  If aiAxis == 3
    angle = akRef.GetAngleX()
  ElseIf aiAxis == 4
    angle = akRef.GetAngleY()
  EndIf
  Return angle - Math.Floor(angle / 360.0) * 360.0
EndFunction

; SpinAxis for a move that ends in afLeft seconds (SpinLeft): once that is within
; three passes, a glide to the very spot it ends at.
Function SpinFor(ObjectReference akRef, Int aiAxis, Float afValue, Float afRate, Float afLeft, ObjectReference[] akRefs, Float[] afGoals, Float afSeconds) Global
  If akRef == None || afLeft > 3.0 * afSeconds
    SpinAxis(akRef, aiAxis, afValue, afRate, akRefs, afGoals, afSeconds)
  Else
    GlideAxis(akRef, aiAxis, AxisOf(akRef, aiAxis) + afRate * afLeft, akRefs, afGoals, afSeconds)
  EndIf
EndFunction

; ==========================================================================
; Combat
; ==========================================================================

; TES4 `begin OnHitWith <ammo>`.  Skyrim's OnHit passes the BOW as akSource and
; no projectile for an actor target, so the arrow is read off the shooter: the
; ammo is equipped and a bow (7) or crossbow (12) is in hand.
Bool Function HitWithAmmo(ObjectReference akAggressor, Ammo akAmmo) Global
  Actor shooter = akAggressor as Actor
  If shooter == None || !shooter.IsEquipped(akAmmo)
    Return False
  EndIf
  Int weaponType = shooter.GetEquippedItemType(1)
  If weaponType != 7 && weaponType != 12
    weaponType = shooter.GetEquippedItemType(0)
  EndIf
  Return weaponType == 7 || weaponType == 12
EndFunction

; TES4 StartCombat FORCES the fight: the actor attacks the target regardless
; of aggression, disposition or faction relations.  CharacterGen's finale
; depends on that -- the final assassin has base aggression 0, his only
; faction (MythicDawnCGAssassin) has no hostile relations, the Emperor's
; faction Friends it at +50 -- yet `CGAssassinFinal.startcombat
; UrielSeptimRef` must still cut the Emperor down.
;
; Skyrim's StartCombat is only a suggestion the combat AI re-evaluates at
; once: an actor with Aggression 0 exits combat immediately (vanilla's own
; turn-hostile fragment, MS08 "In My Time Of Need", pairs
; `MS08SaadiaFaction.SetEnemy(PlayerFaction)` with
; `SetAV("Aggression", 1)` for exactly this reason), and a target the actor
; has no hostile reaction to is dropped as invalid.
;
; So supply the two things the combat AI needs, then force it:
;   - floor Aggression at 1 ("attacks Enemies").  Tier 1 never widens to
;     neutrals, so this cannot make the actor attack bystanders.
;   - make the pair FACTION enemies through the two conversion-owned
;     factions the import writes for exactly this purpose
;     (TES4ForceCombatAttackers is record-side Enemy of
;     TES4ForceCombatVictims, both directions).  This is the vanilla
;     runtime-hostility idiom generalised to an arbitrary victim, and it
;     works for ANY actors.  The earlier attempt used relationship rank -4,
;     which only exists between UNIQUE actors — the CharacterGen final
;     assassin is non-unique, the rank write silently no-opped, and
;     StartCombat dropped the friendly Emperor as an invalid target.
;
; The memberships persist until death or an explicit stopcombat, matching
; TES4 StartCombat (fight until someone dies or a script stands them down).
; The shared pair made every forced attacker hostile to every forced victim
; (Nehrim's soldiers turned on Tate, a victim of the dead mages), so the
; TES4CombatApproaches queue passes its attacker's own slot pair instead; the
; shared pair is only its fallback.
; See docs/commentary/script_convert.md#a-forced-attacker-fights-only-its-own-targets
; The player never joins either pair: the
; Nehrim intro forces trolls onto the player and Celebro onto the trolls, so
; a player in Victims made the ally Celebro (an Attacker) turn on them.  A
; fight involving the player instead puts the other actor in vanilla's
; WIPlayerEnemyFaction (Skyrim.esm 0x06E02D, Hidden, sole relation Enemy of
; PlayerFaction -- the faction vanilla WI scripts add an actor to before
; StartCombat on the player), and the player is taken back out of the pair
; (saves made before this fix already hold that membership).
;
; TES4 StartCombat also RETARGETS an actor already fighting someone else
; (SE02's Gatekeeper is steered onto one orc at a time while all four are
; hitting him).  Skyrim's does not: its queued task (1.6.1170 0x657e1f) does
; nothing when the target is already in the actor's combat group, and
; StopCombat (0x9eb250) only flags the controller to stop on its next
; update.  So an attacker busy with another target is stood down, the
; function waits for combat to actually end, and then starts it afresh.
; Kept for scripts compiled before ForceCombatApproach; the signature must not change.
Function ForceCombat(Actor akAttacker, Actor akTarget, Faction akAttackers, Faction akVictims) Global
  ForceCombatNow(akAttacker, akTarget, akAttackers, akVictims)
EndFunction

; ForceCombat, then the attacker and target join a pair of the importer's
; TES4CombatApproaches quest, whose combat override package keeps the attacker
; closing on the target the way TES4 combat does instead of hiding or searching.
; Both happen on the pool's own thread (TES4_CombatQueue), so the caller goes
; on at once as TES4's StartCombat does; a pool without the queue, or a full
; queue, fights at once without a pair.
; See docs/commentary/script_convert.md#startcombat-approaches-an-undetected-target
Function ForceCombatApproach(Actor akAttacker, Actor akTarget, Faction akAttackers, Faction akVictims, Quest akPool) Global
  TES4_CombatQueue queue = akPool as TES4_CombatQueue
  If !queue || !queue.Push(akAttacker, akTarget, akAttackers, akVictims)
    ForceCombatNow(akAttacker, akTarget, akAttackers, akVictims)
  EndIf
EndFunction

; The forced StartCombat itself; False when either actor is missing or dead. abAdd joins
; akTarget to the attacker's fight instead of standing it down first (TES4's same-frame calls).
Bool Function ForceCombatNow(Actor akAttacker, Actor akTarget, Faction akAttackers, Faction akVictims, Bool abAdd = False) Global
  If akAttacker == None || akTarget == None || akAttacker.IsDead() || akTarget.IsDead()
    Return False
  EndIf
  Actor player = Game.GetPlayer()
  If akAttackers != None && akVictims != None
    player.RemoveFromFaction(akAttackers)
    player.RemoveFromFaction(akVictims)
  EndIf
  If akTarget == player || akAttacker == player
    Faction hatesPlayer = Game.GetFormFromFile(0x06E02D, "Skyrim.esm") as Faction
    If akTarget == player
      akAttacker.AddToFaction(hatesPlayer)
    Else
      akTarget.AddToFaction(hatesPlayer)
    EndIf
  ElseIf akAttackers != None && akVictims != None
    akAttacker.AddToFaction(akAttackers)
    akTarget.AddToFaction(akVictims)
  EndIf
  If akAttacker.GetActorValue("Aggression") < 1.0
    akAttacker.SetActorValue("Aggression", 1)
  EndIf
  ; A copy of the player (TES4 CreateFullActorCopy) is never hostile to the player
  ; by faction or relationship rank; only frenzy lets it fight them.
  ; See docs/commentary/script_convert.md#a-copy-of-the-player-is-not-the-player
  If akTarget == player && akAttacker.GetActorBase() == player.GetActorBase()
    akAttacker.SetActorValue("Aggression", 3)
  EndIf
  If !abAdd && akAttacker.IsInCombat() && akAttacker.GetCombatTarget() != akTarget
    StandDown(akAttacker)
  EndIf
  akAttacker.StartCombat(akTarget)
  Return True
EndFunction

; TES4 StopCombat on an attacker ForceCombatApproach may have paired: queued
; behind its StartCombat, it empties the pair, then EndCombat.
Function EndCombatApproach(Actor akActor, Faction akAttackers, Quest akPool) Global
  TES4_CombatQueue queue = akPool as TES4_CombatQueue
  If !queue || !queue.Push(akActor, None, akAttackers, None)
    EndCombat(akActor, akAttackers)
  EndIf
EndFunction

; StopCombat, then wait (up to a second) for the controller to actually let go.
Function StandDown(Actor akActor) Global
  akActor.StopCombat()
  Int waited = 0
  While akActor.IsInCombat() && waited < 20
    Utility.Wait(0.05)
    waited += 1
  EndWhile
EndFunction

; TES4 StopCombat.  Takes the actor back out of the memberships ForceCombat
; gave it as an ATTACKER (TES4ForceCombatAttackers, WIPlayerEnemyFaction), then
; stops the fight; left in them, the actor re-engaged the moment it saw its
; target again and its AI packages never ran (Nehrim's rope troll).  Victims
; membership stays: TES4 StopCombat on a victim does not stop its attacker.
Function EndCombat(Actor akActor, Faction akAttackers) Global
  If akActor == None
    Return
  EndIf
  If akAttackers != None
    akActor.RemoveFromFaction(akAttackers)
  EndIf
  Faction hatesPlayer = Game.GetFormFromFile(0x06E02D, "Skyrim.esm") as Faction
  If hatesPlayer != None
    akActor.RemoveFromFaction(hatesPlayer)
  EndIf
  akActor.StopCombat()
EndFunction

; ==========================================================================
; Confidence
; ==========================================================================
; Oblivion flees once its flee score (Confidence, own health) beats the actor's
; best attack; Skyrim's tiers 1-3 instead compare strength with the enemy.  So
; a converted actor is only ever Cowardly (0) or Foolhardy (4).  Its authored
; Confidence is its rank in TES4ConfidenceFaction; its flee margin, rank in
; TES4FleeMarginFaction, flees on sight below 0, never at Q
; (TES4FleeHealthScale) or more, and in between once health is under
; 1 - margin/Q, which the TES4ConfidenceFlee ability watches.  A Confidence
; change shifts the margin by the same amount.  The combat controller copies
; the tier when combat STARTS (1.6.1170 0x840c90, reached only from combat
; start), so a change made mid-fight restarts the fight against the same target.
; See docs/commentary/tes5_import_actors.md#flee-margin

Function SetConfidenceTier(Actor akActor, Int aiTier) Global
  If akActor == None || akActor.GetActorValue("Confidence") as Int == aiTier
    Return
  EndIf
  akActor.SetActorValue("Confidence", aiTier)
  Actor target = akActor.GetCombatTarget()
  If target != None
    StandDown(akActor)
    akActor.StartCombat(target)
  EndIf
  akActor.EvaluatePackage()
EndFunction

; Cowardly below margin 0 or while health is under 1 - margin/Q, else Foolhardy.
Function ApplyConfidence(Actor akActor, Faction akMargin, GlobalVariable akScale) Global
  If akActor == None || akMargin == None || akScale == None || akActor.IsDead()
    Return
  EndIf
  If !akActor.IsInFaction(akMargin)
    Return
  EndIf
  Int margin = akActor.GetFactionRank(akMargin)
  Float scale = akScale.GetValue()
  If margin < 0
    SetConfidenceTier(akActor, 0)
  ElseIf margin < scale && akActor.GetActorValuePercentage("Health") < 1.0 - margin / scale
    SetConfidenceTier(akActor, 0)
  Else
    SetConfidenceTier(akActor, 4)
  EndIf
EndFunction

; TES4 GetAV Confidence: the value the actor was converted or set to.  Without
; the faction (an FO3/FNV plugin, whose Confidence is already the Skyrim tier)
; the tier itself.
Float Function GetConfidence(Actor akActor, Faction akFaction) Global
  If akActor == None
    Return 0.0
  ElseIf akFaction == None
    Return akActor.GetActorValue("Confidence")
  ElseIf akActor.IsInFaction(akFaction)
    Return akActor.GetFactionRank(akFaction) as Float
  ElseIf akActor.GetActorValue("Confidence") >= 1.0
    Return 100.0
  EndIf
  Return 0.0
EndFunction

; Clamp to a faction rank's signed byte.
Int Function ClampRank(Int aiValue) Global
  If aiValue < -128
    Return -128
  ElseIf aiValue > 127
    Return 127
  EndIf
  Return aiValue
EndFunction

; ==========================================================================
; Disposition
; ==========================================================================
; An Oblivion actor's disposition toward the player is its rank in
; TES4DispositionFaction, set at conversion from its Personality and its
; factions' reactions to the player; dialogue conditions read the same rank.
; Oblivion attacks on sight while disposition, read as 0-100, is below
; aggression - 5 (so aggression 5 or less never attacks), the TES4 Aggression
; being the actor's rank in TES4AggressionFaction.  A script that lowers
; disposition or raises aggression past that line puts the actor in
; TES4DispositionHostileFaction, an Enemy of the player, so its own aggression
; tier attacks on sight; a change back the other way takes it out.  Only a
; script's change applies the rule: the converted tier already covers where
; the actor starts.
; See docs/commentary/tes5_import_actors.md#faction-player-disposition

; TES4 GetDisposition toward the player; Oblivion's neutral 50 for an actor without a rank.
Int Function GetDisposition(Actor akActor, Faction akDisposition) Global
  If akActor == None || akDisposition == None || !akActor.IsInFaction(akDisposition)
    Return 50
  EndIf
  Return akActor.GetFactionRank(akDisposition)
EndFunction

; Oblivion's attack rule after a change that made it worse (abWorse) or better for the player.
Function ApplyAttackRule(Actor akActor, Bool abWorse, Faction akDisposition, Faction akAggression, Faction akHostile) Global
  If akActor == None || akHostile == None || akAggression == None || !akActor.IsInFaction(akAggression)
    Return
  EndIf
  Int disp = GetDisposition(akActor, akDisposition)
  If disp < 0
    disp = 0
  ElseIf disp > 100
    disp = 100
  EndIf
  Bool attacks = disp < akActor.GetFactionRank(akAggression) - 5
  If abWorse && attacks
    akActor.AddToFaction(akHostile)
  ElseIf !abWorse && !attacks && akActor.IsInFaction(akHostile)
    akActor.RemoveFromFaction(akHostile)
  EndIf
EndFunction

; TES4 ModDisposition toward the player.
Function ModDisposition(Actor akActor, Int aiDelta, Faction akDisposition, Faction akAggression, Faction akHostile) Global
  If akActor == None || akDisposition == None || aiDelta == 0
    Return
  EndIf
  SetRank(akActor, akDisposition, ClampRank(GetDisposition(akActor, akDisposition) + aiDelta))
  ApplyAttackRule(akActor, aiDelta < 0, akDisposition, akAggression, akHostile)
EndFunction

; TES4 SetAV Aggression: the tier the conversion chose, and the TES4 value the attack rule reads.
Function SetAggression(Actor akActor, Float afTier, Int aiRaw, Faction akDisposition, Faction akAggression, Faction akHostile) Global
  If akActor == None
    Return
  EndIf
  akActor.SetActorValue("Aggression", afTier)
  If akAggression == None || !akActor.IsInFaction(akAggression)
    Return
  EndIf
  Int before = akActor.GetFactionRank(akAggression)
  SetRank(akActor, akAggression, ClampRank(aiRaw))
  If aiRaw != before
    ApplyAttackRule(akActor, aiRaw > before, akDisposition, akAggression, akHostile)
  EndIf
EndFunction

; TES4 SetAV/ForceAV Confidence (ModAV passes GetConfidence + delta): the margin
; moves by the change.  Without the faction, afValue is already a tier and is
; written as one; an actor without a margin (not converted from TES4) is
; Cowardly at 0 and Foolhardy above.
Function SetConfidence(Actor akActor, Float afValue, Faction akFaction, Faction akMargin, Spell akFlee, GlobalVariable akScale) Global
  If akActor == None
    Return
  EndIf
  Int raw = afValue as Int
  If akFaction == None || akMargin == None || !akActor.IsInFaction(akMargin)
    If akFaction == None && raw > 4
      raw = 4
    ElseIf akFaction != None && raw > 0
      raw = 4
    ElseIf raw < 0
      raw = 0
    EndIf
    SetConfidenceTier(akActor, raw)
    Return
  EndIf
  raw = ClampRank(raw)
  Int margin = ClampRank(akActor.GetFactionRank(akMargin) + raw - (GetConfidence(akActor, akFaction) as Int))
  SetRank(akActor, akFaction, raw)
  SetRank(akActor, akMargin, margin)
  If akFlee != None && akScale != None && margin >= 0 && margin < akScale.GetValue()
    akActor.AddSpell(akFlee, False)
  EndIf
  ApplyConfidence(akActor, akMargin, akScale)
EndFunction

; TES4 SetAV Speed.  Skyrim has no Speed attribute, so the write becomes a
; SpeedMult that scales the actor's movement by the ratio TES4's walk formula
; (Min + (Max - Min) * Speed / 100) gives against its authored Speed.  A
; SpeedMult change only applies once carry weight changes, hence the nudge.
Function SetTES4Speed(Actor akActor, Float afSpeed, Float afBaseSpeed, Float afWalkMin, Float afWalkMax) Global
  If akActor == None
    Return
  EndIf
  Float span = afWalkMax - afWalkMin
  Float baseWalk = afWalkMin + span * afBaseSpeed / 100.0
  If baseWalk <= 0.0
    Return
  EndIf
  akActor.SetActorValue("SpeedMult", 100.0 * (afWalkMin + span * afSpeed / 100.0) / baseWalk)
  akActor.ModActorValue("CarryWeight", 0.1)
  akActor.ModActorValue("CarryWeight", -0.1)
EndFunction

; TES4 GetAV/GetBaseAV Speed: the inverse of SetTES4Speed, read back from the
; actor's SpeedMult, so a script that saves Speed and later restores it (or
; adds to it) works from the same baseline the write uses.
Int Function GetTES4Speed(Actor akActor, Float afBaseSpeed, Float afWalkMin, Float afWalkMax) Global
  Float span = afWalkMax - afWalkMin
  If akActor == None || span == 0.0
    Return Math.Floor(afBaseSpeed + 0.5)
  EndIf
  Float walk = (afWalkMin + span * afBaseSpeed / 100.0) * akActor.GetActorValue("SpeedMult") / 100.0
  Return Math.Floor((walk - afWalkMin) * 100.0 / span + 0.5)
EndFunction

; TES4 "PlayerFaction" converts to a plugin faction the RUNTIME player was
; never a member of — membership lives on Skyrim's own Player NPC (0x7),
; which the conversion does not touch.  So a scripted relation flip against
; the converted PlayerFaction reaches nobody.  Mirror those flips onto the
; vanilla PlayerFaction (Skyrim.esm 0x000DB1), the faction the real player
; actually belongs to.  aiMode: 1 = enemy, 0 = neutral, 2 = friend.
Function MirrorPlayerFactionRelation(Faction akOther, Int aiMode) Global
  If akOther == None
    Return
  EndIf
  Faction pf = Game.GetFormFromFile(0x000DB1, "Skyrim.esm") as Faction
  If pf == None
    Return
  EndIf
  If aiMode == 1
    akOther.SetEnemy(pf, false, false)
  ElseIf aiMode == 0
    ; Explicitly clearing a relation: SetEnemy with both "neutral" bools
    ; writes Neutral, the same idiom the faction-reaction conversion uses.
    akOther.SetEnemy(pf, true, true)
  Else
    akOther.SetAlly(pf, true, true)
  EndIf
EndFunction

; ==========================================================================
; Crime / Faction
; ==========================================================================

; TES4 SetCrimeGold sets the WHOLE bounty; Skyrim splits it into a violent and
; a non-violent part, so the violent part is cleared first.
Function SetCrimeGold(Faction akFaction, Int aiGold) Global
  If akFaction
    akFaction.SetCrimeGoldViolent(0)
    akFaction.SetCrimeGold(aiGold)
  EndIf
EndFunction

; A bounty realm list holds the plugin's crime factions: the main realm, then
; the realm behind a SetPlayerInSEWorld border (tes5_import/record_types/
; crime.py). SetPlayerInSEWorld 1 marks the second realm active by adding the
; player's base, which a converted GetPlayerInSEWorld condition looks for; GetAt
; returns script-added forms before the authored ones (FormList.AddForm / GetAt,
; SkyrimSE 1.6.1170 0x319e20 / 0x319bb0). Saves from older builds hold the list
; ITSELF instead (DEPRECATED).
; See: docs/commentary/tes5_import_conditions.md#player-in-se-world
Int Function CrimeRealm(FormList akRealms) Global
  If !akRealms
    Return 0
  EndIf
  If akRealms.HasForm(akRealms)
    SetCrimeRealm(akRealms, 1)
  EndIf
  Return akRealms.HasForm(Game.GetPlayer().GetBaseObject()) as Int
EndFunction

; The crime faction of the realm the player is in.
Faction Function CrimeFaction(FormList akRealms) Global
  If !akRealms
    Return None
  EndIf
  If CrimeRealm(akRealms) == 1
    Faction second = akRealms.GetAt(2) as Faction
    If second
      Return second
    EndIf
    Return akRealms.GetAt(1) as Faction
  EndIf
  Return akRealms.GetAt(0) as Faction
EndFunction

; SetPlayerInSEWorld n: 1 activates the second realm, 0 the main one.
Function SetCrimeRealm(FormList akRealms, Int aiRealm) Global
  If !akRealms
    Return
  EndIf
  akRealms.Revert()
  If aiRealm > 0
    akRealms.AddForm(Game.GetPlayer().GetBaseObject())
  EndIf
EndFunction

Int Function GetCrimeGold(Faction akFaction) Global
  Return akFaction.GetCrimeGold()
EndFunction

Function ModCrimeGold(Faction akFaction, Int aiGold) Global
  akFaction.ModCrimeGold(aiGold, false)
EndFunction

; TES4 `SetFactionRank <faction> -1` REMOVES the actor from the faction;
; Papyrus SetFactionRank "adds the actor to the faction if necessary" and -1 is
; a rank it keeps (vanilla parks Lydia in PotentialMarriageFaction at -1), so
; the 1:1 mapping JOINS the faction the script meant to leave.
; See: docs/commentary/script_convert.md#setfactionrank--1-is-removal
Function SetFactionRank(Actor akActor, Faction akFaction, Int aiRank) Global
  If akActor == None || akFaction == None
    Return
  EndIf
  If aiRank < 0
    akActor.RemoveFromFaction(akFaction)
  Else
    SetRank(akActor, akFaction, aiRank)
  EndIf
EndFunction

; Papyrus SetFactionRank leaves a rank the actor's base record lists unchanged
; until the reference has its own entry; RemoveFromFaction makes that entry.
; See docs/commentary/morrowind_runtime.md#a-base-listed-faction-rank
Function SetRank(Actor akActor, Faction akFaction, Int aiRank) Global
  If akActor == None || akFaction == None
    Return
  EndIf
  If akActor != Game.GetPlayer()
    akActor.RemoveFromFaction(akFaction)
  EndIf
  akActor.SetFactionRank(akFaction, aiRank)
EndFunction

; ==========================================================================
; Sound Wrappers
; ==========================================================================

Function PlaySound3D(ObjectReference akSource, Sound akSound) Global
  akSound.Play(akSource)
EndFunction

; ==========================================================================
; Essential / Protected
; ==========================================================================

Function SetEssential(ActorBase akActorBase, Bool abEssential) Global
  akActorBase.SetEssential(abEssential)
EndFunction

Bool Function IsEssential(Actor akActor) Global
  Return akActor.GetActorBase().IsEssential()
EndFunction

; ==========================================================================
; Message Wrappers
; TES4 Message "text" → single-line notification
; TES4 MessageBox "text" "btn1" "btn2" → needs Message form (emit TODO)
; ==========================================================================

Function ShowNotification(String text) Global
  Debug.Notification(text)
EndFunction

Function ShowMessageBox(String text) Global
  Debug.MessageBox(text)
EndFunction

; ==========================================================================
; Lock Wrappers
; TES4: Lock 50 → Lock(true, 50)
; TES4: Unlock → Lock(false)
; ==========================================================================

Function LockAtLevel(ObjectReference akRef, Int aiLevel) Global
  akRef.Lock(true, aiLevel)
EndFunction

Function Unlock(ObjectReference akRef) Global
  akRef.Lock(false)
EndFunction

; ==========================================================================
; Ownership Wrappers
; ==========================================================================

Function SetOwnership(ObjectReference akRef, ActorBase akOwner) Global
  akRef.SetActorOwner(akOwner)
EndFunction

Function SetFactionOwnership(ObjectReference akRef, Faction akFaction) Global
  akRef.SetFactionOwner(akFaction)
EndFunction

; ==========================================================================
; Furniture (TES4 IsCurrentFurnitureRef / IsCurrentFurnitureObj)
; ==========================================================================

; True while `a` is using exactly the furniture reference `akFurniture`.
; (GetFurnitureReference is SKSE's; the vanilla GetSitState knows no ref.)
Bool Function IsCurrentFurnitureRef(Actor a, ObjectReference akFurniture) Global
  Return akFurniture != None && a.GetFurnitureReference() == akFurniture
EndFunction

; True while `a` is using any furniture whose base object is `akBase`.
Bool Function IsCurrentFurnitureObj(Actor a, Form akBase) Global
  ObjectReference f = a.GetFurnitureReference()
  Return f != None && f.GetBaseObject() == akBase
EndFunction

; ==========================================================================
; AI Package Wrappers
; ==========================================================================

Function EvaluatePackage(Actor akActor) Global
  akActor.EvaluatePackage()
EndFunction

; TES4 `evp` drops the running package and picks afresh; Skyrim's EvaluatePackage
; keeps a Continue If PC Near package (`akHeld`) while the player is in the cell,
; so an actor on one is reset (SKSE ResetAI) unless it fights or talks to the player.
; A Fallout evp ends Must Complete only: a package on `akNear` still holds its actor
; while the player shares its cell, and it picks again once they part. An actor whose
; package just ended is already on the next one, so a plain re-check goes first.
; See docs/commentary/tes5_import_package.md#an-evp-ends-a-continue-if-pc-near-hold
Function PickAgain(Actor akActor, FormList akHeld) Global
  PickAgainUnlessNear(akActor, akHeld, None)
EndFunction

Function PickAgainUnlessNear(Actor akActor, FormList akHeld, FormList akNear) Global
  If !akActor
    Return
  EndIf
  Package running = akActor.GetCurrentPackage()
  If running && akNear && akHeld && akHeld.HasForm(running)
    akActor.EvaluatePackage()
    Utility.Wait(0.2)
    If akActor.GetCurrentPackage() != running
      Return
    EndIf
  EndIf
  Bool near = KeptNear(akActor, akNear)
  If running && akHeld && akHeld.HasForm(running) && !near && !akActor.IsInCombat() && !akActor.IsInDialogueWithPlayer()
    akActor.ResetAI()
  Else
    akActor.EvaluatePackage()
    If akHeld && (near || akActor.IsInCombat())
      Int nearList = 0
      If akNear
        nearList = akNear.GetFormID()
      EndIf
      akHeld.SendModEvent(PickAfterFightName(akActor), nearList as String)
    EndIf
  EndIf
EndFunction

; Fallout's ResetAI: the actor drops its package, whatever holds it, and picks afresh.
; Asked for in a fight or its talk with the player, it comes when that is over; now and then one
; leaves the old package running. The actor's TES4_StagePackageAlias sees to both: it resets an
; actor that still runs the package this one was to end, and leaves one that moved on alone.
Function ResetAI(Actor akActor) Global
  If !akActor
    Return
  EndIf
  Package running = akActor.GetCurrentPackage()
  If akActor.IsInDialogueWithPlayer() || akActor.IsInCombat()
    akActor.EvaluatePackage()
  Else
    akActor.ResetAI()
  EndIf
  If running
    akActor.SendModEvent(PickAfterFightName(akActor), running.GetFormID() as String)
  EndIf
EndFunction

; Whether `akActor` runs a package of `akNear` and the player shares its cell.
Bool Function KeptNear(Actor akActor, FormList akNear) Global
  Return akNear && akNear.HasForm(akActor.GetCurrentPackage()) && akActor.GetParentCell() == Game.GetPlayer().GetParentCell()
EndFunction

; The mod event on which `akActor`'s TES4_StagePackageAlias picks again once its fight is over.
String Function PickAfterFightName(Actor akActor) Global
  Return "TES4PickAfterFight" + akActor.GetFormID()
EndFunction

; From a package's OnEnd fragment: re-checks `akActor`'s packages once `akEnded`
; is no longer its current one (at most 2 s later). A re-check made inside the
; end left the next package chosen but never started (Baurus at the sewer gate
; wheel, runs 27c / 54c); a later one starts it.
; See docs/commentary/tes5_import_package.md#once-per-day-completion-latch
Function ReevaluateAfterEnd(Actor akActor, Package akEnded) Global
  Int waited = 0
  While akActor.GetCurrentPackage() == akEnded && waited < 20
    Utility.Wait(0.1)
    waited += 1
  EndWhile
  akActor.EvaluatePackage()
EndFunction

; The mod event `akQuest`'s TES4_StagePackageAlias aliases listen on.
String Function StageEventName(Quest akQuest) Global
  Return "TES4StageSet" + akQuest.GetFormID()
EndFunction

; After a converted SetStage: every alias of `akQuest` carrying its packages
; re-checks its actor, as Oblivion did on its own, each on its own thread.
; See docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
Function StageSet(Quest akQuest) Global
  akQuest.SendModEvent(StageEventName(akQuest))
  akQuest.SendModEvent(AnyStageEventName())
EndFunction

; The event an alias gated on more quests than it can name listens on.
String Function AnyStageEventName() Global
  Return "TES4StageSetAny"
EndFunction

; TES4 SetStage on a quest with no converted script (one that has uses its TES4SetStage).
Bool Function SetStage(Quest akQuest, Int aiStage) Global
  Bool done = akQuest.SetStage(aiStage)
  StageSet(akQuest)
  Return done
EndFunction

; A conversation the source forced on the player (a force greet) cannot be left
; while one of its lines offers choices, as Oblivion hides Goodbye then: TESRuntime
; holds the Dialogue Menu's exit for `akSpeaker`'s next conversation.
; See docs/commentary/tes_runtime_dialogue.md#no-exit-while-choices-are-offered
Function HoldExitUntilAnswered(Actor akSpeaker) Global
  If akSpeaker
    akSpeaker.SendModEvent("TES4HoldExit")
  EndIf
EndFunction

; TES4 `StartConversation Player [topic]`.  Papyrus cannot open dialogue, so the
; actor joins one alias of the topic's pool on the importer's TES4ForceGreets
; quest; that alias's ForceGreet package walks over and opens the topic.
; See docs/commentary/tes5_import_package.md#start-conversation-replaces-the-running-package
; A line of the actor's that is about to end is let end first: its result script may choose the greeting.
; See docs/commentary/tes5_import_dialogue.md#an-ending-line-comes-first
Function ForceGreet(Quest akPool, Int aiFirst, Int aiCount, Actor akActor) Global
  _Greet(akPool, aiFirst, aiCount, akActor, False)
EndFunction

; A poll's request, made only outside a talk: one that opened after the poll's own test is the talk it asks for.
; See docs/commentary/tes5_import_dialogue.md#a-polls-request-loses-to-the-talk
Function PolledGreet(Quest akPool, Int aiFirst, Int aiCount, Actor akActor) Global
  _Greet(akPool, aiFirst, aiCount, akActor, True)
EndFunction

Function _Greet(Quest akPool, Int aiFirst, Int aiCount, Actor akActor, Bool abPolled) Global
  Bool talking = True
  If akActor
    talking = akActor.IsInDialogueWithPlayer()
    If talking && !PlayerIsInDialogue()   ; their talk is opening, or closing
      Int waits = 0
      While waits < 40 && akActor.IsInDialogueWithPlayer() && !PlayerIsInDialogue()
        Utility.Wait(0.05)
        waits += 1
      EndWhile
      If PlayerIsInDialogue()
        Return   ; it opened: this is the talk the request asks for
      EndIf
      talking = False
    EndIf
    If talking && abPolled
      Return
    EndIf
    Float left = akActor.GetActorValue("Variable09")
    If left > 0.0
      left = left + akActor.GetActorValue("Variable06") - Utility.GetCurrentRealTime()
      Float waited = 0.0
      While left < 2.0 && left > -2.0 && waited < 3.0 && akActor.GetActorValue("Variable09") > 0.0
        Utility.Wait(0.05)
        waited += 0.05
      EndWhile
      If left > 2.0 && !akActor.IsInDialogueWithPlayer() && DialogueSpeaker() == akActor
        Return   ; a script pass begun before the greeting it speaks to the player without a menu
      EndIf
    EndIf
  EndIf
  ReplacePackage(akPool, aiFirst, aiCount, akActor, !talking)
EndFunction

; Give `akActor` a pool's package in place of whatever package it runs, as TES4's
; script commands do.  Skyrim keeps a Must Complete package, and a Continue If PC
; Near one while the player is in the actor's cell, past EvaluatePackage, so an
; actor not on a package of akPool a moment later is reset onto it (SKSE ResetAI, the
; console's resetai).  The actor itself is asked last: until a conversation's
; first line begins, PlayerIsInDialogue still asks the previous speaker.
; See docs/commentary/tes5_import_package.md#start-conversation-replaces-the-running-package
Function ReplacePackage(Quest akPool, Int aiFirst, Int aiCount, Actor akActor, Bool abUnlessTalking) Global
  Package before = None
  If akActor
    before = akActor.GetCurrentPackage()
  EndIf
  If !_FillSlot(akPool, aiFirst, aiCount, akActor, abUnlessTalking)
    Return
  EndIf
  Int tries = 0
  While tries < 10
    If akActor.IsInCombat() || PlayerIsInDialogue()
      Return
    EndIf
    Utility.Wait(0.1)
    Package now = akActor.GetCurrentPackage()
    If PlayerIsInDialogue() || akActor.IsInDialogueWithPlayer() || (now && now.GetOwningQuest() == akPool)
      Return
    EndIf
    If now && (now == before || tries > 0)
      If !HoldsPoolSlot(akPool, aiFirst, aiCount, akActor)
        Return
      EndIf
      akActor.ResetAI()   ; now and then it leaves the old package running
    EndIf
    tries += 1
  EndWhile
EndFunction

; Whether akActor holds one of those slots: its package empties the slot as it ends.
Bool Function HoldsPoolSlot(Quest akPool, Int aiFirst, Int aiCount, Actor akActor) Global
  Int i = 0
  While i < aiCount
    If (akPool.GetAlias(aiFirst + i) as ReferenceAlias).GetReference() == akActor
      Return True
    EndIf
    i += 1
  EndWhile
  Return False
EndFunction

; Hand `akActor` the package of one alias in aiFirst .. aiFirst+aiCount-1 of
; `akPool` (TES4ForceGreets, TES4ForceFlees).  The package's OnEnd fragment
; (TES4_ForceGreetDone) empties the alias again.  An actor already holding a
; slot is only re-evaluated, unless its greeting is spent: that slot is emptied
; for another; with every slot busy, the first is taken over.
; See docs/commentary/tes5_import_dialogue.md#a-spent-greeting-gives-way
; True when the actor took a slot it did not already hold.
Bool Function FillPoolSlot(Quest akPool, Int aiFirst, Int aiCount, Actor akActor) Global
  Return _FillSlot(akPool, aiFirst, aiCount, akActor, False)
EndFunction

Bool Function _FillSlot(Quest akPool, Int aiFirst, Int aiCount, Actor akActor, Bool abUnlessTalking) Global
  If !akPool || !akActor
    Return False
  EndIf
  If !akPool.IsRunning()
    akPool.Start()
  EndIf
  ReferenceAlias freeSlot = None
  Bool emptied = False
  Int i = 0
  While i < aiCount
    ReferenceAlias slot = akPool.GetAlias(aiFirst + i) as ReferenceAlias
    ObjectReference held = slot.GetReference()
    TES4_ForceGreetDone greeting = None
    If held == akActor
      greeting = akActor.GetCurrentPackage() as TES4_ForceGreetDone
    EndIf
    If greeting && greeting.IsSpent()
      slot.Clear()
      emptied = True
    ElseIf held == akActor
      akActor.EvaluatePackage()
      Return False
    ElseIf !held && !freeSlot
      freeSlot = slot
    EndIf
    i += 1
  EndWhile
  If !freeSlot
    freeSlot = akPool.GetAlias(aiFirst) as ReferenceAlias
    If emptied
      akActor.EvaluatePackage()
      Utility.Wait(0.5) ; the spent package's OnEnd empties this very slot
    EndIf
  EndIf
  If abUnlessTalking && akActor.IsInDialogueWithPlayer()
    Return False   ; the talk this request asks for opened while it looked for a slot
  EndIf
  freeSlot.ForceRefTo(akActor)
  akActor.EvaluatePackage()
  Return True
EndFunction

; An actor's scripted touch `Cast`: the actor walks up to akTarget on a slot of `akPool`
; (TES4TouchCasts), whose OnEnd fragment (TES4_TouchCast) casts, near targets included: TES4
; casts from a one-time package, and that ends a Continue If PC Near hold.  In combat, or in a
; save older than the pool, it casts now.
; See docs/commentary/script_convert.md#a-scripted-touch-cast-walks-to-its-target
Function CastTouch(Quest akPool, Int aiFirst, Int aiCount, Actor akCaster, Spell akSpell, ObjectReference akTarget) Global
  If !akCaster || !akSpell || !akTarget
    Return
  EndIf
  If !akPool || akCaster.IsInCombat()
    akSpell.Cast(akCaster, akTarget)
  Else
    ReplacePackage(akPool, aiFirst, aiCount, akCaster, False)
  EndIf
EndFunction

; FO3/FNV `UseWeapon <weapon> <source> <target>`: a slot of `akPool` (TES4UseWeapons) is
; three aliases from aiFirst + 3 * i: the shooter, whose UseWeapon package stands at the
; spot alias and fires at the target alias.  The package's OnEnd fragment
; (TES4_ForceGreetDone) empties the shooter's alias.  With every slot busy, the first
; is taken over.  See docs/commentary/script_convert.md#useweapon-is-a-package
Function UseWeapon(Quest akPool, Int aiFirst, Int aiCount, Actor akShooter, Form akWeapon, ObjectReference akSpot, ObjectReference akTarget) Global
  If !akPool || !akShooter || !akTarget
    Return
  EndIf
  If !akPool.IsRunning()
    akPool.Start()
  EndIf
  Int slot = -1
  Int i = 0
  While i < aiCount
    ObjectReference held = (akPool.GetAlias(aiFirst + 3 * i) as ReferenceAlias).GetReference()
    If held == akShooter
      slot = aiFirst + 3 * i
      i = aiCount
    ElseIf !held && slot < 0
      slot = aiFirst + 3 * i
    EndIf
    i += 1
  EndWhile
  If slot < 0
    slot = aiFirst
  EndIf
  If !akSpot
    akSpot = akShooter
  EndIf
  (akPool.GetAlias(slot + 1) as ReferenceAlias).ForceRefTo(akSpot)
  (akPool.GetAlias(slot + 2) as ReferenceAlias).ForceRefTo(akTarget)
  Weapon gun = akWeapon as Weapon
  If gun && akShooter.GetItemCount(gun) > 0
    akShooter.EquipItem(gun, False, True)
  EndIf
  (akPool.GetAlias(slot) as ReferenceAlias).ForceRefTo(akShooter)
  akShooter.EvaluatePackage()
EndFunction

; ==========================================================================
; Container
; ==========================================================================

; TES4 `GetContainer` returns the container an item is inside (0 when it is
; lying in the world).  Papyrus has no way to walk from an item reference back
; to its container, but it does not need one to answer the question every
; caller actually asks: an item held in an inventory has no 3D placement, so
; its parent cell is None.  That is the same test, and it is exact.
Bool Function IsInContainer(ObjectReference akRef) Global
  Return akRef.GetParentCell() == None
EndFunction

; GetLocked: 0 open, 1 locked, 2 a terminal the player cannot open (FNV
; Script_GetLockedConditionFunction). A lock's own 2 is a lock broken by
; forcing, which Skyrim has none of.
; See: docs/commentary/script_convert.md#a-bool-against-another-number
Int Function GetLocked(ObjectReference akRef) Global
  If akRef == None
    Return 0
  EndIf
  TES4_Terminal terminal = akRef as TES4_Terminal
  If terminal
    Return terminal.TES4GetLocked()
  EndIf
  Return akRef.IsLocked() as Int
EndFunction

; GetMapMarkerVisible: 0 hidden, 1 visible, 2 visible and a fast-travel target
; (FNV Script_GetMapMarkerVisibleConditionFunction).
Int Function GetMapMarkerVisible(ObjectReference akMarker) Global
  If akMarker == None || !akMarker.IsMapMarkerVisible()
    Return 0
  ElseIf akMarker.CanFastTravelToMarker()
    Return 2
  EndIf
  Return 1
EndFunction

; ==========================================================================
; Magic / Actor State
; ==========================================================================

; TES4 GetIsCreature: Skyrim marks people with the ActorTypeNPC keyword
; (Skyrim.esm 0x00013794) on their race; converted creatures use generated
; races without it.
Bool Function GetIsCreature(Actor akActor) Global
  If akActor == None
    Return False
  EndIf
  Keyword npcKeyword = Game.GetFormFromFile(0x00013794, "Skyrim.esm") as Keyword
  If npcKeyword == None
    Return False
  EndIf
  Return !akActor.HasKeyword(npcKeyword)
EndFunction

; OBSE IsPlayable / IsPlayable2: the base form's playable flag (SKSE
; Form.IsPlayable).  TES4 accepted a placed reference too; it answers for its base.
Bool Function IsPlayable(Form akForm) Global
  ObjectReference placed = akForm as ObjectReference
  If placed != None
    Return placed.GetBaseObject().IsPlayable()
  EndIf
  If akForm == None
    Return False
  EndIf
  Return akForm.IsPlayable()
EndFunction

; TES4 HasVampireFed: Skyrim's PlayerVampireQuest (Skyrim.esm 0x000EAFD5)
; tracks feeding — VampireStatus is 1 exactly while a vampire has recently fed
; (it climbs to 2..4 as the player goes hungry).
Bool Function HasVampireFed() Global
  Quest vq = Game.GetFormFromFile(0x000EAFD5, "Skyrim.esm") as Quest
  PlayerVampireQuestScript vs = vq as PlayerVampireQuestScript
  If vs == None
    Return False
  EndIf
  Return vs.VampireStatus == 1
EndFunction

; TES4 EssentialDeathReload: the message, then the game ends as at the player's own death
; (Skyrim reloads the last save). The wait lets the box be read first: it runs on once menus close.
Function EssentialDeathReload(String asMessage) Global
  If Game.GetPlayer().IsDead()
    Return
  EndIf
  Debug.MessageBox(asMessage)
  Utility.Wait(0.1)
  Game.GetPlayer().Kill()
EndFunction

; TES4 IsGuard: Skyrim guards are all members of GuardDialogueFaction
; (Skyrim.esm 0x0002BE3B).
Bool Function IsGuard(Actor akActor) Global
  If akActor == None
    Return False
  EndIf
  Faction guardFaction = Game.GetFormFromFile(0x0002BE3B, "Skyrim.esm") as Faction
  If guardFaction == None
    Return False
  EndIf
  Return akActor.IsInFaction(guardFaction)
EndFunction

; TES4 SetRestrained: the actor stays put but still thinks and talks -- Skyrim's
; SetRestrained.  SetDontMove (what older builds wrote) only stops it being
; pushed: MQ09's first ghost walked off to the Shrine while "restrained" (run
; 60a).  A release also clears SetDontMove, so a save from an older build lets
; its actor go, and re-picks its package: one picked while it was restrained
; does not change (MQ09's ghost kept ToShrine, run 60a).  akRestrained (None on an old save) lists the restrained actors
; for MoveTo below.  See docs/commentary/script_convert.md#setrestrained-is-restrained
Function SetRestrained(Actor akActor, Bool abRestrained, FormList akRestrained) Global
  If akActor == None
    Return
  EndIf
  akActor.SetRestrained(abRestrained)
  If !abRestrained
    akActor.SetDontMove(False)
    akActor.EvaluatePackage()
  EndIf
  If akRestrained && abRestrained
    akRestrained.AddForm(akActor)
  ElseIf akRestrained
    akRestrained.RemoveAddedForm(akActor)
  EndIf
EndFunction

; TES4 `evp` picked at once; Skyrim's flags the next AI update.  Used only where
; the same block then changes a variable the actor's packages test: waits until
; the package changes (at most 30 frames, at least 2).
; See docs/commentary/script_convert.md#evp-picks-before-the-script-goes-on
Function EvaluateNow(Actor akActor) Global
  If akActor == None
    Return
  EndIf
  Package before = akActor.GetCurrentPackage()
  akActor.EvaluatePackage()
  Int frames = 0
  While frames < 2 || (frames < 30 && akActor.GetCurrentPackage() == before)
    Utility.WaitMenuMode(0.0)
    frames += 1
  EndWhile
EndFunction

; TES4 `setrestrained 0` then `addscriptpackage P` on one actor ran in one frame,
; so the freed actor's first package was P.  Its AI is held off while both
; change: armed while restrained, P ended at once and disarmed itself; freed
; first, it walked off on its list package (MQ09's first ghost, run 60a).
; See docs/commentary/script_convert.md#setrestrained-is-restrained
Function ReleaseIntoPackage(Actor akActor, Package akPackage, FormList akPackages, FormList akArmed, Quest akPool, FormList akRestrained) Global
  If akActor == None
    Return
  EndIf
  akActor.EnableAI(False)
  AddScriptPackage(akActor, akPackage, akPackages, akArmed, akPool)
  SetRestrained(akActor, False, akRestrained)
  akActor.EnableAI(True)
  akActor.EvaluatePackage()
EndFunction

; TES4 MoveTo: a restrained actor stays restrained.  Skyrim's MoveTo drops the
; restraint of an actor whose package is moving it (MQ09's ghosts, run 60a), so
; a listed actor is restrained again.  See docs/commentary/script_convert.md#setrestrained-is-restrained
Function MoveTo(ObjectReference akRef, ObjectReference akTarget, Float afX, Float afY, Float afZ, FormList akRestrained) Global
  akRef.MoveTo(akTarget, afX, afY, afZ)
  If akRestrained && akRestrained.HasForm(akRef)
    (akRef as Actor).SetRestrained(True)
  EndIf
EndFunction

; Repeats the MoveTo of an actor that is no longer there once the player has
; arrived: Skyrim sets an actor far from the player down at its package's goal.
; See docs/commentary/script_convert.md#the-others-arrive-with-the-player
Function PutBack(ObjectReference akRef, ObjectReference akTarget, Float afX, Float afY, Float afZ, FormList akRestrained) Global
  If akTarget && (akRef as Actor) && akRef.GetDistance(akTarget) > 128.0 + Math.Abs(afX) + Math.Abs(afY) + Math.Abs(afZ)
    MoveTo(akRef, akTarget, afX, afY, afZ, akRestrained)
  EndIf
EndFunction

; An OnPackageEnd block's MoveTo of its own actor.  Oblivion has dropped the
; finished package by then; Skyrim keeps it until the actor's next AI update, and
; an update that still holds it puts the actor back where the package ended.  So
; the package is dropped first, and the move repeated (at most 60 real seconds)
; until he has stayed away from that spot for three looks.
; See docs/commentary/script_convert.md#an-end-block-drops-its-package-before-it-moves-the-actor
Function MoveOffPackage(Actor akActor, ObjectReference akTarget, Float afX, Float afY, Float afZ, FormList akRestrained) Global
  If akActor == None || akTarget == None
    Return
  EndIf
  Float fromX = akActor.GetPositionX()
  Float fromY = akActor.GetPositionY()
  Bool far = Math.Abs(akTarget.GetPositionX() + afX - fromX) + Math.Abs(akTarget.GetPositionY() + afY - fromY) >= 128.0
  EvaluateNow(akActor)
  MoveTo(akActor, akTarget, afX, afY, afZ, akRestrained)
  Float giveUp = Utility.GetCurrentRealTime() + 60.0
  Int held = 0
  While far && held < 3 && Utility.GetCurrentRealTime() < giveUp
    Utility.WaitMenuMode(0.1)
    held += 1
    If Math.Abs(akActor.GetPositionX() - fromX) + Math.Abs(akActor.GetPositionY() - fromY) < 64.0
      Debug.Trace("TES4 MoveOffPackage: " + akActor + " was put back; moved again")
      MoveTo(akActor, akTarget, afX, afY, afZ, akRestrained)
      held = 0
    EndIf
  EndWhile
EndFunction

; TES4 SetActorRefraction: no refraction control in Papyrus; a translucent
; alpha is the closest visual.  0 restores full opacity, anything else fades.
Function SetActorRefraction(Actor akActor, Float afValue) Global
  If akActor == None
    Return
  EndIf
  If afValue > 0.0
    akActor.SetAlpha(0.3, True)
  Else
    akActor.SetAlpha(1.0, True)
  EndIf
EndFunction

; TES4 (OBSE) ResetFallDamageTimer: the fall in progress does no damage.
; Skyrim's falling damage is reachable only through perk entry point Mod
; Falling Damage, so the importer's TES4NoFallDamage spell carries a perk
; multiplying it by 0 for a short window; a caller that polls every tick keeps
; renewing it.  Other damage is untouched.
; See docs/commentary/script_convert.md#fall-damage-is-a-perk
Function SuppressFallDamage(Actor akActor, Spell akFallSpell) Global
  If akActor && akFallSpell
    akFallSpell.Cast(akActor, akActor)
  EndIf
EndFunction

; End a SuppressFallDamage window early: a magic effect's teardown.
Function RestoreFallDamage(Actor akActor, Spell akFallSpell) Global
  If akActor && akFallSpell
    akActor.DispelSpell(akFallSpell)
  EndIf
EndFunction

; TES4 GetItemCount creates a reference's inventory before counting, so a
; container nothing has touched yet counts its base items; Skyrim reads 0 there.
; An untouched inventory (SKSE lists an item the count says is absent) is
; created once by adding and removing one lockpick.
; See docs/commentary/script_convert.md#getitemcount-untouched-inventory
Int Function GetItemCount(ObjectReference akRef, Form akItem) Global
  If !akRef
    Return 0
  EndIf
  Int n = akRef.GetItemCount(akItem)
  If n == 0 && akRef.GetNumItems() > 0 && akRef.GetItemCount(akRef.GetNthForm(0)) == 0
    Form token = Game.GetForm(0x0000000A)
    akRef.AddItem(token, 1, True)
    akRef.RemoveItem(token, 1, True)
    n = akRef.GetItemCount(akItem)
  EndIf
  Return n
EndFunction

; TES4 EquipItem: equips only an item the actor carries (Oblivion does nothing
; otherwise); Skyrim's EquipItem adds a missing item first.
; See docs/commentary/script_convert.md#equipitem-never-adds
Function EquipOwned(Actor akActor, Form akItem, Bool abLock = False, Bool abSilent = False) Global
  If akActor && akItem && akActor.GetItemCount(akItem) > 0
    akActor.EquipItem(akItem, abLock, abSilent)
  EndIf
EndFunction

; Fallout's AddItemHealthPercent: a weapon enters the inventory worn, each through a
; reference of its own, whose condition LegacyRuntime keeps as it changes hands.
; See docs/commentary/tes_runtime_condition.md#script-commands
Function AddWornItem(ObjectReference akTo, Form akItem, Int aiCount, Float afHealth) Global
  If !akTo || !akItem
    Return
  EndIf
  If !(akItem as Weapon) || afHealth >= 1.0
    akTo.AddItem(akItem, aiCount)
    Return
  EndIf
  While aiCount > 0
    ObjectReference worn = Game.GetPlayer().PlaceAtMe(akItem)
    worn.SendModEvent("LegacyRuntimeSetCondition", "", afHealth * 100.0)
    akTo.AddItem(worn)
    aiCount -= 1
  EndWhile
EndFunction

; TES4 re-dressed an NPC whenever its inventory changed: the best wearable per
; slot, the upper-body piece first.  Skyrim never does, so a converted
; AddItem / RemoveItem of armor on an actor is followed by this pass over its
; inventory (the importer's outfit split uses the same order).  Jewelry is left
; alone; the player is never touched.
; See docs/commentary/script_convert.md#redress-after-inventory-change
Function Redress(ObjectReference akRef) Global
  Actor who = akRef as Actor
  If !who || who == Game.GetPlayer() || who.IsDead()
    Return
  EndIf
  Armor[] worn = new Armor[128]
  Int count = 0
  Int i = who.GetNumItems()
  While i > 0 && count < 128
    i -= 1
    Armor piece = who.GetNthForm(i) as Armor
    If piece && RedressSlots(piece) != 0
      worn[count] = piece
      count += 1
    EndIf
  EndWhile
  Int taken = 0
  While count > 0
    Int best = 0
    i = 1
    While i < count
      If RedressRank(worn[i]) > RedressRank(worn[best])
        best = i
      EndIf
      i += 1
    EndWhile
    Armor pick = worn[best]
    count -= 1
    worn[best] = worn[count]
    Int slots = RedressSlots(pick)
    If Math.LogicalAnd(slots, taken) == 0
      taken = Math.LogicalOr(taken, slots)
      RedressWear(who, pick, slots)
    EndIf
  EndWhile
EndFunction

; Wear akPiece: take off what holds its slots, then equip it LOCKED -- an NPC's
; AI swaps an unlocked non-outfit piece back to its outfit at once (measured on
; Baurus, 2026-11-17: GetEquipped 0 right after an unlocked equip).
Function RedressWear(Actor akWho, Armor akPiece, Int aiSlots) Global
  If akWho.IsEquipped(akPiece)
    Return
  EndIf
  Int n = 0
  While n < 32
    Int bit = Math.LeftShift(1, n)
    If Math.LogicalAnd(aiSlots, bit) != 0
      Form held = akWho.GetWornForm(bit)
      If held && held != akPiece
        akWho.UnequipItem(held, False, True)
      EndIf
    EndIf
    n += 1
  EndWhile
  akWho.EquipItem(akPiece, True, True)
EndFunction

; A wearable's slots for Redress, without amulet and ring (they never contend).
Int Function RedressSlots(Armor akPiece) Global
  Return Math.LogicalAnd(akPiece.GetSlotMask(), Math.LogicalNot(0x60))
EndFunction

; Redress order: upper body first, then armor over clothing, then gold value.
Float Function RedressRank(Armor akPiece) Global
  Float rank = akPiece.GetGoldValue() as Float
  If akPiece.GetWeightClass() != 2
    rank += 1000000.0
  EndIf
  If Math.LogicalAnd(akPiece.GetSlotMask(), 0x4) != 0
    rank += 2000000.0
  EndIf
  Return rank
EndFunction

; ==========================================================================
; Day/Time Helpers
; ==========================================================================

; Every function here is Global, so none of them may touch a script property —
; a Global has no instance to read one from ("variable GameDaysPassed is
; undefined").  Fetch the vanilla GameDaysPassed global (Skyrim.esm 0x00000039)
; by form ID instead.
Int Function GetDayOfWeek() Global
  GlobalVariable daysPassed = Game.GetFormFromFile(0x00000039, "Skyrim.esm") as GlobalVariable
  If daysPassed == None
    Return 0
  EndIf
  Return ((daysPassed.GetValue() as Int) % 7)
EndFunction

Float Function GetCurrentTime() Global
  Return Utility.GetCurrentGameTime()
EndFunction

; ==========================================================================
; Math
; ==========================================================================

; OBSE's `exp`/`log` have no Papyrus native (Math.psc ships sin/cos/tan/asin/
; acos/atan/sqrt/pow/abs/Floor/Ceiling and nothing else), so they are built on
; Math.pow here.  Morrowind_ob's levitation code is the heavy user: its damping
; term is `set dampNorm to exp dampExp`, evaluated every frame.
Float Function Exp(Float afValue) Global
  Return Math.pow(2.718281828, afValue)
EndFunction

; Natural log via the change-of-base identity ln(x) = log2(x) / log2(e).
; Papyrus has no log of any base either, so log2 is computed by binary
; decomposition: pull out the integer power of two, then refine the fraction.
Float Function Log(Float afValue) Global
  If afValue <= 0.0
    Return 0.0  ; ln is undefined for x <= 0; callers treat 0 as "no contribution"
  EndIf
  Float x = afValue
  Float log2 = 0.0
  While x >= 2.0
    x /= 2.0
    log2 += 1.0
  EndWhile
  While x < 1.0
    x *= 2.0
    log2 -= 1.0
  EndWhile
  ; x is now in [1,2): refine 16 fractional bits of log2(x).
  Float frac = 0.5
  Int i = 0
  While i < 16
    x *= x
    If x >= 2.0
      x /= 2.0
      log2 += frac
    EndIf
    frac /= 2.0
    i += 1
  EndWhile
  Return log2 / 1.442695041  ; 1/ln(2)
EndFunction

; ==========================================================================
; 3D / Model refresh
; ==========================================================================

; OBSE `ref.Update3D` rebuilds a reference's 3D after its model changed —
; Morrowind_ob calls it through the fbmwUpdate3D helper after swapping the
; player's skeleton for the werewolf one.  Papyrus has no direct equivalent
; (QueueNiNodeUpdate is SKSE), but disable/enable tears the 3D down and
; rebuilds it, which is what the call is for.  The reference must be re-enabled
; even if it was already disabled — callers only ever use this on visible
; actors, and leaving one disabled would delete it from the world.
Function Update3D(ObjectReference akRef) Global
  If akRef == None
    Return
  EndIf
  akRef.Disable()
  akRef.Enable()
EndFunction

; ==========================================================================
; Plugin detection
; ==========================================================================

; OBSE `IsModLoaded "Foo.esp"` asks whether a plugin is in the load order.
; SKSE's GetModByName answers 255 for a file that is not loaded, without the
; log line Game.GetFormFromFile writes for a missing file (scripts poll this).
Bool Function IsModLoaded(String asPlugin) Global
  Return Game.GetModByName(asPlugin) != 255
EndFunction

; A TES4 topic the player has been given: opens its unlock gate, when it has
; one, and tells MorrowindRuntime the display name, so the TES3 topic of that
; name is known too (TES3 topics are named by their text).
; See: docs/commentary/morrowind_runtime.md#tes4-addtopic-teaches-tes3-topics
Function AddTopic(GlobalVariable akGate, String asName) Global
  If akGate
    akGate.SetValue(1)
  EndIf
  If asName != ""
    Game.GetPlayer().SendModEvent("TES3LearnTopic", asName)
  EndIf
EndFunction

; OBSE `IsPluginInstalled "Name"` asks for an OBSE DLL plugin, not a data
; file; the matching question here is whether an SKSE plugin of that name is
; loaded. SKSE.GetPluginVersion answers -1 for a missing one.
Bool Function IsPluginInstalled(String asPlugin) Global
  Return SKSE.GetPluginVersion(asPlugin) >= 0
EndFunction

; ==========================================================================
; Breakaway props
; ==========================================================================

; Oblivion authors break-apart props (mwallplankbreakaway01's planks,
; IDCrumbleWall01's bricks) as KEYFRAMED bodies that carry real mass and
; `Unyielding = 1`.  The animation only creaks the pieces off their mounting --
; the planks rotate 15.19 degrees and have ZERO translation keys -- and the
; visible break is HAVOK taking over: the pieces detach and fall.
;
; Skyrim keyframed bodies never yield to gravity, so a straight conversion left
; the planks hanging in the half-broken pose forever.  Shipping them dynamic in
; the NIF instead was also wrong -- they dropped the moment the cell loaded,
; before the clip had played.  So the mesh keeps them keyframed (held, following
; the clip, exactly like Unyielding) and the release happens HERE, once the clip
; has run.
;
; The wait covers the clip.  Converted breakaway `Unequip` sequences run 0.033s
; to 3.8s (median 0.033; only 4 of 27 exceed 0.5s), and Papyrus cannot query a
; Gamebryo sequence's length -- PlayAnimationAndWait never returns for a
; BGSGamebryoSequenceGenerator state, and the graph declares no `end` event to
; wait on.  One second covers every clip but the 3.8s outlier while still
; reading as "it gave way, then it fell".
;
; Inert on anything that is not a breakaway piece: every other animated object
; converts to a mass-0 keyframed body, and a mass-0 body has infinite effective
; mass, so going dynamic cannot make it fall.  Doors, gates and portcullises
; driven by the same animation group are unaffected.
Function ReleaseBreakaway(ObjectReference akRef) Global
  If akRef == None
    Return
  EndIf
  Utility.Wait(1.0)
  ; Motion_Dynamic = 1.  abAllowActivate must be true or the body stays asleep
  ; and never starts simulating.
  akRef.SetMotionType(1, true)
EndFunction

; TES4 playgroup on an animated object.  An object enabled a moment ago in a
; loaded cell has no 3D yet, and PlayAnimation then does nothing; Oblivion played
; the group once the object had loaded.  So wait, at most 5 real seconds, while
; the object is enabled in an attached cell and still loading.
; See docs/commentary/script_convert.md#playgroup-waits-for-3d
Function PlayGroup(ObjectReference akRef, String asGroup) Global
  If akRef == None
    Return
  EndIf
  Cell home = akRef.GetParentCell()
  Float giveUp = Utility.GetCurrentRealTime() + 5.0
  While !akRef.Is3DLoaded() && !akRef.IsDisabled() && home && home.IsAttached() && Utility.GetCurrentRealTime() < giveUp
    Utility.Wait(0.05)
  EndWhile
  akRef.PlayAnimation(asGroup)
EndFunction

; SetDestroyed(1) deferred until the clip that preceded it has finished.
;
; TES4 pairs `playgroup <grp>` with `setDestroyed 1` on the very next line
; (CTrigTripwire01SCRIPT, CTrapLogs01SCRIPT, CTrapCaveIn01SCRIPT,
; MPlanksBreakAway01Script).  In Oblivion that was harmless: with no
; destruction data on the record, setDestroyed only stopped the object being
; activated again.  Oblivion ships ZERO DEST subrecords, so nothing we convert
; has a destroyed state either -- but Skyrim's SetDestroyed still RESETS THE
; REFERENCE'S 3D, and doing that one line after PlayAnimation tore down the
; NiControllerSequence before a single frame of it had been drawn.  That is
; what stopped the tripwire visibly snapping when it was walked over.
;
; Waiting first preserves both halves of the original intent: the break
; animation plays to completion, and the object still ends up destroyed so it
; cannot fire a second time.  Same 1.0s budget as ReleaseBreakaway, chosen the
; same way -- Papyrus cannot query a Gamebryo sequence's length, and every
; converted break clip but one outlier finishes well inside it.
Function DestroyAfterAnimation(ObjectReference akRef, FormList akDestroyed) Global
  If akRef == None
    Return
  EndIf
  Utility.Wait(1.0)
  ; Through the mirroring setter, never the bare native: a converted
  ; `getdestroyed` reads the FormList (see SetDestroyed/GetDestroyed below).
  SetDestroyed(akRef, akDestroyed)
EndFunction

; TES4 `target.Activate actor 1`: run the target's OnActivate block with `actor`
; as its action ref.  A converted door script skips its block for an NPC that
; merely walks through the door; the target is listed in akUses so its
; OnActivate can tell this call from that, and takes itself off the list.
Function ActivateScripted(ObjectReference akTarget, ObjectReference akActor, FormList akUses) Global
  If akTarget == None
    Return
  EndIf
  If akTarget.GetBaseObject() as Door
    akUses.AddForm(akTarget)
  EndIf
  akTarget.Activate(akActor)
EndFunction

; TES4 `ref.AddScriptPackage Pkg`: the package runs above the actor's whole
; list from this call until it completes, is removed, or another is added.
; A forced package no actor lists is gated on a faction of its own; akPackages
; and akArmed pair each such package with its faction by index.  A package
; that is not in the list is only re-checked.  akPool holds 2 empty aliases
; per listed package (at its index x 2, hosts.POOL_SLOTS); the actor
; takes one, so the package reaches an actor no alias names (a reference the
; script chose at runtime, as SE05's torture target).
; See docs/commentary/tes5_import_package.md#script-packages-on-a-runtime-actor
Function AddScriptPackage(ObjectReference akRef, Package akPackage, FormList akPackages, FormList akArmed, Quest akPool = None) Global
  Actor who = akRef as Actor
  If who == None
    Return
  EndIf
  DisarmScriptPackages(who, akArmed)
  Int at = -1
  If akPackages && akArmed
    at = akPackages.Find(akPackage)
  EndIf
  If at >= 0
    who.AddToFaction(akArmed.GetAt(at) as Faction)
    If akPool
      FillPoolSlot(akPool, at * 2, 2, who)
      Return
    EndIf
  EndIf
  who.EvaluatePackage()
EndFunction

; TES4 `PickIdle` / `PlayIdle`: an idle on a standing actor.  The event ends the sitting animation of a seated one and
; leaves him on top of the seat, so he gets none.
; See: docs/commentary/script_convert.md#an-idle-never-unseats-an-actor
Function PlayIdle(ObjectReference akRef, String asEvent) Global
  Actor who = akRef as Actor
  If !who || who.GetSitState() == 0
    Debug.SendAnimationEvent(akRef, asEvent)
  EndIf
EndFunction

; TES4 `ref.RemoveScriptPackage`: the actor goes back to its own list.
Function RemoveScriptPackage(ObjectReference akRef, FormList akArmed) Global
  Actor who = akRef as Actor
  If who == None
    Return
  EndIf
  DisarmScriptPackages(who, akArmed)
  who.EvaluatePackage()
EndFunction

Function DisarmScriptPackages(Actor akActor, FormList akArmed) Global
  If akArmed == None
    Return
  EndIf
  Faction[] held = akActor.GetFactions(-128, 127)
  Int i = held.Length
  While i > 0
    i -= 1
    If akArmed.HasForm(held[i])
      akActor.RemoveFromFaction(held[i])
    EndIf
  EndWhile
EndFunction

; ==========================================================================
; Spoken lines: TES4 `set T to [ref.]Say[To] [target,] Topic`
; ==========================================================================
;
; TES4's Say/SayTo were SYNCHRONOUS: the engine picked the INFO, started the
; audio and RETURNED ITS LENGTH before the next script line ran, so a polled
; conversation is written as
;
;     if speaker == 4 && convTimer <= 0
;         set convTimer to SayTo player, CharGenMain     ; := line length
;     endif
;
; and every other participant waits on the same countdown.  Papyrus Say() is
; fire-and-forget and returns nothing, so the length has to come from the
; engine's OWN signal that the line is under way: the INFO's OnBegin fragment.
; Every converted INFO carries a Begin+End fragment whose fixed job is to call
; LineBegan / LineEnded here; the state lives in script Actor Values ON THE
; SPEAKER, so no property binding and no per-quest owner analysis is needed:
;
;     Variable03  real time this speaker's last End fragment ran (grace stamp)
;     Variable04  running average of this speaker's End overhead (adaptive tail)
;     Variable06  real time the current line began (diagnostics)
;     Variable07  claim token while a SayLine is in progress for this speaker
;     Variable08  claim deadline (game time, days) - a stale claim expires
;     Variable09  length of the line now playing (0 = not speaking)
;     Variable10  speaking deadline (game time) - a lost End fragment expires
;   and on the PLAYER, Variable05/06 = hi/lo halves of the FormID of the last
;   actor to speak a line inside the player's dialogue menu (PlayerIsInDialogue)
;   and Variable04 = the game-wide End-overhead average, and Variable07 =
;   the real time the line now playing ANYWHERE ends (_OtherLineInProgress:
;   Skyrim refuses a Say while another actor is mid-line).
;   🛑 NO Debug.Trace ON THIS PATH.  Every SayLine / LineBegan / LineEnded used
;   to write a "TES4Say ..." trace.  Papyrus builds the whole concatenated
;   string -- including the Utility.GetCurrentRealTime() calls and the
;   IsInCombat/IsWeaponDrawn/IsAlerted queries inside it -- BEFORE Debug.Trace
;   decides whether logging is even enabled, so the cost was paid on every
;   line whether or not the user had Papyrus logging on.  Removed 2026-08-17
;   while hunting the per-line stutter.  If a Say path ever needs tracing
;   again, gate it behind a compile-time flag so a shipping build pays nothing.
;
; SayLine restores the TES4 contract exactly: it BLOCKS until the engine has
; begun the line, then returns THAT LINE'S REAL LENGTH AND NOTHING MORE, and
; the caller's script goes on immediately - the countdown, the `speaker`
; handoff and any `set convTimer to convTimer + 2` pause the End result adds
; all behave as they did in Oblivion.  The End-overhead grace that used to be
; added to the return value is held in _IsSpeaking instead, so it is paid only
; by a re-Say on the same actor and never by a handoff to the next speaker.
; A Say nothing under the topic qualifies for returns 0 after SAY_START_WAIT,
; and the caller's own poll simply retries - which is what Oblivion did too.
;
; Waits, in order:
;   * the speaker is in the player's dialogue menu -> wait (Oblivion froze
;     GameMode while any menu was open; a Say on an actor in dialogue is lost
;     or, per the CK wiki, can crash);
;   * the speaker is still speaking a tracked line -> wait for its End
;     (Oblivion cut the line; Skyrim silently DROPS the new Say instead, and
;     with it the result script that advances the scene);
;   * one waiter per speaker: a second SayLine while one is pending returns
;     a short backoff instead of queueing a duplicate.

; Seconds added to the returned line length.
;
; ð THE TAIL IS NOT DEAD AIR ANY MORE.  It used to be added to the value
; SayLine returns, i.e. charged to the CALLER'S COUNTDOWN, so every line was
; followed by a silence of one tail before the script even looked for the next
; line.  Measured 2026-08-16 (temp/chargen_rec_5.log, 90 transitions): of the
; 31 audible gaps, 26 handed off to a DIFFERENT actor -- median 1.49s -- and
; for those the tail buys nothing at all, because it exists only to stop the
; SAME actor being re-Said while the engine still counts him as talking.
;
; So the tail is no longer returned.  It is enforced where it is actually
; needed instead: _IsSpeaking() holds a re-Say off until this speaker's End
; fragment has run plus the measured overhead (see the grace check there), and
; SayLine's pre-wait blocks on that.  A handoff to another actor pays nothing.
;
; The overhead is stable per machine but not knowable in advance (measured
; 2026-08-16 on the user's setup: median 0.37s, p90 0.54s single-response;
; 11-24s under a starved VM), so it is MEASURED: LineEnded records each
; line's overhead into a per-speaker running average (Variable04) and a
; global one on the player.
; How long SayLine waits for the engine's OnBegin fragment before declaring
; the line dropped.  With SAY_HOLD it BOUNDS how long a SayLine call can block,
; so the say-timer hold the converter emits must outlast both -- converter.py
; keeps SAY_START_WAIT in step.  Nominal: the engine begins a line it accepts
; within ~0.15-0.26s (measured), and each iteration is a VM turn, so under
; load the real wait stretches with everything else.
; ---------------------------------------------------------------- tracing --
;
; Say-path diagnostics, OFF in every shipped build.
;
; 🛑 NEVER call Debug.Trace directly on the Say path.  Papyrus evaluates a
; call's arguments BEFORE the callee decides to discard them, so a trace like
;   Debug.Trace("... " + _Who(a) + " ... " + Utility.GetCurrentRealTime())
; pays for the FormID lookup, the native time query and the whole string
; concatenation on every line even when Papyrus logging is disabled.  Six such
; traces used to sit in SayLine/LineBegan/LineEnded and ran on every spoken
; line in the game.
;
; Routing them through this one function makes the cost a single Bool test
; against a constant, which the compiler folds away when SAY_TRACE() is False.
; Flip SAY_TRACE to True ONLY for a local diagnostic build.
Bool Function SAY_TRACE() Global
  Return False
EndFunction

Function _SayTrace(String asTag, Float afValue) Global
  If SAY_TRACE()
    Debug.Trace("TES4Say " + asTag + " " + afValue)
  EndIf
EndFunction

Float Function SAY_START_WAIT() Global
  Return 1.5
EndFunction

; How long SayLine waits for its own speaker to be free (a line of its own, a
; conversation with the player).  With SAY_START_WAIT it bounds how long a
; SayLine call can block, which the converter's say-timer hold must outlast:
; converter.py keeps SAY_HOLD in step.
; See docs/commentary/script_convert.md#a-say-holds-its-timer
Float Function SAY_HOLD() Global
  Return 600.0
EndFunction

; How long to wait for the engine to BEGIN a line before treating it as
; refused.  Measured: an accepted line begins in 0.15-0.31s (n=76, 2026-08-16),
; so 0.4s covers every accepted case with margin while cutting the cost of a
; refusal from 1.5s to 0.4s.  That matters because a caller waiting on a
; refused line also blocks the actor whose turn it really is -- see the loop in
; SayLine for the measured case (Glenroy's "Usual mixup with the Watch").
Float Function SAY_ACCEPT_WAIT() Global
  Return 0.4
EndFunction
Float Function SAY_TAIL_MIN() Global
  Return 0.35
EndFunction
Float Function SAY_TAIL_MAX() Global
  Return 2.5
EndFunction
Float Function SAY_TAIL_MARGIN() Global
  Return 0.2
EndFunction
Float Function SAY_TAIL_DEFAULT() Global
  Return 0.8       ; until anything has been measured
EndFunction

; The tail for this speaker's next line: its own measured End overhead if it
; has one, else the game-wide one, else the default -- plus the margin.
Float Function _TailFor(Actor a) Global
  Float est = 0.0
  If a != None
    est = a.GetActorValue("Variable04")
  EndIf
  If est <= 0.0
    est = Game.GetPlayer().GetActorValue("Variable04")
  EndIf
  If est <= 0.0
    Return SAY_TAIL_DEFAULT()
  EndIf
  Float tail = est + SAY_TAIL_MARGIN()
  If tail < SAY_TAIL_MIN()
    tail = SAY_TAIL_MIN()
  ElseIf tail > SAY_TAIL_MAX()
    tail = SAY_TAIL_MAX()
  EndIf
  Return tail
EndFunction

; NON-BLOCKING SayLine, for callers on the ENGINE'S DISPATCH PATH.
;
; ð DON'T BLOCK A FRAGMENT OR AN ENGINE CALLBACK.  SayLine waits for the
; engine's OnBegin fragment, which takes 0.18s median but up to SAY_START_WAIT
; (1.5s) when the line is refused.  In an OnUpdate poll that wait costs only
; that script's own tick.  In a quest stage fragment, an INFO fragment, or an
; OnPackageEnd / OnPackageStart / OnHit / OnCombatStateChanged callback it
; holds up the rest of that fragment or event, and the events queued behind it.
;
; UNCONFIRMED: this wait was once blamed for the "massive stutter as a new line
; starts" the user reported (CharacterGen's Fragment_Stage_0016 / _0044 both
; blocked).  Moving those sites to this form never fixed the stutter; its
; cause is still unknown.
;
; So on those paths we fire the line and DO NOT WAIT.  The countdown gets the
; caller's authored fallback (the topic's measured longest response, supplied
; by the converter) instead of the engine's exact length.  The speaker is
; still claimed and still tracked by LineBegan/LineEnded, so nothing can
; re-Say over the line -- only the RETURNED length is an estimate rather than
; a measurement, and only for these few sites.
Float Function SayLineNoWait(ObjectReference akSpeaker, Topic akTopic, Float afFallbackLength) Global
  If akSpeaker == None || akTopic == None
    Return afFallbackLength
  EndIf
  Actor a = akSpeaker as Actor
  If a == None || (a as Form).GetFormID() == 0x14
    akSpeaker.Say(akTopic)
    Return afFallbackLength
  EndIf
  ; Respect a line already in flight exactly as SayLine does: issuing a Say
  ; over a live line drops it AND loses that line's End result.
  If a.IsInDialogueWithPlayer() || _IsSpeaking(a)
    Return SAY_BUSY()   ; busy: the caller's poll retries, same as a contended SayLine
  EndIf
  a.SetActorValue("Variable09", 0.0)
  a.Say(akTopic)
  Return afFallbackLength
EndFunction


Float Function SayLine(ObjectReference akSpeaker, Topic akTopic, Float afFallbackLength) Global
  Actor a = akSpeaker as Actor
  If a == None || akTopic == None || (a as Form).GetFormID() == 0x14
    ; Not an actor we can track (a talking activator, the player): open loop.
    If akSpeaker != None && akTopic != None
      akSpeaker.Say(akTopic)
    EndIf
    Return afFallbackLength
  EndIf
  Float now = Utility.GetCurrentGameTime()
  If a.GetActorValue("Variable07") > 0.0 && now < a.GetActorValue("Variable08")
    Return SAY_BUSY()   ; another SayLine already owns this speaker's next line; poll again shortly
  EndIf
  ; Claim the speaker.  SetActorValue lands on the game thread a frame later,
  ; so two callers arriving in the same frame both read "free" above; the
  ; token + re-read after a frame lets exactly one of them keep the claim.
  ;
  ; The re-read only needs ONE FRAME to have passed, and Utility.Wait(0.0)
  ; yields exactly that.  It used to be Wait(0.05), which yields for at least
  ; 50ms and was paid on EVERY line -- part of the per-line cost the
  ; 2026-08-16 recording measured as a 0.73s median between a line's End and
  ; the next Say being issued.
  Float token = Utility.RandomFloat(1.0, 1000000.0)
  Float claimDays = _GameDays(5.0)   ; a claim not renewed for 5s is stale
  a.SetActorValue("Variable07", token)
  a.SetActorValue("Variable08", now + claimDays)
  Utility.Wait(0.0)
  If a.GetActorValue("Variable07") != token
    Return SAY_BUSY()
  EndIf
  ; Wait out the player's dialogue menu and any line still playing.
  ; Wait for the speaker to be free.  _IsSpeaking covers BOTH a live line and
  ; the post-End grace, so there is no separate settle wait any more: the old
  ; flat Utility.Wait(0.25) after every busy wait was pure dead air on top of
  ; a condition that is now exact.  0.05 steps because the loop exits on an
  ; AV stamp, not on a race with the fragment.
  ; The other-speaker wait is CAPPED.  _IsSpeaking on our own actor may wait
  ; as long as it likes (that line is ours and its End is coming), but another
  ; actor's line is only a reason to hold off, never a reason to stall: cap it
  ; at SAY_START_WAIT so this can never cost more than the drop it replaces,
  ; and so one unrelated ambient line cannot hold up a whole conversation.
  Float otherCap = SAY_ACCEPT_WAIT()
  Float waited = 0.0
  While waited < SAY_HOLD() && (a.IsInDialogueWithPlayer() || _IsSpeaking(a) \
                           || (waited < otherCap && _OtherLineInProgress()))
    Utility.Wait(0.05)
    waited += 0.05
    a.SetActorValue("Variable08", Utility.GetCurrentGameTime() + claimDays)
  EndWhile
  ; Request the line and wait for the engine to begin it (LineBegan stores
  ; the length in Variable09).
  a.SetActorValue("Variable09", 0.0)
  Float t0 = Utility.GetCurrentRealTime()
  _SayTrace("SAY", 0.0)
  ; A line starts in REAL time (its voice file is read first), and the wait
  ; below counts game time: a sped-up test run gave up on lines that were about
  ; to play.  The runtime runs such a game at real speed between these two
  ; events; in normal play they do nothing.
  ; See: docs/commentary/headless_testing.md#a-line-starts-in-real-time
  a.SendModEvent("TES4LineAsked")
  a.Say(akTopic)
  ; The engine begins a line it ACCEPTS within 0.15-0.31s (measured
  ; 2026-08-16, n=76: med 0.15, max 0.31).  Anything still silent well past
  ; that was refused, and every further tick is pure dead air on a line that
  ; will never play -- while it also blocks the speaker whose turn it
  ; genuinely is, because a Say is refused while another actor is mid-line.
  ;
  ; 🛑 THIS COSTS THE REAL NEXT SPEAKER, NOT JUST THE CALLER.  Measured in
  ; temp/chargen_rec_5.log: Renault's line ended at 118.386 and his own poll
  ; re-fired at 118.364 -- the turn had passed to Glenroy, but `speaker` is
  ; handed over inside the End FRAGMENT, so for the ~0.4s until that ran
  ; Renault's `speaker == 2 && convTimer <= 0` guard was still open.  His
  ; doomed request then sat until 120.828 and Glenroy's "Usual mixup with the
  ; Watch" was held to a 2.35s gap when its neighbours were 0.3-0.8s.
  ;
  ; So the wait scales to what an accepted line actually needs.  A dropped
  ; line now costs ~0.4s instead of 1.5s.  SAY_START_WAIT stays the bound the
  ; pre-charge is sized against, because a caller may still block that long
  ; when the VM is starved -- this only stops us WAITING OUT a refusal.
  Float len = _AwaitLineStart(a)
  a.SetActorValue("Variable07", 0.0)
  If len <= 0.0
    Return 0.0   ; dropped: nothing under the topic qualified (or the engine refused it)
  EndIf
  If len < 0.02
    len = afFallbackLength   ; began, but the line has no measured voice file
  EndIf
  ; ð LENGTH ONLY -- no tail.  TES4's Say returned the line's length and
  ; nothing more, and the caller's countdown is meant to expire when the audio
  ; does.  Adding the tail here padded EVERY line with a silence that only a
  ; same-actor re-Say ever needed; _IsSpeaking's grace window enforces that
  ; case directly.
  Return len
EndFunction

; How many more times SayUntilBegun asks for a line the engine did not begin.
Int Function SAY_REASKS() Global
  Return 8
EndFunction

; A bare Say whose script waits for the line's SayToDone. FO3 / FNV's Say cut
; in on a line the actor was already speaking (an ambient hello); Skyrim drops
; the new Say, the SayToDone never comes and the script waits for good. So the
; line is asked for again, every half second, until it begins.
; See: docs/commentary/script_convert.md#saytodone
; A script's `Say Greeting`: akTopic is the greeting of the quest owning the
; speaker's lines. Those lines speak only when talked to (a greeting never
; plays as a passing hello) unless akScripted is 1, so it is held at 1 while
; the engine picks the line. TES4's Say cut in on a line the actor was
; speaking (a combat grunt); Skyrim drops it, so an actor's greeting waits for
; the speaker, and is asked again (SAY_REASKS) until it begins.
; See: docs/commentary/tes5_import_dialogue.md#scripted-greetings
Function SayGreeting(ObjectReference akSpeaker, Topic akTopic, GlobalVariable akScripted) Global
  If akSpeaker == None || akTopic == None
    Return
  EndIf
  Actor a = akSpeaker as Actor
  If a == None || (a as Form).GetFormID() == 0x14
    akScripted.SetValue(1.0)
    akSpeaker.Say(akTopic)
    Utility.Wait(0.5)
    akScripted.SetValue(0.0)
    Return
  EndIf
  Int asks = 0
  Float len = 0.0
  While len == 0.0 && asks <= SAY_REASKS()
    Float waited = 0.0
    While waited < SAY_HOLD() && (a.IsInDialogueWithPlayer() || _IsSpeaking(a))
      Utility.Wait(0.05)
      waited += 0.05
    EndWhile
    a.SetActorValue("Variable09", 0.0)
    akScripted.SetValue(1.0)
    a.SendModEvent("TES4LineAsked")
    a.Say(akTopic)
    len = _AwaitLineStart(a)
    akScripted.SetValue(0.0)
    asks += 1
  EndWhile
EndFunction

; Waits up to SAY_ACCEPT_WAIT for the line just asked of `a` to begin, then
; settles it: its length (Variable09, which LineBegan stores), 0.0 if refused.
Float Function _AwaitLineStart(Actor a) Global
  Float t = 0.0
  While t < SAY_ACCEPT_WAIT() && a.GetActorValue("Variable09") == 0.0
    Utility.Wait(0.05)
    t += 0.05
  EndWhile
  a.SendModEvent("TES4LineSettled")
  Return a.GetActorValue("Variable09")
EndFunction

; What SayLine returns while another SayLine holds the speaker; no measured line is this long.
Float Function SAY_BUSY() Global
  Return 0.499
EndFunction

; SayLine, asked again while the engine refuses the line or another caller
; holds the speaker: the line's length, 0.0 if it never began.  A busy engine
; may begin a line just after SayLine gave it up (Variable09 then holds its
; length), so that is waited for before asking again.
; See: docs/commentary/tes5_import_dialogue.md#a-refused-line-is-asked-again
Float Function SayLineUntilBegun(ObjectReference akSpeaker, Topic akTopic, Float afFallbackLength) Global
  Actor a = akSpeaker as Actor
  Int asks = 0
  Float len = SayLine(akSpeaker, akTopic, afFallbackLength)
  While (len <= 0.0 || len == SAY_BUSY()) && asks < SAY_REASKS()
    Float t = 0.0
    While t < 1.0 && (len == SAY_BUSY() || a.GetActorValue("Variable09") == 0.0)
      Utility.Wait(0.1)
      t += 0.1
    EndWhile
    If len <= 0.0 && a.GetActorValue("Variable09") >= 0.02
      Return a.GetActorValue("Variable09")
    ElseIf len <= 0.0 && a.GetActorValue("Variable09") > 0.0
      Return afFallbackLength
    EndIf
    len = SayLine(akSpeaker, akTopic, afFallbackLength)
    asks += 1
  EndWhile
  If len == SAY_BUSY()
    Return 0.0
  EndIf
  Return len
EndFunction

Function SayUntilBegun(ObjectReference akSpeaker, Topic akTopic) Global
  SayLineUntilBegun(akSpeaker, akTopic, 1.0)
EndFunction

; A poll calling a StartConversation walk stores this before the walk and 0.0
; after; while WalkPending, the poll's 5s insurance passes skip, so the walk is
; not restarted mid-conversation.  Game time, so it survives a reload; the
; 15-minute bound frees the poll if the walking pass aborted.
Float Function WalkDeadline() Global
  Return Utility.GetCurrentGameTime() + _GameDays(900.0)
EndFunction

Bool Function WalkPending(Float afUntil) Global
  Return afUntil > 0.0 && Utility.GetCurrentGameTime() < afUntil
EndFunction

; Marks the speaker's Variable05 while ConverseLine waits for LineBegan to name the line.
Float Function CONVERSE_PENDING() Global
  Return -77.0
EndFunction

; The length of a line LineBegan names within 1.5s of a SayLine that gave up
; on it (ConverseLine's speaker still carries CONVERSE_PENDING), else 0.0.
Float Function _BegunLate(Actor akSpeaker) Global
  Float t = 0.0
  While t < 1.5
    If akSpeaker.GetActorValue("Variable05") != CONVERSE_PENDING()
      Float len = akSpeaker.GetActorValue("Variable09")
      If len < 0.02
        len = 4.0
      EndIf
      Return len
    EndIf
    Utility.Wait(0.1)
    t += 0.1
  EndWhile
  Return 0.0
EndFunction

; One line of a TES4 StartConversation walk (the generated ConvRoute scripts):
; say akTopic, wait the line out, and return the played INFO's low 24 FormID
; bits, or 0 when nothing under the topic played.  Variable05 is borrowed only
; from the Say until the line begins, then restored: FNV scripts keep state there.
Int Function ConverseLine(Actor akSpeaker, Topic akTopic) Global
  If akSpeaker == None || akTopic == None || (akSpeaker as Form).GetFormID() == 0x14
    Return 0
  EndIf
  Float saved = akSpeaker.GetActorValue("Variable05")
  Float len = 0.5
  Int tries = 0
  Int drops = 0
  Bool busy = True
  While busy && tries < 40
    akSpeaker.SetActorValue("Variable05", CONVERSE_PENDING())
    len = SayLine(akSpeaker, akTopic, 4.0)
    busy = len == SAY_BUSY() && akSpeaker.GetActorValue("Variable05") == CONVERSE_PENDING()
    If !busy && len <= 0.0 && drops < 2
      ; SayLine gave up on the line.  It may still begin (a busy engine starts
      ; it after SayLine's short wait), or it was refused for the moment: the
      ; walk has no poll behind it to ask again, so ask again here.
      len = _BegunLate(akSpeaker)
      busy = len <= 0.0
      drops += 1
    EndIf
    If busy
      Utility.Wait(0.5)   ; another SayLine owns this speaker: retry, as SayLine's own callers do
    EndIf
    tries += 1
  EndWhile
  Int info = akSpeaker.GetActorValue("Variable05") as Int
  akSpeaker.SetActorValue("Variable05", saved)
  If len <= 0.0 || info <= 0
    Return 0
  EndIf
  Utility.Wait(len + 0.6)
  Return info
EndFunction

; OnBegin fragment hook: the engine has selected this INFO and started it.
; aiInfo is the INFO's FormID; a waiting ConverseLine reads it back.
Function LineBegan(ObjectReference akSpeakerRef, Float afLength, Int aiInfo = 0) Global
  Actor a = akSpeakerRef as Actor
  If a == None
    ; A talking activator (a speak-as speaker, see SpeakAs): no actor values of
    ; its own, so the length lands on the PLAYER for SpeakAsLine to read,
    ; and the game-wide "a line is playing until" record is stamped as for
    ; any speaker.  The player's own Variable09 is otherwise unused (the
    ; player is never a tracked speaker: see the 0x14 tests below).
    If akSpeakerRef != None
      Actor gp0 = Game.GetPlayer()
      Float len0 = afLength
      If len0 <= 0.0
        len0 = 0.01
      EndIf
      gp0.SetActorValue("Variable09", len0)
      Float until0 = Utility.GetCurrentRealTime() + len0
      If until0 > gp0.GetActorValue("Variable07")
        gp0.SetActorValue("Variable07", until0)
      EndIf
    EndIf
    Return
  EndIf
  TES4_ForceGreetDone greeting = a.GetCurrentPackage() as TES4_ForceGreetDone   ; first: a Goodbye greeting ends it at once
  If (a as Form).GetFormID() == 0x14
    Return
  EndIf
  If aiInfo != 0 && a.GetActorValue("Variable05") == CONVERSE_PENDING()
    a.SetActorValue("Variable05", Math.LogicalAnd(aiInfo, 0xFFFFFF) as Float)
  EndIf
  Float len = afLength
  If len <= 0.0
    len = 0.01                 ; unknown length: still marks "speaking"
  EndIf
  _SayTrace("BEGIN", afLength)
  a.SetActorValue("Variable09", len)
  ; Speaking deadline: VERY generous.  It only exists so a LOST End (actor
  ; killed or unloaded mid-line) cannot strand the speaker as busy forever;
  ; a late one must always hold a re-Say off.  Measured 2026-08-16 under a
  ; starved VM (start of CharacterGen): End fragments of 1-2s lines ran
  ; 11-17s late, a 10s margin expired first, and the speaker's own poll
  ; re-Said the line ("Yessir" twice).
  Float bound = afLength
  If bound <= 0.0
    bound = 10.0
  EndIf
  a.SetActorValue("Variable10", Utility.GetCurrentGameTime() + _GameDays(bound + 30.0))
  ; A line spoken IN THE PLAYER'S DIALOGUE MENU: remember the speaker on the
  ; player, so PlayerIsInDialogue() can ask that actor whether the menu is
  ; still open (Skyrim has no direct "is the player in dialogue" query).  A
  ; greeting that ends the talk opens no menu here: it holds the polls as well.
  If akSpeakerRef.IsInDialogueWithPlayer()
    _TalksToPlayer(a, 0.0)
  ElseIf greeting && greeting.TakesLine()
    _TalksToPlayer(a, NO_MENU())
  EndIf
  a.SetActorValue("Variable03", 0.0)   ; a live line supersedes the End grace
  ; Game-wide "a line is in progress" record, kept on the PLAYER so any
  ; SayLine can consult it without knowing the other participants.  Skyrim
  ; refuses a Say while ANOTHER actor is mid-line, and the caller then burns
  ; the whole SAY_START_WAIT before finding out (measured 2026-08-16: 13 of
  ; 17 drops in temp/chargen_rec_5.log happened with a DIFFERENT actor
  ; speaking and the dropped actor silent).  Storing the deadline lets the
  ; pre-wait below hold off instead of being refused.
  Actor gp = Game.GetPlayer()
  Float until = Utility.GetCurrentRealTime() + len
  If until > gp.GetActorValue("Variable07")
    gp.SetActorValue("Variable07", until)
  EndIf
  a.SetActorValue("Variable06", Utility.GetCurrentRealTime())
EndFunction

; Marks a greeting spoken without a menu, on the low half of the partner's FormID (readers take it as an Int).
Float Function NO_MENU() Global
  Return 0.5
EndFunction

; True in a held poll while TES4 would have stood still: the Dialogue Menu is open, or a greeting without one is spoken.
; See docs/commentary/script_convert.md#a-slow-pass-keeps-its-time
Bool Function DialogueStopsClock() Global
  Float lo = Game.GetPlayer().GetActorValue("Variable06")
  Return lo > Math.Floor(lo) as Float || UI.IsMenuOpen("Dialogue Menu")
EndFunction

; Remembers `a` as the player's dialogue partner, for PlayerIsInDialogue; `afMark` is 0 or NO_MENU.
Function _TalksToPlayer(Actor a, Float afMark) Global
  Int fid = (a as Form).GetFormID()
  Actor p = Game.GetPlayer()
  p.SetActorValue("Variable05", Math.Floor(fid / 65536) as Float)
  p.SetActorValue("Variable06", (fid - Math.Floor(fid / 65536) * 65536) as Float + afMark)
EndFunction

; A forced greeting's package ended before LineBegan saw it on `a`: the line it ended on, if one begins now, is the greeting.
; See docs/commentary/tes5_import_dialogue.md#a-greeting-that-ends-the-talk-holds-the-scripts
Function GreetingEndedOnLine(Actor a) Global
  Float ended = Utility.GetCurrentRealTime()
  Int tries = 0
  While tries < 10
    If a.GetActorValue("Variable09") > 0.0 && a.GetActorValue("Variable06") > ended - 1.0
      _TalksToPlayer(a, NO_MENU())
      Return
    EndIf
    Utility.Wait(0.1)
    tries += 1
  EndWhile
EndFunction

; OnEnd fragment hook: the line (all of its responses) has finished -- or was
; cut.  Clears the speaking flag ONLY if it still belongs to THIS line.
;
; The player can skip a menu line (click through the greeting) or exit the
; menu; the skipped line's End fragment and the next line's Begin fragment
; then run in the same frame, and End can land SECOND.  An unconditional
; clear then wiped the flag of the line that had just started; the speaker's
; own poll saw him idle, its Say() INTERRUPTED the live line, and that line's
; End result -- CharGenEmperor09's `setstage 43` -- was lost (measured
; 2026-08-16, three of three runs showed the ordering, one soft-locked).  The
; fragment knows its own length, so match on it: a mismatch means a newer
; line owns the flag and it is left alone.
Function LineEnded(ObjectReference akSpeakerRef, Float afLength = -1.0) Global
  Actor a = akSpeakerRef as Actor
  If a == None
    ; Talking activator (speak-as): release the game-wide record and the length.
    If akSpeakerRef != None
      Actor gp0 = Game.GetPlayer()
      gp0.SetActorValue("Variable09", 0.0)
      gp0.SetActorValue("Variable07", 0.0)
    EndIf
    Return
  EndIf
  If (a as Form).GetFormID() == 0x14
    Return
  EndIf
  _SayTrace("END", afLength)
  Float began = a.GetActorValue("Variable06")
  Float cur = a.GetActorValue("Variable09")
  Bool mine = afLength < 0.0 || Math.abs(cur - afLength) < 0.006 || (afLength <= 0.0 && cur <= 0.02)
  Float actual = Utility.GetCurrentRealTime() - began
  If mine
    a.SetActorValue("Variable09", 0.0)
    ; Stamp the moment this line's End ran.  _IsSpeaking treats the next
    ; _TailFor(a) seconds as still-speaking, which is where the old SAY_TAIL
    ; padding now lives -- charged only to a re-Say on THIS actor, never to a
    ; handoff.
    a.SetActorValue("Variable03", Utility.GetCurrentRealTime())
    ; Release the game-wide record NOW.  It was stamped optimistically as
    ; began+length; a line the player skips ends early, and holding the next
    ; speaker off for audio that already stopped would be dead air.
    Game.GetPlayer().SetActorValue("Variable07", 0.0)
    ; Learn this machine's End overhead from a line that played through
    ; (a skipped/cut line ends early and says nothing about the overhead).
    Float over = actual - afLength
    If afLength > 0.02 && over >= 0.0 && over < 5.0
      Float prev = a.GetActorValue("Variable04")
      If prev <= 0.0
        a.SetActorValue("Variable04", over)
      Else
        a.SetActorValue("Variable04", prev * 0.6 + over * 0.4)
      EndIf
      Actor p = Game.GetPlayer()
      prev = p.GetActorValue("Variable04")
      If prev <= 0.0
        p.SetActorValue("Variable04", over)
      Else
        p.SetActorValue("Variable04", prev * 0.8 + over * 0.2)
      EndIf
    EndIf
  EndIf
EndFunction

; True while the player is in a dialogue menu with anyone -- Oblivion's
; GameMode never ran then, so converted actor polls skip their pass.  Called
; every poll tick by every actor script, so it must be CHEAP: two AV reads
; when nobody has stamped a dialogue speaker, and the stamp is cleared as
; soon as that speaker reports the menu closed, so the GetForm +
; IsInDialogueWithPlayer pair only runs while a dialogue is actually open.
Bool Function PlayerIsInDialogue() Global
  Actor p = Game.GetPlayer()
  Float hi = p.GetActorValue("Variable05")
  Float lo = p.GetActorValue("Variable06")
  If hi <= 0.0 && lo <= 0.0
    Return False
  EndIf
  If hi >= 32768.0
    p.SetActorValue("Variable05", 0.0)   ; a runtime-created (FF) reference: cannot be rebuilt as an Int
    p.SetActorValue("Variable06", 0.0)
    Return False
  EndIf
  ObjectReference r = Game.GetForm((hi as Int) * 65536 + (lo as Int)) as ObjectReference
  If r != None && r.IsInDialogueWithPlayer()
    Return True
  EndIf
  ; A Goodbye reply keeps playing after the menu closes (and the player can
  ; leave mid-line): Oblivion's menu stayed up until the line was over, so
  ; hold the polls until the last dialogue speaker has finished it.
  Actor ra = r as Actor
  If ra != None && _IsSpeaking(ra)
    Return True
  EndIf
  p.SetActorValue("Variable05", 0.0)
  p.SetActorValue("Variable06", 0.0)
  Return False
EndFunction

; The actor whose line last played in the player's dialogue menu, while that
; dialogue is still open or its last line still playing; None once it is over.
; (Actor.GetDialogueTarget() always returns None on the player.)
Actor Function DialogueSpeaker() Global
  If !PlayerIsInDialogue()
    Return None
  EndIf
  Actor p = Game.GetPlayer()
  Int fid = (p.GetActorValue("Variable05") as Int) * 65536 + (p.GetActorValue("Variable06") as Int)
  Return Game.GetForm(fid) as Actor
EndFunction

; True while a re-Say on THIS actor would be dropped or would cut a live line.
;
; Two states count as speaking:
;   * a tracked line is playing (Variable09 > 0), bounded by the lost-End
;     deadline in Variable10;
;   * the line's End fragment has JUST run and the engine still counts him as
;     talking -- the grace window.  Variable03 holds the real time the End
;     fragment finished, and the tail (this actor's measured End overhead) is
;     how long after that a Say is still refused.
;
; The grace is what SAY_TAIL used to buy by padding the caller's countdown.
; Holding it HERE instead means only a re-Say on the same actor pays it; a
; handoff to a different speaker starts immediately.  That was 26 of the 31
; audible gaps in the 2026-08-16 recording.
; True while ANY tracked line is still playing anywhere.
;
; Skyrim refuses a Say issued while another actor is mid-line: the engine
; drops it silently, so SayLine sits out its whole SAY_START_WAIT and returns
; 0.0, and the caller's poll retries a tick later.  That is the 2-3s cluster
; of gaps -- measured 2026-08-16, 13 of 17 drops in temp/chargen_rec_5.log
; had a DIFFERENT actor speaking while the dropped actor was silent, e.g.
;   90.56 drop Emperor  | others speaking: Renault
;   95.29 drop Renault  | others speaking: Emperor
; the conversation relay racing itself, because each participant's guard is
; `speaker == N && convTimer <= 0` and convTimer counts the AUDIO length --
; it reaches zero while the previous speaker's End fragment has yet to run.
;
; Waiting is strictly better than being refused: the wait ends the moment the
; other line finishes, whereas a refusal costs the full timeout AND a retry.
Bool Function _OtherLineInProgress() Global
  Float until = Game.GetPlayer().GetActorValue("Variable07")
  If until <= 0.0
    Return False
  EndIf
  ; GetCurrentRealTime restarts with the process, so a deadline saved by a
  ; LONGER earlier session sits far in the future: no line lasts two minutes.
  Float left = until - Utility.GetCurrentRealTime()
  Return left > 0.0 && left < 120.0
EndFunction

Bool Function _IsSpeaking(Actor a) Global
  If a.GetActorValue("Variable09") > 0.0 && Utility.GetCurrentGameTime() < a.GetActorValue("Variable10")
    Return True
  EndIf
  Float ended = a.GetActorValue("Variable03")
  If ended <= 0.0
    Return False
  EndIf
  ; A stamp from an earlier, longer session is in the FUTURE of this one;
  ; read as "just ended" it held the speaker busy for the whole 600s wait.
  Float since = Utility.GetCurrentRealTime() - ended
  Return since >= 0.0 && since < SAY_GRACE()
EndFunction

; How long after a line's End fragment a re-Say on the SAME actor is still
; refused.
;
; ð MEASURED, NOT GUESSED.  This used to be _TailFor(a) -- the full
; End-overhead average plus margin, about 0.57s -- inherited from when the
; same number padded the caller's countdown.  The 2026-08-16 recording says
; that is far too large: across 59 same-actor transitions the next Say
; succeeded as little as 0.00s after LineEnded and NOT ONE was dropped.  Once
; the End fragment has run the engine accepts the next line immediately.
;
; The reason the old SAY_TAIL genuinely mattered is a different one: it was on
; the CALLER'S TIMER, so a late End let the countdown expire while the line
; was still playing and the poll re-Said it (the duplicated "Yessir").  That
; case is now covered directly by Variable09 + the Variable10 deadline, which
; are exact.  So this only has to bridge the frame between LineEnded running
; and the engine's own talking flag clearing.
Float Function SAY_GRACE() Global
  Return 0.05
EndFunction


; Real seconds -> game-time days at the current TimeScale.  Deadlines are kept
; in GAME time because GetCurrentRealTime restarts with the process: a stamp
; saved in one session compares against a different clock in the next.
Float Function _GameDays(Float afSeconds) Global
  GlobalVariable ts = Game.GetFormFromFile(0x0000003A, "Skyrim.esm") as GlobalVariable
  Float scale = 20.0
  If ts != None && ts.GetValue() > 0.0
    scale = ts.GetValue()
  EndIf
  Return afSeconds * scale / 86400.0
EndFunction

; A TES4 quest script's cadence: its fQuestDelayTime, the 5 s default while that
; is 0, never under the converter's 0.1 s poll floor.
; See docs/commentary/script_convert.md#a-quest-script-keeps-its-delay
Float Function QuestDelay(Float afDelay) Global
  If afDelay <= 0.0
    Return 5.0
  ElseIf afDelay < 0.1
    Return 0.1
  EndIf
  Return afDelay
EndFunction

; The part of a late poll pass's afReal seconds that game time also saw
; (afGameDays), for getSecondsPassed.  TES4 counted only frames the world ran:
; a save-load restores game time and a paused menu stops it, while the real
; clock runs on.  A pass the VM delivered late keeps all of its time.  The 1 s
; margin absorbs game-time float rounding (0.26 s per pass past day 512).
; See docs/commentary/script_convert.md#a-slow-pass-keeps-its-time
; TES4 tested a GetSecondsPassed timer every frame, so it passed its limit by
; one frame at most: a pass's step stops at the limit it would cross
; (docs/commentary/script_convert.md#a-timer-stops-at-its-limit).
Float Function StepTo(Float afValue, Float afStep, Float afLimit, Bool abRising) Global
  If abRising && afValue < afLimit && afValue + afStep > afLimit
    Return afLimit - afValue
  ElseIf !abRising && afValue > afLimit && afValue - afStep < afLimit
    Return afValue - afLimit
  EndIf
  Return afStep
EndFunction

Float Function WorldSeconds(Float afReal, Float afGameDays, Float afInterval) Global
  If afGameDays < 0.0
    Return afInterval
  EndIf
  Float world = afGameDays / _GameDays(1.0)
  If afReal > world + 1.0
    Return world
  EndIf
  Return afReal
EndFunction

; ======================================================== reset interior ==
;
; TES4 `ResetInterior <cell>`.  Oblivion's cell cleanup also returned the
; references scripts had moved into the cell (the Arena's combatants live in a
; holding cell and die in the match cell); Skyrim's Cell.Reset() resets only
; references whose editor location is that cell.  The importer lists the
; moved-in references per cell (tes5_import/dialogue/reset_interior.py), and
; each one still in the cell goes back to its editor location.

Function ResetInterior(Cell akCell, FormList akMovers) Global
  If akCell == None
    Return
  EndIf
  Int i = 0
  If akMovers
    i = akMovers.GetSize()
  EndIf
  While i > 0
    i -= 1
    ObjectReference r = akMovers.GetAt(i) as ObjectReference
    If r && r.GetParentCell() == akCell
      r.MoveToMyEditorLocation()
    EndIf
  EndWhile
  akCell.Reset()
EndFunction

; ============================================================= speak-as ==
;
; TES4 `Say <topic> <force-subtitles> <speak-as NPC> [<voice-at-player>]` --
; a line spoken THROUGH a marker, shrine or door AS some NPC.  Skyrim's Say
; has no speak-as argument and keys voice lookup on the SPEAKER, and a bare
; XMarker STAT has no voice type at all.
;
; The importer gives each (emitter, NPC) pair a talking activator (TACT)
; carrying that NPC's voice type, placed at the emitter, and each call site a
; one-action scene in which that TACT speaks the topic
; (tes5_import/dialogue/speak_as.py).  A SCENE, not Say(): a non-actor's line
; only advances -- and so only retires its subtitle -- while a scene's
; dialogue action drives it, which is how vanilla speaks through its TACTs
; (Azura, the Night Mother, Potema).  A new TES4 Say cut the old line off:
; ForceStart does that for another scene's line, but on the SAME scene while
; it still plays it is ignored, so that scene is stopped first (the Arena
; announcer's second line comes 6.8s after a 6.6s first one, inside the
; line's 0.5s subtitle tail).
;
; The voice comes from each INFO's Speaker (the NPC TES4 spoke as), and
; TES4's voice-at-the-player flag is the INFO's 2D audio output -- both set by
; the importer, so nothing here moves or names a speaker.  akTopic is the
; caller's, for its length fallback; the scene names the line.
;
; TES4 Say chose its INFO AT THE CALL, and callers rely on it: the Arena
; announcer sets CityAnnounced = 1 on the next line, and the welcome INFO
; requires CityAnnounced == 0.  A scene chooses when its action starts, a
; moment later, so abWait holds the caller until the INFO's Begin fragment
; reports the line (LineBegan -> the player's Variable09), capped at
; SAY_START_WAIT.  The converter passes it only where blocking is safe (a
; poll, never a fragment or engine callback -- see SayLineNoWait).

Function SpeakAs(Topic akTopic = None, Scene akScene = None, Bool abWait = False) Global
  If akScene == None
    Return
  EndIf
  Actor gp = Game.GetPlayer()
  If abWait
    gp.SetActorValue("Variable09", 0.0)
  EndIf
  If akScene.IsPlaying()
    akScene.Stop()
    Float t = 0.0
    While t < 1.0 && akScene.IsPlaying()
      Utility.Wait(0.05)
      t += 0.05
    EndWhile
  EndIf
  akScene.ForceStart()
  If abWait
    Float w = 0.0
    While w < SAY_START_WAIT() && gp.GetActorValue("Variable09") == 0.0
      Utility.Wait(0.05)
      w += 0.05
    EndWhile
  EndIf
EndFunction

; The measuring form: `set T to marker.Say topic 1 voice 1` -- returns the
; selected line's real length, exactly as SayLine does for an actor.  The
; INFO's Begin fragment reports it through LineBegan, which for a non-actor
; speaker stashes it on the PLAYER (Variable09; the game-wide "a line is
; playing until" record in Variable07 is stamped as for any speaker).
Float Function SpeakAsLine(Float afFallbackLength, Topic akTopic = None, Scene akScene = None) Global
  If akScene == None
    Return afFallbackLength
  EndIf
  SpeakAs(akTopic, akScene, True)
  Float len = Game.GetPlayer().GetActorValue("Variable09")
  If len <= 0.0
    Return afFallbackLength      ; no length reported: fall back, never 0
  EndIf
  If len < 0.02
    Return afFallbackLength      ; began, but the line has no measured voice file
  EndIf
  Return len
EndFunction

; The non-blocking form, for the engine's dispatch path (see SayLineNoWait).
Float Function SpeakAsLineNoWait(Float afFallbackLength, Topic akTopic = None, Scene akScene = None) Global
  SpeakAs(akTopic, akScene)
  Return afFallbackLength
EndFunction


; ======================================================== oblivion gates ==
;
; TES4's CloseCurrentOblivionGate / CloseOblivionGate / ForceCloseOblivionGate
; are ENGINE calls with no Papyrus counterpart.  CloseCurrentOblivionGate does
; three things at once (UESP, "Oblivion:Oblivion Gates", console section:
; "This will close the gate you entered through and teleport you back to
; Cyrodiil"):
;
;   1. teleport the player out of the Oblivion worldspace, back to the gate;
;   2. mark that gate destroyed, so its ACTI stops spawning and the sigil
;      chain's `getdestroyed == 1` branches fire;
;   3. drop the gate's forced weather override.
;
; Converting it to a no-op severed the ONLY way out of every Oblivion realm:
; the player took the Sigil Stone, got the item, the fame and the fireworks,
; and then stood there forever.  Both of Bethesda's redundant exit routes end
; in this same call -- SigilRingBoomSCRIPT's 8.666s `gateTimer`, and the
; eleven TrigZoneCloseCurrentOblivion* trigger zones gated on `gotSigil == 1`
; -- so a single no-op killed all of them at once.  (Oblivion itself shipped
; this as a known bug on the Bruma gate, whose UESP workaround is to type
; CloseCurrentOblivionGate in the console: that function IS the exit.)
;
; WHICH GATE.  Skyrim has no "the gate you came through" concept, so the
; return target has to be captured on the way IN.  MQ00Script.nearOblivionGate
; holds exactly that reference while the player is beside the gate in Tamriel
; -- but every gate script CLEARS it to 0 in its own OnActivate ("we aren't
; 'near' any gate anymore -- we're in Oblivion!"), which is the same event
; that carries the player through.  So the converter injects a capture call
; BEFORE that clear (see _is_oblivion_gate_entry): the gate records ITSELF
; here as the player entered, and the clear then proceeds untouched so the
; authored weather/proximity logic is unchanged.
;
; WHERE IT IS STORED.  As the FormID of the gate, split hi/lo across two
; script Actor Values ON THE PLAYER -- the same mechanism LineBegan uses to
; remember the last actor to speak in the player's menu, and for the same
; reasons: it is vanilla-only, it persists across save/load and worldspace
; changes, and it needs no property binding on either side.
;
;   Variable01  hi half of the entered gate's FormID (0 = no gate held)
;   Variable02  lo half
;
; Variable01/02 are the only two of the engine's ten script AVs this
; conversion does not already use (03-10 are the say-line state above).
;
; A script variable on the GATE could not do this job: the gate's own cell is
; unloaded the entire time the player is inside the realm.  Nor could a
; linked ref -- Papyrus has GetLinkedRef but NO SetLinkedRef (it exists only
; in po3's SKSE plugin), so linked refs are editor-authored and read-only at
; runtime.

; Record `akGate` as the gate the player is currently entering.
Function EnterOblivionGate(ObjectReference akGate) Global
  If akGate == None
    Return
  EndIf
  Int fid = (akGate as Form).GetFormID()
  Actor p = Game.GetPlayer()
  p.SetActorValue("Variable01", Math.Floor(fid / 65536) as Float)
  p.SetActorValue("Variable02", (fid - Math.Floor(fid / 65536) * 65536) as Float)
EndFunction

; The gate the player entered through, or None if none was captured.
ObjectReference Function GetCurrentOblivionGate() Global
  Actor p = Game.GetPlayer()
  Float hi = p.GetActorValue("Variable01")
  Float lo = p.GetActorValue("Variable02")
  If hi <= 0.0 && lo <= 0.0
    Return None
  EndIf
  ; A runtime-created (FF……) reference cannot be rebuilt from an Int — the
  ; same guard PlayerIsInDialogue uses.  No vanilla or converted gate is
  ; runtime-created, but a PlaceAtMe'd one would land here.
  If hi >= 32768.0
    ClearOblivionGate()
    Return None
  EndIf
  Return Game.GetForm((hi as Int) * 65536 + (lo as Int)) as ObjectReference
EndFunction

Function ClearOblivionGate() Global
  Actor p = Game.GetPlayer()
  p.SetActorValue("Variable01", 0.0)
  p.SetActorValue("Variable02", 0.0)
EndFunction

; TES4 GetDisabled.
;
; In Oblivion "disabled" and "destroyed" are INDEPENDENT bits of the same
; reference (0x800 and 0x2000 of [ref+8]), and closing a gate set only the
; destroyed one -- so a closed gate stayed enabled and `getdisabled` kept
; reporting 0.  Scripts rely on that: MS48 and MS94 both open their poll with
;   if getdisabled == 1
;       return
;   endif
;   if getdestroyed == 1 && getstage <q> < N
;       setstage <q> N
; where the preamble is meant to skip a gate that was never OPENED, not one
; that has just been CLOSED.
;
; Skyrim has no separate "present" bit we can clear, so removing a closed gate
; has to use Disable() (see TurnGateOff).  That makes the native IsDisabled()
; true and turns those preambles into a blocker, permanently stranding the
; setstage below them -- the measured MS48-at-stage-10 defect.
;
; Restoring Oblivion's independence is one line: a DESTROYED reference is not
; reported as disabled.  The preamble keeps its original meaning (skip an
; unopened gate) and the destroyed branch stays reachable.
Bool Function GetDisabled(ObjectReference akRef, FormList akDestroyed) Global
  If akRef == None
    Return False
  EndIf
  If GetDestroyed(akRef, akDestroyed)
    Return False
  EndIf
  Return akRef.IsDisabled()
EndFunction

; Switch a gate off so it stops being drawn (and stops emitting its DOOR
; BNAM loop sound).
;
; SetDestroyed alone does NOT do this -- per the CK wiki a destroyed object
; "still exists, and continues to render and process events normally".  It is
; only non-interactable.  Taking it out of the world is Disable().
;
; A GATE CANNOT ALWAYS Disable() ITSELF.  Skyrim refuses Disable() on a
; reference that has an enable-state parent, logging
;   "(1201E8A3): cannot disable an object with an enable state parent."
; and doing nothing -- the live Papyrus error from the Kvatch gate, whose
; REFR carries XESP.Reference=00091229.  The parent IS the authored on/off
; switch: OblivionGateRandomScript reopens a spent gate with
; `set mySpawnMarker to getParentRef / mySpawnMarker.enable`.
;
; So: try the direct Disable() first and ASK THE ENGINE whether it took
; (IsDisabled()), rather than predicting which case applies.  If it was
; refused, walk up the enable-parent chain instead -- it can nest
; (OblivionRD001Gate01 -> 03 -> 02), hence the loop and the guard.
; The importer mirrors XESP into XLKR for gate-closing bases so GetLinkedRef
; can reach the parent at runtime (object_scripts._GETPARENTREF_BASES).
Function TurnGateOff(ObjectReference akGate) Global
  If akGate == None
    Return
  EndIf
  akGate.Disable()
  If akGate.IsDisabled()
    Return
  EndIf
  ; Refused => it has an enable parent.  Switch that off instead, walking up
  ; in case the chain nests.
  ObjectReference enabler = akGate.GetLinkedRef()
  Int guard = 0
  While enabler != None && guard < 8
    enabler.Disable()
    If enabler.IsDisabled()
      Return
    EndIf
    enabler = enabler.GetLinkedRef()
    guard += 1
  EndWhile
EndFunction

; CloseCurrentOblivionGate: teleport the player back to the gate they entered
; through, set its destroyed flag, and release the gate weather.
;
; That flag IS the whole closure -- verified against Oblivion.exe.  The
; command handler (0x515ef0) reaches ONLY the flag setter (0x46aa50, which
; ORs 0x2000 into [ref+8]); Disable (0x50a240, bit 0x800) is NOT reachable
; from it at any depth.  The visible portal is the looping `SpecialIdle` the
; gate's own GameMode re-issues while `GetDestroyed == 0`; once the flag is
; set the poll stops re-issuing it and the portal closes on its own.  So the
; conversion must NOT Disable() the gate -- Oblivion never does, and doing so
; would also make the poll's `if getdisabled == 1 / return` preamble swallow
; the `setstage` that the same poll owes the quest.
;
; The gate is ALWAYS destroyed.  TES4's optional integer argument is a "no
; reset" flag about the Oblivion CELL respawning, not about the gate: the two
; callers that pass 1 are named for it (SigilRingBoomNoResetSCRIPT and the
; TrigZone*NoResetSCRIPTs) and are otherwise byte-identical to the variants
; that pass nothing.  Treating it as "don't destroy" was measured wrong in
; game -- the Kvatch gate stayed standing and MS48 pinned at stage 10, since
; MS48OblivionGateScript's only `setstage ms48 50` is gated on
; `getdestroyed == 1`.
;
; Returns False when no gate was captured -- the player reached a realm by
; some route that never ran a gate OnActivate (a coc, a scripted MoveTo).
; Nothing sensible can be done in that case, and teleporting to a stale
; reference would be worse than staying put.
;
; A closed gate adds 1 to akGatesShut, Oblivion Gates Shut, as Oblivion.exe's
; own CloseCurrentOblivionGate adds 1 to the player's misc stat 13.
Bool Function CloseCurrentOblivionGate(FormList akDestroyed, GlobalVariable akGatesShut = None) Global
  ObjectReference gate = GetCurrentOblivionGate()
  If gate == None
    Return False
  EndIf
  ; Clear the capture FIRST: whatever happens below, this gate is spent, and a
  ; stale hold would send a later realm's exit to the wrong worldspace.
  ClearOblivionGate()
  ; Out of the realm first, matching the engine: the gate is a reference in
  ; the DESTINATION cell, so flagging it before the move would touch an
  ; object the player is still transitioning toward.
  Game.GetPlayer().MoveTo(gate)
  ; Order matters, and no timer is needed.  The gate's own GameMode poll
  ; opens with `if getdisabled == 1 / return`, ABOVE its `getdestroyed`
  ; stage check -- so switching the gate off is what once made the quest
  ; unreachable.  It no longer can: `getdestroyed` now reads the FormList,
  ; which SetDestroyed writes on THIS line, before the gate goes away.  The
  ; stage branch is satisfied by state, not by catching a live poll tick.
  SetDestroyed(gate, akDestroyed)
  TurnGateOff(gate)
  ; The realm's weather override does not survive the player leaving it, and
  ; the gate's own GameMode poll re-applies OblivionStormTamriel while the
  ; player stands next to it.
  Weather.ReleaseOverride()
  If akGatesShut
    akGatesShut.Mod(1)
  EndIf
  Return True
EndFunction

; TES4 GetDestroyed / SetDestroyed -- the destroyed FLAG.
;
; CK wiki, SetDestroyed: "Objects that have been Destroyed no longer present
; mouseover text and cannot be activated.  Note that they still exist, and
; continue to render and process events normally - they are not Disabled or
; Deleted, and their visual Destruction State, if any, is unaffected."
;
; So it is ONLY non-interactability -- three separate states share the word
; "destroyed" and must not be conflated: the FLAG (bit 0x2000 of [ref+8] in
; Oblivion.exe), enable state (bit 0x800, what Disable() writes), and the DEST
; destruction STAGE.  GetCurrentDestructionStage() and IsDisabled() each read
; one of the other two, and using either made `if getdestroyed == 1 / setstage`
; unreachable -- that is what pinned MS48 at stage 10.
;
; Skyrim exposes the setter to Papyrus (ObjectReference.SetDestroyed) but NOT
; the getter: GetDestroyed is a console/condition function (CTDA index 203),
; with no ObjectReference member -- 0 hits across every vanilla .psc.  So the
; flag is mirrored into a conversion-owned FormList as it is written.
; A FormList works on ANY reference type (the AV store used elsewhere here is
; Actor-only, and a gate is a DOOR) and its added entries persist in the save.
Function SetDestroyed(ObjectReference akRef, FormList akDestroyed, Bool abDestroyed = True) Global
  If akRef == None
    Return
  EndIf
  akRef.SetDestroyed(abDestroyed)
  If akDestroyed == None
    Return
  EndIf
  ; HasForm first: AddForm would otherwise stack duplicate entries on a
  ; reference destroyed twice, and RemoveAddedForm only drops one of them.
  If abDestroyed
    If !akDestroyed.HasForm(akRef)
      akDestroyed.AddForm(akRef)
    EndIf
  Else
    While akDestroyed.HasForm(akRef)
      akDestroyed.RemoveAddedForm(akRef)
    EndWhile
  EndIf
EndFunction

Bool Function GetDestroyed(ObjectReference akRef, FormList akDestroyed) Global
  If akRef == None || akDestroyed == None
    Return False
  EndIf
  Return akDestroyed.HasForm(akRef)
EndFunction

; ForceCloseOblivionGate / CloseOblivionGate: destroy a gate WITHOUT moving the
; player.  Called on the Tamriel side -- OblivionGateRandomScript and
; MS94/MQ11OblivionGateScript each call it from OnLoad to clean up gates still
; standing after MQ16 ends.  `akGate` is the calling reference itself.
Function CloseOblivionGate(ObjectReference akGate, FormList akDestroyed) Global
  If akGate == None
    Return
  EndIf
  SetDestroyed(akGate, akDestroyed)
  TurnGateOff(akGate)
EndFunction

; FO3/FNV `[talker.]SetTalkingActivatorActor [actor]` -- the talking activator
; speaks, and is spoken to, as the actor; with no actor, as itself.  Papyrus
; cannot set Skyrim's talking actor, so the importer gives every actor a
; talker speaks as a formlist holding that actor's own base (all listed in
; akLists), and ORs IsInList(<that list>) beside each GetIsID(<actor>) on its
; lines.  The talker's base leaves every list, then joins the one that holds
; the actor's base (tes5_import/dialogue/talking_as_falloutnv.py).

Function SetTalkingActivatorActor(ObjectReference akTalker, Actor akActor, FormList akLists) Global
  If akTalker == None || akLists == None
    Return
  EndIf
  Form talker = akTalker.GetBaseObject()
  Form actorBase = None
  If akActor
    actorBase = akActor.GetActorBase()
  EndIf
  Int i = akLists.GetSize()
  While i > 0
    i -= 1
    FormList speaking = akLists.GetAt(i) as FormList
    If speaking
      speaking.RemoveAddedForm(talker)
      If actorBase && speaking.HasForm(actorBase)
        speaking.AddForm(talker)
      EndIf
    EndIf
  EndWhile
EndFunction
