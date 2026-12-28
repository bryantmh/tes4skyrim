"""The official plugins of the two Fallout games, in load order, each game's root master first."""

#: Fallout 3's official plugins: its own game, and part of a Tale of Two Wastelands New Vegas install.
FALLOUT3 = ("Fallout3.esm", "Anchorage.esm", "ThePitt.esm", "BrokenSteel.esm", "PointLookout.esm", "Zeta.esm")
#: New Vegas's official plugins, with Fallout 3's as Tale of Two Wastelands loads them.
NEW_VEGAS = ("FalloutNV.esm", "DeadMoney.esm", "HonestHearts.esm", "OldWorldBlues.esm", "LonesomeRoad.esm",
             "GunRunnersArsenal.esm", "CaravanPack.esm", "ClassicPack.esm", "MercenaryPack.esm", "TribalPack.esm",
             *FALLOUT3)
