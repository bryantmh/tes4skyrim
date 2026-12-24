ScriptName RGPinnedBody extends Actor
{A dead body hung on something: held at its pose's places by the board it is pinned to, and carried along as that moves.
See: docs/commentary/tes4_export_redguard.md#pinned-bodies}

ObjectReference Property Board Auto
{An invisible rigidBodyDummy.}
String[] Property Nodes Auto
{The skeleton's bones that are pinned.}
Float[] Property Places Auto
{x, y and z of each pin on the board.}

Event OnLoad()
  Int tries = 50
  While !Board.Is3DLoaded() && tries
    Utility.Wait(0.1)
    tries -= 1
  EndWhile
  Board.SetMotionType(Motion_Keyframed, False)
  ForceAddRagdollToWorld()
  Int i = 0
  While i < Nodes.Length
    Game.AddHavokBallAndSocketConstraint(Self, Nodes[i], Board, "AttachDummy", 0.0, 0.0, 0.0, Places[i * 3], Places[i * 3 + 1], Places[i * 3 + 2])
    i += 1
  EndWhile
EndEvent
