# Arrows

**Code:** `asset_convert/character/arrow_meshes.py`, called from `nif_converter.convert_nif`;
`tes5_import/record_types/arrow_flight.py` for the projectile's model.

An Oblivion-format arrow is told by its own `Prn` extra data, `Quiver`. Every ammo mesh of
Oblivion.esm (17), Nehrim.esm (14) and Morrowind_ob.esm (8) has it; no Morrowind.esm or Fallout ammo
mesh has a `Prn` at all, so neither is touched.

## <a id="arrow-length"></a>Length: the nock must lie where the hand closes

Both games put the arrow's tip at the model's origin and its nock down the Y axis, but the arrows are not
equally long. The drawing hand and the string are where Skyrim's animations put them, so an Oblivion arrow
was gripped about 12 units behind its own nock.

| Arrow | Nock at Y |
|---|---|
| Skyrim iron | -58.23 (all vanilla arrows: -58 to -66) |
| Oblivion iron, glass, silver, daedric and most others | -45.8 to -46.6 |
| Oblivion dwarven | -48.0 |
| Oblivion steel, key shaped, Rose of Sithis | -52.3 |
| Morroblivion chitin | -43.7 |

`fit_arrow_to_draw` resizes the source mesh, before any other pass, by 58.23 over its own nock depth
(1.11 to 1.33): node offsets, points, bodies, hulls and the joint's pivots. Nothing is left as a node
scale, so the collision and the picture agree. The quiver on the back grows with it: at the authored size it
was 32 units long against Skyrim's 44.

## <a id="flight-mesh"></a>The flight mesh: a shot arrow stays where it lands

Oblivion's ammo mesh holds two bodies, the arrow (0.5 kg) and the quiver (5 kg), tied by a
`bhkPrismaticConstraint`. Used as the projectile's model, the arrow left no arrow behind where it hit: nothing
to see. All 14 vanilla arrows fly as a mesh of their own: one body on layer 6, no quiver, no
constraint, no `Prn` or `INV`, and BSXFlags 211 (195 without the tracer's addon node).

`write_flight_mesh` writes that mesh, `<arrow>_flight.nif`, from the converted one, and the converted PROJ names
it. An import on its own builds the twins its output lacks
([twins](asset_convert_collision.md#twins-ship-with-the-import)).

## <a id="pickup-name"></a>The projectile's name: a shot arrow can be picked up

The Take prompt on a landed arrow needs a `FULL` on the PROJ itself; the AMMO's name is not used. 19 of
Skyrim.esm's 20 arrow projectiles have one, and the one without is `BoundArrowPROJ`, which is not meant to be
taken. Ours had none, so the crosshair passed over every converted arrow. Measured in game by aiming at the
landed arrow's own position: unnamed 0 of 9 taken, named 3 of 3.

What does not matter, each tried alone in game with the name still missing: the mesh (vanilla's own
`ironarrowflight.nif` under our PROJ is not taken either), body mass and inertia, BSXFlags, and the PROJ's OBND.
A Morrowind thrown weapon's projectile stays unnamed, because its ammo is a hidden round.
