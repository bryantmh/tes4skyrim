ScriptName TES4_ForceGreetRest extends Package Hidden
{Shared fragment of a converted force greet that can fire again (no Once Per
Day, not forced by a script).  Oblivion keeps a speaker from greeting again for
fAIGreetingTimer seconds after a conversation ends; Skyrim re-picks a completed
force greet at once, so the same NPC re-greets the player in a loop.  OnEnd, which
comes as the conversation opens, sets the package's latch global (Latch) to now + that
many seconds in game time, and again until the conversation is over; the package's
first condition (GameDaysPassed >= Latch) fails until then.
OnBegin (Fragment_Hold) holds the conversation's exit while choices are listed.
See docs/commentary/tes5_import_package.md#a-force-greet-rests-after-its-greeting}

GlobalVariable Property Latch Auto

Function Fragment_0(Actor akActor)
  Rest()
  TES4Polyfill.ReevaluateAfterEnd(akActor, Self)
  While akActor.IsInDialogueWithPlayer()
    Rest()
    Utility.Wait(1.0)
  EndWhile
EndFunction

Function Rest()
  Latch.SetValue(Utility.GetCurrentGameTime() + TES4Polyfill._GameDays(Game.GetGameSettingFloat("fAIGreetingTimer")))
EndFunction

Function Fragment_Hold(Actor akActor)
  TES4Polyfill.HoldExitUntilAnswered(akActor)
EndFunction
