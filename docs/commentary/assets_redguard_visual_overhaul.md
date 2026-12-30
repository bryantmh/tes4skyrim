# Redguard Visual Overhaul

**Code:** `assets/redguard/visual_overhaul/`: `remodel.py` (the shared build), `refine.py`, `skins.py`, `parts.py`,
`foliage.py`, `review.py`, and one folder per model family with its `build.py` and README.

## <a id="why"></a>Why it exists

Redguard is a small, simple game: low-polygon models, 8-bit palette textures with no lighting maps, and a few
hundred distinct props. The conversion keeps that look faithfully, which is right for the base mod. Running in
Skyrim, though, the same places can carry far more detail than the 1998 engine could draw. The overhaul is the
**optional** layer that raises the visual fidelity: remodeled meshes with Skyrim's lighting shader (diffuse plus
normal map, specular, glossiness) and new textures, installed over the converted game. Leaving it out gives the
faithful conversion; installing it changes no record, script or placement, only how some models look.

Which models to remodel, and which a vanilla Skyrim mesh should replace instead, is ranked in
[redguard_remodel_priorities.md](../plans/redguard_remodel_priorities.md) (usage times benefit, whole families).

## <a id="how"></a>How a remodel replaces a model

- **Overrides.** The overhaul is its own mod, `output/Redguard Visual Overhaul`: `meshes/` and `textures/` in
  [archives](asset_convert_bsa.md#shared-mods) that win over `Redguard.bsa`, since its plugin loads later. A family's build
  writes loose files, which win over those archives until the next pack takes them in. Its [plugin](#overhaul-plugin) holds only its clothes.
- **Same path, new render geometry, original collision.** Each family's `build.py` reads the converted NIF from
  `output/Redguard.esm/Redguard.bsa` (`model_references`) as its base form, and `render_shapes.replace_geometry` swaps
  its render shapes for the remodel while keeping the converted Havok collision byte for byte. The player still
  walks on and bumps into exactly what the conversion built, so navmesh and placement stay valid.
- **Textures** go to `textures/redguard/<family>/` (`palm_remodel`, `harbor_boats`, `island_plants`,
  `rope_bridge`, `harbor_wall`, `hunding_overhaul`) with a
  `_n` normal map beside each diffuse; nothing reuses the palette textures.

## <a id="paths"></a>Which paths a remodel writes

The export writes models that draw alike once and keeps the first path
([one copy](tes4_export_redguard.md#one-copy)), so a model's path is not predictable from its scene: after that
change the four palm models live at `redcave/palmtr01`, `redcave/palmtr02`, `island/palmtr03` and
`island/palmtr04`, and `boat3up` only at `island/boat3up`. A build therefore names **models**, not paths:
`model_references` finds every `meshes/redguard/<folder>/<name>.nif` the archive holds for each name and the
build replaces all of them (a model still drawn differently under two palettes keeps two paths, and both get the
remodel). `publish` writes the files and first deletes that family's meshes the archive no longer holds, so a
rebuild after a conversion change leaves no orphaned override behind. Build against a fresh
`Redguard.bsa`: the paths come from it.

## <a id="contents"></a>Contents

| Family | Models | Status |
|---|---|---|
| `scenery` | `moatwall_*`, `aloe01`-`03`, and Skyrim's cliffs: in no scene of Redguard's | in the overhaul, [scenery](#scenery) |
| `palms` | `palmtr01`–`palmtr04` | in the overhaul, [refined](#foliage) |
| `boats` | `boat3up` (covered skiff), `boat4up` (red cutter), `boat5` (green cutter), `boat1`, `boat1upr` (striped lateen ship, sails set and furled), `boat2`, `boat2up` (square-rigged ship) | in the overhaul, [refined](#refining) |
| `plants` | `plant000`–`plant004` | in the overhaul, [refined](#foliage) |
| `bridge` | `ncplak01`, `ncpole01`, `nc_rope`, `nc_ropek` (swamp rope bridge) | in the overhaul, [refined](#refining) |
| `harbor_wall` | `hbarch`, `hbgate`, `hbgate1`, `hbgate2`, `hundwl01`, `oqgate01`-`oqgate05`, `twngate1`-`twngate9` | in the overhaul, [refined](#refining), [set piece](#set-pieces) |
| `temple` | `temple` | in the overhaul, [set piece](#set-pieces) |
| `observatory` | `ob_ext00`–`ob_ext12` (`ob_ext13` is a sky-colored shell, left out) | in the overhaul, [set piece](#set-pieces) |
| `lighthouse` | `lh_ext1` and its 19 kit pieces, houses and furniture included | in the overhaul, [set piece](#set-pieces) |
| `fountains` | `jc_fount`, `jc_water`, `ncfount1` | in the overhaul, [set piece](#set-pieces) |
| `barren_trees` | `nctree1`, `nctree02`, `nctree03` | in the overhaul, [refined](#refining): limbs rounded, root flared, twigs at every branch end |
| `town` | `bt_towr`, `ccgrate`, `hbbld01`-`hbbld04`, `hbblg01`-`hbblg04`, `hbbridge`, `hbjump01`, `hbjump02`, `hbjump04`, `jc_chim1`, `jc_chim2`, `mguild`, `mkarchs1`, `mkblg1`, `mkblg2`, `mkblg3a`, `mkblg4`-`mkblg7`, `pkarch`, `stblg00`, `stblg01`, `stblg01c`, `stblg02`, `tavern`, `tsblg01`-`tsblg07`, `tsblg09`, `tsblg11`, `tssblg01`-`tssblg04`, `twnbrdg` | in the overhaul, [houses](#houses) |
| `quarter` | `jailfr00`, `jc_bl000`-`jc_bl007`, `jc_bl009`, `jc_bl010`, `oq_beam`, `oq_ruin`, `oq_ruin2` | in the overhaul, [houses](#houses) |
| `dwarf_statue` | `dr_statu`, `dr_rtaro`, `dr_lfari`, `dr_lfaro`, `dr_swor1` (dwarven armor in the observatory) | in the overhaul, [statue](#statues) |
| `airship` | `dr_dirig` | in the overhaul, [inlays](#inlays) |
| `swamp_sculptures` | `nchorn1`, `nchorn2`, `ncsculp1`-`3` (N'Gasta's isle) | in the overhaul, [statue](#statues) |
| `arkay` | `arkay` (the four-armed idol) | in the overhaul, [statue](#statues) |
| `ironwork` | `signhg01`, `signhg02`, `bell` | in the overhaul, [statue](#statues) |
| `palace` | `piclm000`-`007`, `pilight0`-`2` | in the overhaul, [set piece](#set-pieces) |
| `catacomb` | `ctpill01`-`07`, `51`, `b1`, `b3`, `f1`-`f3`, `g1`, `g2`, `torchh01` (the torches' beaded wall plate), the urn pillars `cc#pill1`, `cc#pillb`, `cc#pills`, `ctpil65a`-`c`, `ctpil72a` | in the overhaul, [set piece](#set-pieces) |
| `tableware` | `ss_obj02`, `ss_obj06` (silver jars), `tv_bottl`, `tv_bmugg` | in the overhaul, [joinery](#joinery) |
| `graves` | `ncgrav02`, `ncgrav04` | in the overhaul, [joinery](#joinery) |
| `woven` | `avk_bskt`, `basket01`, `basket02`, `grainst1`, `grainstk`, `mkcarp1` | in the overhaul, [joinery](#joinery) |
| `cooperage` | `mkcrate1`, `barrel`, `cv_brl01` (powder barrel), `tv_barrl` (great cask) | in the overhaul, [joinery](#joinery) |
| `crossbow` | `dr_xbow`, `campw1`-`6`, `dr_arrow` | in the overhaul, [plates cut like a house's fittings](#houses) |
| `skeleton` | `skelhead`, `skelvrt1`-`3`, `skelvrt5`-`9`, `skelvrx1`-`7` | in the overhaul, [statue](#statues) |
| `braziers` | `cv_lite1`, `cv_lite3`-`5`, `cv_lite7` (goblin caverns) | in the overhaul, [statue](#statues) |
| `wagons` | `gypcart`, `gypwheel`, `gypshutr`, `bwaga001`, `gyptent`, `mktent1` | in the overhaul: a [house](#houses) on wheels, [joinery](#joinery), and cloth hung between its seams |
| `dark_pillars` | `ncpiller`, `ncpillr1`, `ncpill01`, `ncpill02` (Necromancer's Isle) | in the overhaul, [statue](#statues) |
| `hideout` | `hi_bld1`-`7` with their parts, `hi_int00`-`01` (the cavern), `hi_dock1`, `hi_catw1`-`3`, `hi_dpol1`-`3`, `hi_plnk1`, `hi_pole1`-`4`, `hi_ramp1`, `hi_hst1`, `hi_buoy1`, `window` (smugglers' hideout) | in the overhaul, [houses](#houses) |
| `furniture` | `alchair1`, `alctab01`, `ar_bunk`, `ar_chest`, `camp3`, `furnchr1`, `furntab1`, `furntbl2`, `island_camp3`, `island_furnchr1`, `island_tv_seat`, `jailbunk`, `mg_chr00`, `mg_chr01`, `mg_chst1`, `mg_chst2`, `necro_jailbunk`, `newbed`, `observat_newbed`, `palace00_ar_bunk`, `palace00_furnchr1`, `redcave_mg_chr00`, `redcave_mg_chr01`, `rr_chest`, `rr_chlid`, `rr_lidded`, `ss_armr`, `tv_seat`, `tv_table` | in the overhaul, [joinery](#joinery) |
| `dwarven_ruins` | `dr_arch1`, `dr_blc01`-`dr_blc06`, `dr_brg01`, `dr_brg03`-`dr_brg07`, `dr_expla`, `dr_explb`, `dr_explc`, `dr_expld`, `dr_exple`, `dr_explf`, `dr_flr2`, `dr_pil1a`, `dr_pil1b`, `dr_pil1c`, `dr_pil1d`, `dr_pil2`, `dr_pil3a`, `dr_pil3b`, `dr_pil3c`, `dr_pil4b`, `dr_pil4c`, `dr_pil4d`, `dr_pil4e`, `dr_pil8`, `dr_pil8a`, `dr_pil8b`, `dr_pil8e`, `dr_pulp1`, `dr_ruba1`-`dr_ruba4`, `dr_rubb1`-`dr_rubb5`, `dr_rubc1`-`dr_rubc3`, `dr_rubd2`, `dr_rubd3`, `dr_rube1`-`dr_rube3`, `dr_rubf1`-`dr_rubf4`, `dr_rubg1`-`dr_rubg3`, `dr_rubh1`-`dr_rubh6` | in the overhaul, [carved pages](#carved-pages) |
| `palace_doors` | `pidoor00`-`06` | in the overhaul, [carved pages](#carved-pages) |
| `necropolis` | `ncgazeb1`-`3`, `ncgaztop`, `nccript1`, `ncwalls`, `ncwalls1`, `ncwalls2` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `potions` | `xhealth`, `xironsk`, `xstrenth` | in the overhaul, [joinery](#joinery) |
| `dwarven_lamps` | `dr_lt_of`, `dr_lt_on`, `dr_lite2` | in the overhaul, [joinery](#joinery) |
| `candles` | `candbot1`, `candbot2`, `candtop1` | in the overhaul, [joinery](#joinery) |
| `mushrooms` | `cv_mush1`, `cv_mush2`, `cv_expl1` | in the overhaul, turned caps with gills |
| `mages_guild` | `mg_mirr`, `mg_pend1`, `mg_pend2`, `mg_stand`, `mg_tbl00`-`02` | in the overhaul, [joinery](#joinery) |
| `piers` | `hbdock02`-`hbdock08`, `hbdock10`, `ncdock01` | in the overhaul, [houses](#houses) |
| `plank_doors` | `jailcelldoor`, `jaildor1`, `pebgdor0`, `pebgdor1`, `pidoor08` | in the overhaul, [houses](#houses) |
| `crypt_doors` | `ctdoor01`-`05`, `58`, `b1`, `c1`, `d1`, `cc#39` (tunnel) | in the overhaul, [carved pages](#carved-pages) |
| `bookcases` | `mg_shlf1`, `nccase01`-`nccase03`, `shelves`, `ss_shelf` | in the overhaul, [joinery](#joinery) |
| `garden_walls` | `pkwall01`-`05` | in the overhaul, [carved pages](#carved-pages) |
| `dwarven_bridge` | `drbrida1`, `drbrida2`, `drwall1`-`6`, `drwallr1`, `drwallr2` | in the overhaul, [carved pages](#carved-pages) |
| `lanterns` | `lantern1`-`5`, `lanthol1` | in the overhaul, glowing glass |
| `shrine_circle` | `sh_pila`, `sh_pilb`, `sh_pilc`, `sh_top1`, `sh_top2` | in the overhaul, [joinery](#joinery) |
| `necro_goods` | `ncbench`, `nceye01`, `nceye02`, `nclight1`, `ncpodi01`, `ncpodi02`, `nctabl01`, `nctabl02` | in the overhaul, [joinery](#joinery) |
| `pavilions` | `plcenter`, `well01` | in the overhaul, [carved pages](#carved-pages) |
| `tavern_fittings` | `tv_bar`, `tv_kegs`, `tv_rail1`, `tv_rail2` | in the overhaul, [joinery](#joinery) |
| `trophy` | `pipiggie`, `tv_head` | in the overhaul, [sculpted](#statues) |
| `palace_kitchen` | `picookhd`, `pikitchn`, `piktplat`, `piktplt1`, `piktrail`, `piktsstr`, `piktstrs` | in the overhaul, [carved pages](#carved-pages) |
| `palace_hearth` | `furnpan0`-`furnpan3`, `picookgr`, `pifrgrt1`, `pifrgrte` | in the overhaul, [carved pages](#carved-pages) |
| `thassad` | `thashead`, `thassad` | in the overhaul, [sculpted](#statues) |
| `fire_bowls` | `jc_braze`, `pyre1`, `pyre2` | in the overhaul, [joinery](#joinery) |
| `vile_trees` | `ctre0000`, `vr_tree1`, `vr_tree2` | in the overhaul, alpha-tested leaves |
| `gates` | `ncgate01`-`04` | in the overhaul, [joinery](#joinery) |
| `books` | `books01`-`05` | in the overhaul, [joinery](#joinery) |
| `palace_stairs` | `pifrrail`, `piintbal`, `pintbrst`, `pintcrrl`, `pistbrst`, `pistcrrl` | in the overhaul, [joinery](#joinery) |
| `rigging` | `ctrope01`, `cv_rope`, `hi_chest`, `hi_coil`, `hi_hook`, `hi_line2` | in the overhaul, [joinery](#joinery) |
| `papers` | `cg_map`, `cg_map1`, `cg_map2`, `cg_roll`, `mg_book`, `opnbook` | in the overhaul, [maps](#maps) |
| `counters` | `camp2`, `cg_draft`, `gr_displ`, `ss_count`, `stand` | in the overhaul, [joinery](#joinery) |
| `pikes` | `rdpike` | in the overhaul, [joinery](#joinery) |
| `orrery` | `ob_ory00`-`12`, `ob_ory14`-`16` | in the overhaul, [plated machines](#plated-machines) |
| `scarab` | `scb_*` (15 parts) | in the overhaul, [plated machines](#plated-machines) |
| `signs` | `sign01`-`08` | in the overhaul, [carved pages](#carved-pages) |
| `dwarven_houses` | `dr_beam1`, `dr_brg02`, `dr_edra1`, `dr_edra2`, `dr_exen1`, `dr_exfnt`, `dr_exhs1`, `dr_exhs2`, `dr_exrb1`-`dr_exrb4`, `dr_exst1`, `dr_exst2`, `dr_extw1`, `dr_extw2`, `dr_step1`, `dr_xdoo2` | in the overhaul, [plated machines](#plated-machines) |
| `ngasta_tower` | `nt_tower` | in the overhaul, [houses](#houses) and [carved pages](#carved-pages) |
| `armory` | `rghalberd`, `rgspear`, `rgcheckeredshield` (and its first-person copy), `ar_sheld` | in the overhaul, [joinery](#joinery), [in the hand](#in-the-hand) |
| `dwarven_doors` | `dr_dor01`, `dr_dorb1`, `dr_dorb2`, `dr_dorc`, `dr_dorf1`, `dr_dorf2` | in the overhaul, [plated machines](#plated-machines) |
| `vile_realm` | `vr_bridg`, `vr_door`, `vr_oht` | in the overhaul, [carved pages](#carved-pages) |
| `palace_walks` | `plwlkfb`, `plwlkrl` | in the overhaul, [carved pages](#carved-pages) |
| `camp_tents` | `camp1` | in the overhaul, [joinery](#joinery) |
| `altars` | `ncaltar`, `ncaltar2`, `ncaltlid`, `ncblock2`, `ncblock3` | in the overhaul, [joinery](#joinery) |
| `amulet` | `rgitem11` | in the overhaul, [joinery](#joinery) |
| `bone_boat` | `ncboat` | in the overhaul, [grown things](#organic) |
| `casks` | `picask00`, `picaskst` | in the overhaul, [joinery](#joinery) |
| `catacomb_pieces` | `cc#80brz`, `ctblad02`, `ctblade`, `sg_pdstl` | in the overhaul, [joinery](#joinery) |
| `catacomb_stone` | `cc#80a`, `cc#80pil` | in the overhaul, [joinery](#joinery) |
| `cavern_irons` | `cv_lite8`, `cv_trch1`-`cv_trch4`, `ob_eng21` | in the overhaul, [refined](#refining) |
| `cavern_pieces` | `cv_sign`, `cv_tele2`, `cv_tele3`, `cv_wheel` | in the overhaul, [joinery](#joinery) |
| `charms` | `rgitem05`, `rgitem06`, `rgitem44`, `rgitem54`, `rgitem68`, `rgitem69`, `xstarrok` | in the overhaul, [statue](#statues) |
| `dwarven_banners` | `ball0000`, `dr_bnr1b`, `dr_bnr2a`, `dr_bnr2b` | in the overhaul, [dwarven plates](#plates) |
| `dwarven_clock` | `dr_clok1`-`dr_clok6`, `dr_eye1`, `dr_eye2` | in the overhaul, [joinery](#joinery) |
| `dwarven_dials` | `dr_dora1`-`dr_dora6`, `dr_flwr1`-`dr_flwr3`, `dr_flwr5`, `dr_flwr6`, `dr_flwr8`, `dr_flwr9`, `dr_laser`, `dr_pad01` | in the overhaul, [carved pages](#carved-pages) |
| `dwarven_furnace` | `dr_frnc` | in the overhaul, [dwarven plates](#plates) |
| `dwarven_masks` | `dr_mask0`, `dr_mask1` | in the overhaul, [refined](#refining) |
| `dwarven_pipes` | `dr_exmb`, `dr_exmc`, `dr_expp`, `dr_fit01`-`dr_fit16`, `dr_pip01`-`dr_pip05`, `dr_pip07`-`dr_pip10`, `dr_spike`, `dr_stm01` | in the overhaul, [dwarven plates](#plates) |
| `goblin_lamps` | `cv_lamp1`-`cv_lamp5` | in the overhaul, [joinery](#joinery) |
| `goblin_pieces` | `cv_brazr`, `cv_cage2`, `cv_cage3`, `cv_cageb`, `cv_cgchn`, `cv_dor05`, `cv_skul2`, `newcage` | in the overhaul, [joinery](#joinery) |
| `hand_pump` | `pump` | in the overhaul, [joinery](#joinery) |
| `hand_wheels` | `ncwheel`, `ts_wheel`, `wheel` | in the overhaul, [joinery](#joinery) |
| `hangings` | `hbcloth1`-`hbcloth5`, `tapstry`, `tv_bannr` | in the overhaul, [joinery](#joinery) |
| `harbor_lookout` | `ht_chair`, `ht_tele`, `ht_wheel` | in the overhaul, [joinery](#joinery) |
| `hermit_shack` | `shack01` | in the overhaul, [set piece](#set-pieces) |
| `imperial_banners` | `flag_01a`, `flag_02`, `flag_05`, `flag_06`, `flaga01`, `flagpole` | in the overhaul, [joinery](#joinery) |
| `ingredients` | `ncjewel`, `xamber`, `xsthair` | in the overhaul, [statue](#statues) |
| `keys` | `rgitem08`, `rgitem09`, `rgitem60`, `rgitem74`, `xkriskey` | in the overhaul, [joinery](#joinery) |
| `levers` | `ctlev01`, `ctlev02`, `lever`, `nclevr01` | in the overhaul, [joinery](#joinery) |
| `market_awning` | `canaa002` | in the overhaul, [joinery](#joinery) |
| `market_cart` | `mkcart1` | in the overhaul, [joinery](#joinery) |
| `palace_chandelier` | `pichndlr` | in the overhaul, [joinery](#joinery) |
| `palace_halls` | `pearmbal`, `pearmory`, `pearmytw`, `pebalcny`, `peballr0`, `peballrm`, `pebgtowr`, `pebktowr`, `pebkwal0`, `pebkwall`, `pecrnrtw`, `peinwall`, `pekingbt`, `pekitchn`, `pelwbkbt`, `pelwftbt`, `pemnbslt`, `pemnbsrt`, `pemndmlt`, `pemndmrt`, `pemntwt1`, `pemntwtp`, `penhwall`, `pertwall`, `peshbaly`, `pesmdome`, `pestable`, `peupbkbt`, `peupftbt` | in the overhaul, [carved pages](#carved-pages) |
| `palace_lift` | `pelever0`-`pelever4`, `pelift00`-`pelift07` | in the overhaul, [timbers](#timbers) |
| `remains` | `xear`, `xheart`, `xhorn`, `xpigsac`, `xsally` | in the overhaul, [grown things](#organic) |
| `shipwreck` | `shipwrk1`, `shipwrk2` | in the overhaul, [joinery](#joinery) |
| `shrines` | `shrine01`-`shrine04` | in the overhaul, [carved pages](#carved-pages) |
| `stalagmites` | `cv_stad1`, `cv_stad2`, `cv_stag`, `cv_stau1`, `cv_stau2`, `cv_stl01`-`cv_stl09`, `cv_stl11`, `cv_stl12`, `cv_stla1`, `cv_stla2`, `cv_stlb1`, `cv_stlb2` | in the overhaul, [grown things](#organic) |
| `stone_crown` | `crown` | in the overhaul, [refined](#refining) |
| `tabernacle` | `t_taber` | in the overhaul, [joinery](#joinery) |
| `temple_braziers` | `t_braze`, `t_holder` | in the overhaul, [joinery](#joinery) |
| `tomes` | `ncbook01`, `ncitem03`, `ob_ers03`, `ob_ers04`, `rgitem18`, `rgitem27`, `rgitem35`, `rgitem37`-`rgitem39`, `rgitem41`, `rgitem49`, `rgitem50`, `rgitem53`, `rgitem55`, `rgitem56`, `rgitem61`, `rgitem62`, `rgitem71`, `rgitem72`, `rgitem83`-`rgitem85`, `xiszbook`, `xplan`, `xtirsign`, `xwanted` | in the overhaul, [joinery](#joinery) |
| `trinkets` | `gr_comp`, `rgitem14`, `rgitem33`, `xbuckete`, `xcog`, `xcrowrun`, `xeyeglas`, `xflag`, `xflask`, `xhunding`, `xlocket`, `xpouch`, `xrune`, `xship`, `xweight` | in the overhaul, [joinery](#joinery) |
| `vials` | `alcbrok1`-`alcbrok4`, `mg_brok1`-`mg_brok4`, `mg_jar1`, `mg_jar2`, `ncelix01`, `ncelix02`, `ncitem01`, `ncitem02`, `potnbl01`, `potnbl02`, `potngr01`, `potngr02`, `potnrd01`, `potnrd02`, `potnyl01`, `potnyl02`, `powdor02`, `powdwt01`, `rgitem29`, `rgitem65`, `rgitem66`, `xwater1` | in the overhaul, [joinery](#joinery) |
| `weapons` | `atorswrd`, `cyswd1`, `cyswd2`, `drmswrd1`, `fireswor`, `gsword`, `gsword1a`, `ogax0000` | in the overhaul, [joinery](#joinery) |
| `anchor` | `ht_ankor` | in the overhaul, [joinery](#joinery) |
| `bones` | `ncbone01`, `ncbone02`, `ncchest` | in the overhaul, [grown things](#organic) |
| `caravan_stone` | `gypgrave`, `gypknob`, `gyppuzle`, `island_gypbench` | in the overhaul, [set piece](#set-pieces) |
| `cask_tap` | `icasktap` | in the overhaul, [joinery](#joinery) |
| `catacomb_relics` | `cc#80dr1`-`cc#80dr4`, `ctdial01`-`ctdial03`, `ctdoor73`, `ctdoor86`, `ctdorw01`, `cthand01`, `cthand02`, `cthead01`, `ctlock01`, `ctpad01`, `ctpad02`, `ctpad04`, `ctpad05`, `ctpada1`, `cv_trap1` | in the overhaul, [carved pages](#carved-pages) |
| `catacomb_rooms` | `access`, `catador2`, `cavfak01`, `cc#1`, `cc#11`-`cc#16`, `cc#1718`, `cc#1a`, `cc#20`-`cc#29`, `cc#31`-`cc#38`, `cc#40`-`cc#42`, `cc#42b`, `cc#43`, `cc#44`, `cc#44clw`, `cc#45`-`cc#49`, `cc#5`, `cc#50`-`cc#59`, `cc#5a`, `cc#5b`, `cc#6`, `cc#65`, `cc#66`, `cc#7`, `cc#72`-`cc#79`, `cc#8`, `cc#80`, `cc#81`, `cc#83`, `cc#84`, `cc#86`, `cc#88`, `cc#9`, `cc#90`, `cc#9192`, `cc#93`-`cc#97`, `cc#comb`, `cc#gold1`-`cc#gold5`, `ct_wtpzl`, `ctblock1`, `ctblock2`, `cthal73a`, `cthall02`-`cthall10`, `ctledg01`-`ctledg03`, `ctledge1`-`ctledge3`, `ctledgf1`, `ctledgf2`, `ctring01`, `ctroof01`, `ctroof02`, `ctroom02`-`ctroom09`, `ctscrd01`, `ctsupp03` | in the overhaul, [rooms](#rooms) |
| `docks` | `gangway`, `ncdockb1`, `pebridge` | in the overhaul, [joinery](#joinery) |
| `dwarven_halls` | `dr_expad`, `dr_hall1`, `dr_int00`-`dr_int15`, `dr_int17`-`dr_int21`, `dr_step2` | in the overhaul, [rooms](#rooms) |
| `dwarven_works` | `dr_cart`, `dr_catw1`, `dr_chn01`, `dr_exgr1`, `dr_exma`, `dr_flr1`, `dr_flr3`-`dr_flr5`, `dr_load1`-`dr_load3`, `dr_mask2`, `dr_rail1`, `dr_rail2`, `dr_sign`, `dr_sign2`, `dr_sign3`, `dr_trak1`-`dr_trak3` | in the overhaul, [plated machines](#plated-machines) |
| `erasmo_machine` | `rganimerasmoseat`, `rganimerasmowheel` | The one-wheeled machine Erasmo rides: brass shell with steel panels, windows, gauges, red cables and a leather back ([README](../../assets/redguard/visual_overhaul/erasmo_machine/README.md)) |
| `goblin_bridge` | `cv_brdg1`, `cv_brdg2` | in the overhaul, [joinery](#joinery) |
| `goblin_engine` | `cv_gear1`, `cv_hook1`-`cv_hook3` | in the overhaul, [plated machines](#plated-machines) |
| `goblin_gates` | `cv_dor01`-`cv_dor04`, `cv_dor06`, `cv_pass`, `cv_spdr1`, `cv_spdr2` | in the overhaul, [plated machines](#plated-machines) |
| `goblin_huts` | `cv_a1`, `cv_a21`-`cv_a24`, `cv_b1`, `cv_b21`-`cv_b23`, `cv_c1`, `cv_c21`-`cv_c23`, `cv_debr1`, `cv_hous1`-`cv_hous5`, `cv_house`, `cv_pilr1`-`cv_pilr3`, `cv_post1`, `cv_post2`, `cv_roof`, `cv_stand` | in the overhaul, [joinery](#joinery) |
| `observatory_engines` | `newob_37`, `ob_angle`, `ob_eng00`-`ob_eng08`, `ob_eng10`-`ob_eng13`, `ob_eng15`-`ob_eng20`, `ob_eng22`-`ob_eng27`, `ob_eng29`-`ob_eng36`, `ob_int00`-`ob_int04`, `ob_int06`, `ob_int07`, `ob_plt01`, `ob_plt02`, `ob_plt06`, `ob_plt3a`, `ob_plt4a`, `ob_run01`-`ob_run12`, `ob_tel00`-`ob_tel04`, `ob_win01` | in the overhaul, [plated machines](#plated-machines) |
| `observatory_goods` | `ob_ers00`-`ob_ers02`, `ob_ers06`-`ob_ers10` | in the overhaul, [plated machines](#plated-machines) |
| `pool_basins` | `plpool`, `plpool2` | in the overhaul, [set piece](#set-pieces) |
| `road_signs` | `alcsign`, `alcsign2`, `jailsign`, `rdpost`, `rdsign1a`, `rdsign1b`, `rdsign2b`, `rdsign2c` | in the overhaul, [joinery](#joinery) |
| `rubble` | `oq_rubbl` | in the overhaul, [carved pages](#carved-pages) |
| `water_puzzle` | `ct_pully`, `ct_wtpd1`, `ct_wtpd2`, `ctwblade`, `ctwtchan`, `ctwtdoor` | in the overhaul, [joinery](#joinery) |
| `goblin_caverns` | `crak0000`, `crak0023`, `crak0024`, `cv_000`, `cv_001`, `cv_012`, `cv_020`-`cv_022`, `cv_030`-`cv_032`, `cv_034`, `cv_040`-`cv_043`, `cv_050`-`cv_057`, `cv_lite6`, `cv_rock1`, `cv_spr1`, `cv_water`, `cv_watr2`, `root` | in the overhaul, [rooms](#rooms) |
| `goblin_wreck` | `cv_debr2`, `cv_debr3`, `cv_ship1`-`cv_ship6` | in the overhaul, [carved pages](#carved-pages) |
| `bone_chandelier` | `ncchand` | in the overhaul, [statue](#statues) |
| `ngasta_claws` | `ncbar01`, `nt_claw3`, `nt_claw4` | in the overhaul, [joinery](#joinery) |
| `ngasta_doors` | `ncdoor1`, `ncdoort1` | in the overhaul, [sculpted-pages](#sculpted-pages) |
| `ngasta_halls` | `ncbeams`, `ncnecr00`, `ncnecr01`, `ncrock`, `ncrock08`, `nctowr00` | in the overhaul, [rooms](#rooms) |
| `ropes` | `bt_rop1`-`bt_rop4`, `hbline01`, `hi_line1`, `mkrope1`, `rope_chainlnk_24`, `rope_chainlnk_29`, `rope_chainlnk_30`, `rope_chainlnk_32`, `rope_chainlnk_38`, `rope_chainlnk_42`, `rope_ropelink_120`, `rope_ropelink_28`, `rope_ropelink_32`, `rope_ropelink_36`, `rope_ropelink_40`, `rope_ropelink_42`, `rope_ropelink_45`, `rope_ropelink_46`, `rope_ropelink_51`, `rope_ropelink_56`, `rope_ropelink_60`, `rope_ropelink_80`, `rope_ropelink_96`, `ts_ropeh`, `ts_rp` | in the overhaul, [joinery](#joinery) |
| `shops` | `bk_jffr`, `bk_rail1`, `bk_rail2`, `boatint`, `boatint2`, `cg_shop`, `gr_shop`, `ht_001`, `ht_002`, `jfrbook`, `rr_rollo`, `sd_den`, `ss_room`, `ss_shop`, `vr_house` | in the overhaul, [houses](#houses) |
| `tavern_rooms` | `inndoor`, `innwalls`, `tavint`, `tv_flogs`, `tv_hood` | in the overhaul, [houses](#houses) |
| `mages_halls` | `mg_dor1`, `mg_dor1a`, `mg_dor1b`, `mg_dor1c`, `mg_dor2`, `mg_int00`, `mg_rail1`, `mg_rail2` | in the overhaul, [houses](#houses) |
| `temple_halls` | `altar`, `altarlid`, `t_bench`, `t_tier`, `tempint` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `throne_hall` | `pibrthrn`, `picata00`-`picata06`, `picatarm`, `pienthrn`, `piktthrn`, `pithcol0`, `pithplt0`, `pithroom`, `pithrpit`, `pithrtop` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `jail` | `jail_000`-`jail_005`, `jail_007`, `jail_009`-`jail_018`, `jail_les`, `jail_lsb`, `jail_lst`, `jail_lsw`, `jail_lwt`, `jail_res`, `jail_rft`, `jail_rsb`, `jail_rst`, `jail_rsw`, `jail_rwt`, `jaillite`, `jailp1` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `palace_armory` | `ar_forge`, `ar_rack`, `piarmory`, `pifrshft`, `piswgarm` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `palace_entrance` | `pientbas`, `pikgchbr` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `palace_rooms` | `piblrmlw`, `piblrmtp`, `pibrmfrp`, `pirm01it`, `pirm01xt`, `pirm02xt`, `pirm03it`, `pirm03xt`, `pirm04it`, `pirm04xt` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `yard_pieces` | `2x4`, `bt_board`, `bt_ring`, `campfire`, `cg_box`, `gr_bin1`, `gr_bin4`, `perch`, `pewell00`, `pirafter`, `pirlpost`, `pirlpst2`, `piswamsp`, `plchnrpe` | in the overhaul, [sculpted pages](#sculpted-pages) |
| `oddments` | `beama001`, `dr_wa01`, `dr_wa02`, `efcta001`, `lasra001`, `nclake01`, `railing`, `rgitem80`, `rgitem81` | in the overhaul, [set piece](#set-pieces) |
| `vile_isle` | `vr_isl00` | in the overhaul, [ground model](#ground-models) |
| `creatures` | `sealow` (gull), `bat`, `prrta001` (parrot), `dolphin`, `sharkfin`, `tenta001` (swamp tentacle), `snaka01` (cobra), `megafish` | in the overhaul, [creatures](#creatures) |
| `ngasta` | `ncstatue`, `ncsthead` (the crouching giant and its turning head) | in the overhaul, [cage sculpting](#cage-sculpting), its relief read from the painted light |
| `hunding` | `hunding` (statue with its chamber) | in the overhaul, by [cage sculpting](#cage-sculpting); its piece of the approach wall is refined |
| `land` | every ground texture of `Redguard.esm`, 27 pages | in the overhaul, [land](#land) |
| `ground_models` | `cave`, `cavfak` (catacomb pit), `dr_ext1` (dwarven hill), `dr_ext2a`-`d` (ruin cliffs), `waterfal` (mill and fall), `waterpat`, `rock1`-`5`, `cv_shelf` and `cv_ledge` ([shelves of ours](tes4_export_redguard.md#shelves), in the hideout's cavern rock) | in the overhaul, [ground models](#ground-models) |

## <a id="refining"></a>Refining: the source's own triangles, split and rounded

**Code:** `refine.py`, `skins.py`, `parts.py`, `remodel.py`, `ao_blender.py`.

Like cage sculpting, a refined model starts from the source mesh, so its outline is the source's. It differs in the
skin: the source UVs are kept and the skins tile. One baked 4096 atlas over a 1,700-unit boat holds about 1.5 texels per
unit, which is soft underfoot on a deck; a redrawn 128-pixel source page at 1024 holds about 5.

1. **Form.** `Shell.rounded` splits the source triangles and bulges them into the curve their neighbors suggest; edges
   sharper than the crease angle stay. Shared edges split alike, so nothing cracks.
   <a id="open-edges"></a>Open edges (`Shell.open_edges`) never move, by wear (`softened`) or relief: another model often
   butts against them. `softened` once wore them as corners, and the two Hunding wall pieces each drew back up to 12
   units from their shared line; the sea showed through (2026-12-22). A part that only touched a flat source face needs
   the reverse, an overlap: the bridge rope's ends run 7.5 units into the round binding (`TUCK`).
2. <a id="redrawn-textures"></a>**Redrawn textures.** Every page is made again at 8x in [scanned materials](#scanned-materials), keeping
   the source's colors and what it draws. The boats draw their pages' shapes from places ([ship timber](#ship-timber)); the first
   way, tracing each material's outline from the source's pixels and filling it with generated grain, left ragged edges and
   looked painted (retired 2026-12-26).
3. **Laid parts.** `Shell.locate` inverts the UV mapping, so window bars, scrolls, frames and hinges stand as geometry
   exactly where the page paints them. `Shell.border` gives the line where two pages meet (rails, wales) and
   `Shell.contour` a line at any texture value (the skiff's waterline and hoops).
4. **Occlusion** is baked by Blender into vertex colors, because tiling skins cannot hold it.

<a id="worn-texture"></a>**Moved points take their texture along** (`Shell.painted_as`, 2026-12-26). `softened` wears a
sharp edge by pulling its points toward their neighbors, and some of that pull runs *along* the faces. The corners
used to keep their old UV, so the drawing slid with the points and carved panels bent along every worn edge (up to 11 of
the 246 units a porch column's page covers, `mkblg3a`; the broken diamonds the user saw there were
[the lowered foot](tes4_export_redguard.md#footing-texture)). Each corner's UV now follows its own face's map by the distance
its point moved in the face's plane, averaged by area over the corners that share the UV; seams stay seams. Every
source quad there is mapped flat to 0.0 texels, so any bend in a remodel is ours.

## <a id="foliage"></a>Foliage: every source leaf regrown on its own outline

**Code:** `foliage.py`, `palms/build.py`, `plants/build.py`.

A source leaf is two to ten flat triangles per side, and each side has its own page. `read_leaf` turns the outline into a
left edge, a right edge and a midrib from base to tip, and `leaf_rows` fills them with a smooth folded leaf.
`frond_rows` runs leaflets from the midrib to the same edges instead. The two sides sit 0.6 units apart: when they
coincided, the occlusion bake darkened both, and they would flicker against each other in game.

Leaf skins use soft lighting (`Look.through`): the diffuse map again in texture slot 2 and `lighting_effect_1` 3.0, copied
from vanilla `reachfern01.nif`. Without it, leaves between the player and the sun rendered nearly black.

## <a id="cage-sculpting"></a>Cage sculpting: the source mesh is the base form

**Code:** `cage_sculpt.py`, `surface_nets.py`, `bake_blender.py`, `hunding/sculpt/`.

A remodel must keep the source's silhouette, so the source model can stand in as its distant LOD and nothing about the
design is invented. The first Hunding model was built from primitives and drifted from the source everywhere
(helmet, robe, goblin, chamber). Cage sculpting starts from the source mesh instead:

1. **Form.** The converted NIF's triangles, capped where they are open, become a signed distance field (`Cage`).
   Blurring that field rounds the boxes into limbs and cloth; each region has its own radius.
2. **Detail.** Redguard's sculpting is in its textures, and their UVs are planar projections (fit error 0.00 on the
   cuirass, greaves, goblin and shield). So a feature traced on the texture has an exact world position. Plates
   are traced as groove lines (`relief.py`); faces, fingers and trims are blended strokes (`Clay`).
3. **Game mesh.** The field is meshed twice (`surface_nets.py`). The coarse mesh is reduced and cut into charts that each
   face one way, projected flat, and any chart that covers itself is split (overlaps bake as dark flecks). The fine mesh
   bakes the normal, color and gloss maps onto it.
4. **Chamber.** A room inside a model is a cage of its own, sculpted from outside it (`room.py`). The figure's skin is
   kept at least 9 units thick around it; without that the robe's folds cut 4 units into the chamber.

Measured on Hunding: 537 source triangles became 72,010; silhouettes overlap the source by 95.0-98.5% over five views.

## <a id="statues"></a>Statues: cage sculpting for small figures

**Code:** `statue.py`, `cage_sculpt.py`, `bake_blender.py`, `dwarf_statue/`, `swamp_sculptures/`, `arkay/`, `ironwork/`, `skeleton/`, `braziers/`, `dark_pillars/`.

`statue.py` runs [cage sculpting](#cage-sculpting) for any figure: a `Statue` names its strokes, its materials and its
mesh and texture sizes, and the family's `build.py` calls `statue.run`. Strokes use the source's own units through a
`Brush`; the clay itself is sampled five times larger, so the brush blends, ray lengths and noise sizes that were tuned
on the 2,600-unit Hunding statue suit a 390-unit one unchanged. `engrave` cuts the lines a texture paints between plates
and `boss` raises its round studs. `inside` gives the depth inside a flat outline, for reliefs traced from a page.

Settings that decide whether a bake succeeds:

- The bake looks for the sculpt within 22 clay units of the game mesh, so a thick model with few triangles gets holes where
  the two lie further apart. Sculpt it smaller (`size`) or give it more triangles.
- Work far from the source's surface, such as a clapper inside a bell, needs a larger `reach`, or its tiles are skipped.
- Relief on thin parts must fade with their thickness (`Brush.depth`), or tips break into crumbs.
- A sheet thinner than a few clay units (a blade, a cloak's edge) vanishes in the sculpt. Build it as a solid of joined parts and give it to
  `Statue.fittings`, which adds a joinery `Family` to the same model (King Thassad's sword, the dragon head's shield).

## <a id="inlays"></a>Inlays: painted tracery cut out as real metal

**Code:** `inlay.py`, `airship/`.

The airship's pages paint gold scrollwork over red enamel and dark wood. `tracery` sorts the source pixels by color,
drops specks and smooths the metal's outline into one field; `inlaid` cuts the source's faces along that field's zero
line, raises the metal and sinks the round ports, and `inlaid_page` paints the texture from the same field, so relief
and color cannot drift apart. The cut starts from a fine split and the [thinning](#polygon-count) takes the flat parts
back out before the shading is baked. A skin whose `Look` has a `mirror` strength reflects Skyrim's bronze cube map, masked by its gloss.

## <a id="choosing"></a>Choosing it, and the packs users download

**Code:** `tes4_export/redguard_overhaul.py`, `core/gui/redguard.py`, `pack.py`, `core/release_assets.py` (`pinned_pack`).

Users never build the remodels: that takes Blender and an already converted Redguard. The window asks for Vanilla or
Redguard Remastered (`redguardModels` in `conversion_config.json`; `--redguard-models` for one run), and Redguard's Meshes
step then does the work:

- **Overhaul:** downloads the [four packs](#parts) and the [patch](#patch), each from the release its pin in `tes4_export/` names, into
  `redguard_overhaul/`, checks each SHA-256, and unpacks them into `output/Redguard Visual Overhaul`. Each model goes to every
  folder this export holds it in ([paths](#paths)). When a pack cannot be had, the step fails and stays owed, rather
  than passing Redguard's own models off as the overhaul. Choosing the overhaul is the consent to download, so the
  navmesh cache's download setting does not apply; `TESCONV_NO_CACHE_DOWNLOAD` does.
- **Vanilla:** removes the files a pack put there, by the list the unpack recorded. Files put there by hand stay.
- **No answer yet:** touches nothing, so a command-line build keeps a locally built overhaul.

[Grass](tes4_export_redguard.md#grass-in-the-overhaul) is a family of the overhaul (`grass/`); Vanilla shows none.

<a id="parts"></a>**Four packs** (`PARTS`: `redguard_overhaul_a.zip` to `_d.zip`). GitHub takes no release file of 2 GiB or
more, and on 2026-12-25 the overhaul in one zip would have been about 3 GiB. A file's part is the CRC-32 of its family's
folder modulo four (`part_of`), so a family stays in one part.
A texture held once for several paths may lie in another part than the path that repeats it. `record_pack` refuses a pack at
the limit; raising the number of parts moves families, so everyone then downloads all of them again.

<a id="patch"></a>**Later changes go in a patch** (`PATCH`: `redguard_overhaul_patch.zip`). The four parts (3.3 GB) stay as
released on 2026-12-29, so a user who has them downloads only the patch. Its first changes are the full-height door of
Clavicus Vile's realm, the observatory's spikes and the goblin gate's ropes, about 0.1 MB together. The patch always
holds every difference from the parts, never from the last patch, so one is enough whichever version a user comes from.

- `pack.py` compares each built file with the parts by size and CRC-32 and zips what differs. A path that repeats a changed
  texture goes in too, since its member would now give the new picture. `removed.json` names the parts' files that are gone.
- The unpack reads the packs in order, the patch last, and its files win over the parts' files and their `repeats.json`.
- `pack.py --whole` makes the parts anew and empties the patch. Everyone then downloads all of it again, so it is for a
  patch grown near the size of a part.

After a family changes, build it, run `python assets/redguard/visual_overhaul/pack.py`, and commit the patch's pin with the
sources. Pushing that commit to master uploads the patch ([pack releases](core_gui.md#pack-releases)).

The first from-scratch models (`Harbor Boats.blend`, `Redguard Palms.blend`, `Hunding Statue.blend`, 77 MB) are ignored by
git: no build reads them.

## <a id="building"></a>Building

From the repository root (Blender 4.5 is found in `references/blender-4.5.17-windows-x64`, or pass `--blender`):

```powershell
python assets/redguard/visual_overhaul/<family>/build.py        # palms, boats, plants, bridge, harbor_wall, hunding, temple, observatory, lighthouse, fountains, barren_trees, town, quarter
python assets/redguard/visual_overhaul/land/build.py             # after an export; then ground_models, which reads the same land
python assets/redguard/visual_overhaul/boats/build.py --models boat4up --meshes-only
python assets/redguard/visual_overhaul/review.py boat4up palmtr01 --out temp/review   # source above, remodel below
python assets/redguard/visual_overhaul/review.py boat4up --only-new --focus 0,760,170,420 --views 215:10
```

`review.py` reads the shipped NIF and textures, not the build's memory, and prints how much of the outline is shared.
Boats score 86-93%, the wall and the statue 95-98%, the bridge parts 74-96%. Palms (51-66%) and plants (63-86%) score lower because
feathered and curved leaves cover the flat facets only in part.

Install with `python -m tools.release.vortex_install "Redguard Visual Overhaul"`; it loads after the Redguard conversion.
`ROLES` in `core/gui/install_mods.py` names it.

## <a id="skyrim-swaps"></a>Skyrim's own meshes in place of a remodel

**Code:** `tes4_export/redguard_swaps.py`, `redguard_swaps.json`, `redguard_emblem.py`, `asset_convert/nif/render_shapes.py`.

Where Skyrim has the same thing in the same look and size, its mesh stands in: skull, wagon wheels, cauldrons, urn, rolled carpet,
sacks, cell door, torches, shovel, key, soul gem, mace, coin bag, six of the eight gravestones and four pieces of silver
([the user's choices](../plans/redguard_remodel_priorities.md#more-swaps)).

- **Nothing of Skyrim's is in the pack.** Its files may not be passed on, so the Meshes step makes each swap from the player's own
  game after unpacking (39 files, 2 s) and lists them in the pack's record; `pack.py` leaves out what `is_swap` names.
- **A static** keeps the converted collision; Skyrim's shapes are turned, scaled and set on the old model's foot, top or middle.
- **An item** is Skyrim's whole file with its own physics, at its own size, because a carried item can't be scaled.
- **Recolors** give the texture a new mean color, keep its light and dark and a share of its hues.
- **The emblem stone** `ncgrav05`: the marble's texture repeats over a few texels, so an engraving in it broke up. The front is a shape
  of its own, with a picture of the marble as the stone shows it and Redguard's emblem in color and relief.
- **Cauldrons** keep Redguard's own liquid, raised to the new pot's neck.
- **The bowl and the plate are smaller than Skyrim's.** At Skyrim's size (36 and 40 units across, Redguard's are 16 and 26) the bowl ran
  into a chest and the plates into the shelf above. They are made as statics are: Skyrim's shapes scaled into the item's own converted file,
  whose physics has Redguard's size.
- **A copied shape needs its own data block.** The emblem's front once shared the stone's `NiTriShapeData`: the stone lost its other faces,
  and with that file in the build the game never finished loading the Necromancer's Isle (12-23); with separate blocks it loads
  (each seen once; the item archive was also rebuilt between the two).

## <a id="creatures"></a>Creatures: small animals that move by themselves

**Code:** `creatures/` (`forms.py`, `coats.py`, `flyers.py`, `swimmers.py`, `cobra.py`), `asset_convert/nif/rigged.py`,
`tes4_export/redguard_bodies.py`.

Gulls, bats, dolphins, sharks, swamp tentacles, the parrot and the cobra are scenery: a script carries each along its
path as one still model. They stay scripted props, so no path or script changes, and get a new model with a motion of
its own.

- **Form.** Lofted bodies, foils and feathers laid along the source's own outline, sizes and colors measured from it. The
  source shark is only a fin; the rest of the shark hangs below the water line from it.
- **Motion.** The model is a skin over a few bones, and one loop starts when it loads: Skyrim's shared self-playing graph
  (`GenericBehaviors\Autoplay.hkx`) plays the sequences `AutoPlay` and `AutoLoop`. Where Redguard's model has frames
  (gull, bat, parrot, tentacle, cobra) the bones follow them at its 12.14 frames a second; the dolphin and shark, still in
  Redguard, beat their tails.
- **The converted collision is kept,** as in every remodel (`rig_geometry` compares its shape data).

**Made from Skyrim's animals.** These are made by the Meshes step from the player's own game, like the
[swaps](#skyrim-swaps), and are never in the pack:

| Redguard | Skyrim's | Changes |
|---|---|---|
| `cv_ffly`, `cv_ffly2` | firefly | its wings beat |
| `cv_fish` (cavern river) | slaughterfish | mouth shut, snout drawn in, no teeth, six times the size, brown; its tail sways. It never attacks: it is scenery on a script's path |
| bull (an actor) | highland cow | short coat, no udder, short horns pointing up, gray-brown |
| Clavicus Vile (an actor) | the Breton child he stands on | two tall horns |

The bull and Vile are actors in every choice of models, so their meshes go into `Redguard.esm`'s own output
([wear](tes4_export_redguard.md#dead-creatures)).

### <a id="future-pass"></a>Saved for a separate pass

The user's decision of 2026-12-23: **schools of small fish** in the sea and rivers are left for a later pass of their own. The
rocks and plants that were left with them are the [scenery](#scenery) of 2026-12-26.

### <a id="ensign"></a>The Imperial ensign flies

**Code:** `imperial_banners/build.py`

Redguard's `flaga01` has 41 frames: the flag at rest, drooping, then flying, whose loop is frames 19 to 30. The converted model
keeps only the first. The seal is Skyrim's, traced from its Imperial ship sail (`pages.traced`), and whole: Redguard's page cuts
it off at the lower edge. The remodel has a bone for each of the source's nine columns of points, moved and turned as those twelve
frames move the column at Redguard's rate, and plays them by itself.

**The edge at the pole never moves**, as in the source, whose first column stays within 0.1 units over the loop. Until 2026-12-27
the bones were a chain that turned from the first link on, so that link tilted the whole edge about its middle and the cloth slid up
and down its pole. The eight poles stand 1 to 7 units behind the source's first column and are about 3 thick there, which left a gap:
the cloth now begins inside the shaft (`HELD`).

### <a id="performers"></a>The boatman, the sea serpents and three props

**Code:** `creatures/boatman.py`, `creatures/serpents.py`, `played.py`, `oddments/build.py`, `ropes/build.py`,
`tes4_export/redguard_performers.py`, `tes4_export/redguard_groups.py`.

These props play the clips their scripts ask for (tes4_export_redguard.md#animation-groups), so their models carry
Redguard's frames as sequences (`rigged.Motion`), one per clip, instead of one loop.

- **Reading a pose.** Redguard's frames move points, but every point belongs to a rigid piece: of `BMANA001`'s 142 points
  134 fall into ten pieces that keep their shape within 1.5 units over all 69 frames, and `SERPA001` is a head, a jaw and
  seven rings. `played.fitted` finds the turn and shift that carries a piece from the rest pose to each frame.
- **The serpent** is a neck of seven links with a head and a jaw. Each link turns as the line between the source's rings
  does. The dead one (`X_SERPNT`) is still; its script drifts it.
- **The boatman** is half a skeleton holding an oar 540 units long, 1.65 times the size of a man. Skyrim's raised skeleton
  (`skeletonnecroskin.nif`) is just such an upper half. Its spine and head turn as the source's pieces do; its arms are
  a little longer than the source's, so each is bent (shoulder, elbow, wrist) to bring its palm to where the source's hand
  is, the elbow on the source's side. The oar hangs on the right hand, and the left hand's goal moves by what the right hand
  missed, so both stay on it while he rows. The fingers are closed round it once, in the bind pose.
- **The beam, the laser and the rope** (`beama001`, `lasra001`, `ts_rp`) only stretch, so their bones are shifted and never
  turned (`played.pulled`). The lighthouse's beam opens sideways from 24 to 62 units, each point by its share of the way
  out; the laser's two ends run down and up again while each spark follows the three source corners it lies between; the
  rope is laid at its full 210 units and drawn up to the 26 it hangs at, so its lay is right when it is down.
- **What ships.** The pack holds the oar and the empty bones; `write_performers` hangs the player's own skeleton on them at
  the Meshes step (its shapes are named `Skyrim:...`, and `pack.py` leaves them out) and writes each prop's behavior graph
  beside it, named by its folder: `BMANA001` stands in two scenes.

### <a id="worn"></a>What people wear

**Code:** `asset_convert/character/worn.py`

A worn mesh is modeled where Skyrim's body meshes hang (arms half lowered, the ground at 0) and hung on the bones by name.
`resting` reads each bone's place and axes from the player's own body meshes; the file holds only those numbers and our
geometry. Skyrim measures its body meshes from the head's bone, 120.34 above the ground, and so does the file. Every
partition needs a body part: a worn mesh with a plain `NiSkinInstance` is never drawn.

### <a id="wardrobe"></a>The islanders' clothes

**Code:** `wardrobe/figure.py`

Clothes are sculpted twice, over Skyrim's thin man and over her thin woman (`Garment.cut_for`), from the same strokes, which measure
from whichever body is being cut on. A man's waistband is drawn 3 units higher on a woman (`risen`). Only the heavy end of the weight
slider is bent from the thin sculpt (`fitted`), as the game blends the two point by point. Necklaces and bracelets are sculpted twice too
(one chain made for both sat on a woman's breast as it hangs on a man's); headgear is sculpted once.

### <a id="fitted-cloth"></a>How clothes fit

Every garment ships as `<name>_m_0`, `_m_1`, `_f_0`, `_f_1` (his and hers at both ends of the weight slider) and `_gnd`.
The thin ones are the sculpts, the heavy ones are bent from them (`figure.fitted`):

- **Arms, shoulders and trouser legs** move with the nearest skin.
- **The trunk and whatever hangs from it** move by the difference of the two bodies' girths: a tape drawn tight round the
  trunk and legs at every height (`figure.girth`), never narrowing faster than `CLING` below the chest. The nearest-skin rule
  added a woman's hips to a skirt and pinched its waist, so it stood out like a bell.
- Under the arms cloth lies flat against a wall (`cuts.side_wall`) instead of being cut away there: a cut tore the vests' sides.
- The trunk's cloth moves at least as far as the skin right under it: a thigh or a breast grows more than the tape does.
- **No correction follows the sculpt on the same sex.** Four were tried and each mangled sound models: lifting cloth where skin came
  through (`cleared`) copied pushes from points that face the other way and took the heavy woman's tunic from 2.8 units off the
  breast to 1.3 (150 square units of skin showing, 1.5 without it); a lift to a wanted room moved points by up to 6.4 units and
  crushed or stretched 1 to 6 percent of all edges; and the last, which held every layer to a least and a most distance (`layers.kept`), moved
  women's waistbands by up to 2.5 units and sleeves by 1.6, which made wavy waists, a thorn on the elbow of the guard's mail and torn cuffs. Room belongs in the sculpt, where the surface is made anew.

The two weights of one mesh have the same points, triangles and bone shares in the same order: the game blends them point by
point, and files made separately tore into patches on everyone but the thinnest and the heaviest.

The dyes are taken from the source's palettes, then graded (`worn_down`): 17 of Skyrim's own clothes have a median brightness
of 52 and saturation of 37 percent, ours came out of the paint at 99 and 54 and looked like a cartoon beside them.

A skirt lies on the hips where they are widest and falls from there (`cuts.hung`). A fixed oval 14.2 wide at the hip, the first
try, flared by 4 units over a man's 10.7 and looked unnatural on every tunic. Skyrim's man has his hips in the underwear shape,
not in the body's own: a girth measured without it is nonsense between 68 and 80 units up.

### <a id="clothes-layers"></a>Clothes over clothes

**Code:** `wardrobe/layers.py`, `wardrobe/check.py`

Any top can be worn with any trousers, boots and gloves, so where two garments meet each has its layer (`layer_of`) and keeps to it on
all four bodies. `check.py` measures it: the outermost cloth of both about the trunk, the leg or the arm, by height and direction.

The room is made in the sculpt, in units off the skin:

| Where | Inside | Outside |
|---|---|---|
| Waist | tucked tops .25, trousers .85, their sashes up to 2.6 | `cuts.over_hips`: what hangs over them, at least `HIPS` (2.9) |
| Forearm | close sleeves .8, mail 1.35 | gloves from 1.3, their cuffs to 2.3; wide sleeves over those (`over_gloves`, `GLOVED` 2.9) |
| Calf | close trousers .95 | boots from 1.2; breeches that blouse over those about 2.1 (`BLOUSED`) |

**Cut rules that hold for every garment:**

- Cloth edges are rounded over `tailor.RIM` (`cornered`). With a razor-sharp edge the game mesh gave parts of the front the shade of
  the rim's underside: hems and necklines looked torn in dark teeth, though the edge itself was right to a tenth of a unit.
- Men's clothes lie at least `BROAD` (1.15) off the skin above the waist, women's `LEAST` (.6): a man's back and shoulders grow with his
  weight, and at .6 the skin came through beside the armpits of every sleeveless top.
- A woman's armhole begins at the shoulder joint (`SEAT`). Farther out it left a step above the round cut of the armpit.
- A robe's sleeves are its own cloth, colored from the seam down (`robes.sleeved`), as the jerkin's cuffs are the end of its sleeves.
  Laid on as pieces of their own they left ledges, scraps and gaps with skin in them.
- A lining (`hollow`) is made only where nothing else fills the inside (`LINED`). Full linings in a robe worn over a robe took so many
  of its triangles that the reduction tore the front.
- A scarf round the neck is `cuts.wound`: two rolls about the neck, blended over .04 units, as a wider blend mixed the two cloths' paint.
- Piping along a lapel is measured along the cloth (`cuts.over_cloth`), or it grows wide where the breast slopes.
- Trousers crease at the crotch by one rule (`cuts.trouser_pits`), which fades out upward. Four copies cut it off at one height and drew
  a line across the hips.
- `Garment.bare` is a range of heights whose skin is always shown, for ankles over low shoes and knees under torn hems. A triangle
  counts when any of it reaches into the range.
- The child's clothes grow and shrink with the skin right under them alone; the girth rule made the vest bulge.
- One garment's cloths keep a hard border (`parts_told`): blended, the two paints met in specks of color.
- What hangs with no legs of its own follows a heavier body by its girth alone below the hips (`fitted`). With the thigh's own growth
  added, a skirt bulged at the thigh and drew in under it.
- A vest or shawl over a lined shirt is `LINED` too: its own solid core filled the shirt's hollow, and the V of the folded shirt showed
  an unpainted wall. A sash, panel or robe laid on other cloth is `thick` enough to reach into it, or a dark gap shows along its edge.
- Boots stand `ease` 1.0 off the calf and end at 33 where breeches blouse over them; the thigh boots are cut by a `wall` in the middle.
- Bare skin (`build.bare_skin`) counts a triangle covered only when its middle is too, and keeps one that reaches into an opening.

What is a sleeve and what is the hip is told by one function (`cuts.upper_arm`), whose border leaves the trunk as the arm does. A plain
border 13 units out gave a man's hips a sleeve's fullness and cut a notch into the guard's mail there. Cloth laid over cloth presses it down (`tailor.press`), but never nearer the skin than
`PRESSED_TO`: pressed thinner than the mesh holds, a shirt tore open beside every strap, scarf and belt.

### <a id="folded-clothes"></a>Clothes on the ground

Skyrim's ground models of clothes lie front up, 5 to 15 units thick and about 45 long, sleeves drawn in, a robe's skirt folded
under at the hip (`monkrobesgnd`, `mdcuirassgnd`, `minerclothesgo`). `wardrobe/folded.py` does that to ours: it presses the
depth, turns the arms in, and lays the length in layers with a real bend, the triangles cut along the bends. A collar or hood above the shoulders (`SHOULDERS`) is not counted in the length. Every two units
of the length are pressed to the same thickness (5.6 for tops, 3.6 for trousers; past half of it cloth is squeezed ever closer, never cut flat, or the layers of a robe cross): with one share of the depth for the whole
garment the bend was as wide as the chest, and the thinner cloth below it gaped like a bent tube. Armor (`stiff`) and jewelry
are only laid down, not folded, and keep their shape from front to back. Boots, hats and the like stand as they are. The mesh is drawn from both sides, for the back's inside to show through an open vest. The Meshes
step gives it a convex body of its own shape, with the weight and material of the Skyrim item it stands in for. That item has
to fall itself: `RedguardOutfit_GO` and nine of Skyrim's ten circlets are in the static layer and hang where they are put.

### <a id="sheets-that-touch"></a>Sheets that touch

Two layers of cloth closer together than one cell of the mesher's grid used to share that cell's vertex, so the edge
between them had four faces. Blender's reducer cannot collapse such an edge: the coarse mesh of Cyrus's vest and shirt
had 1,877 of them, came out at 29,373 triangles instead of 9,000, and everything between was reduced so hard that the
bake missed it (black patches on the back and sleeves). `surface_nets.parted` takes the sheets apart: of the four faces,
the two around the same grid corner inside belong together. Two things help it: all cloth is at least `tailor.STOUT` (.9) thick, in
the coarse mesh and in the baked detail alike (detail thinner than the mesh left slits and dark dashes at hems), and the relaxing afterwards moves each sheet by itself.

### <a id="skeleton-clothes"></a>The skeletons' clothes

**Code:** `tes4_export/redguard_skeleton.py`

Redguard's skeleton fighters wear a crimson tabard over a mail collar, leather straps and brown boots. Skyrim's armored
skeletons (`EncSkeletonNecroSC01Melee1H`) are the upper half of a body, but the Stormcloak one wears a torn tabard with
crossed straps that is fitted to the same bones, so it goes over the whole skeleton (`02D2D4`) as a worn mesh on slot 32;
the skeleton's own skin lies on the head's slot and stays. The tabard's blue is dyed by how much bluer than red a texel
is, which leaves its leather and hide alone. The boots are a merchant's: each point moves from where a man's leg bones
stand to where the skeleton's do, by its own weights. `NPC L Foot` is spelled `[LLft ]` on the skeleton, so bones are
matched by the name before the bracket. The tabard's vertex colors are soot (0.047 all over), which made it black in game; they
are switched off. These files offset their shapes by a node transform that the skin's overall
transform takes back; `drawn` folds it into the bones' bindings, or a shape moved to another file hangs in the wrong place.

### <a id="worn-skin"></a>The skin beside the clothes

**Code:** `asset_convert/character/worn_skin.py`, `tes4_export/redguard_wardrobe.py`, `wardrobe/build.py` (`bare_skin`)

An item that claims the torso hides the whole torso, so an open collar would show nothing under it. Skyrim's own clothes
carry the skin they show; ours may not, as it is Bethesda's. `skin.json` beside the worn meshes lists, per garment and
sex, the numbers of the body's triangles whose points no cloth covers at either end of the weight slider: a point is covered
when the garment's surface lies within 5 units of it, ahead along its normal, or up to `SUNK` under it (that skin is hidden, so
the cloth shows). Strands and spots of fewer than `OPENING` triangles are the fit's doing and left out, and the skin of a real
opening goes on `TUCK` units under the cloth's edge. The numbers follow `body_slots.slot_shapes`, the body cut at the waist,
which is the same on every computer. The Meshes step copies those triangles from the player's own game into each mesh,
named `Skyrim:...` so that `pack.py` leaves them out, each in its own part of the body: gauntlets still hide the
forearms' and boots the calves'. Skyrim's bodies have no skin under their underwear, so where an open vest shows any of it, the whole
piece is copied. Skin is left out only where the outermost cloth lies under it (`sunk`): counting the lining tore every neckline.

### <a id="headgear-fit"></a>Headgear fits the head

**Code:** `wardrobe/guard.py`, `wardrobe/townsfolk.py`

The male head is 12.6 units wide, 17.5 deep, and its crown is 11.6 above the head bone. The guard's helmet (16.3 wide) clears it
by about 2 units. The turban is wound on an egg a little inside the skull and its rim blends into the skin (`beside`): until
2026-12-26 the rim followed the egg alone, stood 0.4 to 1.1 units off the sides and back at its closest and up to 3.3 at the nape, and
looked too large on Avik. Neither is made larger to clear hair or ears: `biped` hides those, as
Skyrim's own headgear does. The helmet takes 31, 41, 42 and 43 (its skirt covers the ears), the turban 31, 41 and 42 (the ears show below it).

### <a id="clothes-as-items"></a>Clothes as items

**Code:** `tes4_export/redguard_wardrobe.py`, `redguard_wardrobe.json`

Every garment is a CLOT record of its own in the overhaul's [plugin](#overhaul-plugin), worth what Skyrim asks for clothes
of its kind, so it can be taken, sold and worn with anything else. A pair of gloves is a left and a right item, each with
half its worth, cut by the same code as [other games' gauntlets](asset_convert_armor.md#split-gauntlets) (`_split_pair`). The import names the meshes `_0`/`_1` and `1stPerson...` as for any
clothing. A garment is cut only where Skyrim's body is (waist, wrists, neck, under the knee), so all of them go together.

Tops and gloves claim Skyrim's forearm slot for their armature (`Skyrim.CoverSlots`): a partition draws only where its own
armature claims it, and bare arms ended in a see-through ring above the hand.

An item with `armor` is an ARMO record. `slots` are TES4 biped flags; `biped` names Skyrim's own slots outright where TES4 has
none (a face wrap on 44, bracelets that leave the right hand alone, a hat). `worn_by` goes by script or by the start of one
(`GUARD`, `DEADGUARD`). Clavicus Vile is a child, whose body fits nobody else's clothes: his are no items (`made_for`),
cut to Skyrim's child and worn like his horns; without the overhaul the same files hold Skyrim's children's clothes.

The [ground model](#folded-clothes) is the garment itself, folded, and falls like Skyrim's `falls_like`. `pack.py` leaves out the
first-person copies, the gloves' halves, the skin and the falling bodies: each player's
conversion makes them (`redguard_wardrobe.as_packed`).

<a id="gloves-apart"></a>**A glove's ground model is its half of the pair's.** `folded.paired` lays the two either side of the
middle, so `write_halves_apart` cuts them there. Until 2026-12-26 the split shared with other games was used, which could not
tell our pieces' hands by their texture and rebuilt each glove from the worn mesh: in the inventory it was a twisted ribbon.

`wardrobe/build.py` writes clothes without skin. With the overhaul chosen, the Meshes step finishes them (`apply_models`); in a
developer's `output/Redguard Visual Overhaul` run `write_wardrobe(folder)` after every build, or arms and midriffs are missing in game.

### <a id="overhaul-plugin"></a>The overhaul's plugin

**Code:** `tes4_export/redguard_overhaul_plugin.py`, `tes5_import/redguard_overhaul_import.py`, `convert_pipeline._import_overhaul`

`Redguard.esm` alone dresses everybody in Skyrim's own outfits (`outfit`, `outfits` in `redguard_actors.json`) and holds no
clothes of ours. Until 2026-12-25 it held the garments too, with pieces cut out of Skyrim's outfits as their models: 70 items
that were neither Skyrim's nor Redguard's. They are now in `Redguard Visual Overhaul.esp`, in the overhaul's mod:

- the garments, and the recipes that improve the armored ones;
- each person of `worn_by`, with only the outfit changed;
- Gerrick's and Krisandra's chests, with the garments they sell (`overhaul` in the people table) added;
- `RGStartClothes`, the list of what Cyrus starts in (`TMRgStart.Clothes`), which is Skyrim's barkeeper's clothes without it;
- the island's [added scenery](#scenery), and a TREE for each palm.

The export writes those records and `_CHANGES.json` into a folder below Redguard's. The import copies the changed records
from the converted `Redguard.esm` byte for byte but for the one field, so it runs after every import of Redguard and after the
Meshes step puts the overhaul in place. Choosing Vanilla deletes the plugin with the mod's other files.

**Left and right gauntlets without the overhaul** are the body patch's setting for Skyrim's gauntlets (`splitSkyrimGauntlets`):
everything on a hand in `Redguard.esm` is Skyrim's own item, so whatever the patch does to those holds here.

### <a id="ngasta"></a>N'Gasta the Sload

**Code:** `sload/head.py`, `sload/body.py`, `sload/build.py`

No Skyrim race comes near a Sload, so N'Gasta is a creature of his own, on [his own bones](#ngasta-motion). His own model (`NGASA001`) gives the proportions and places; Bethesda's concept drawing (UESP,
"RG-concept-N'Gasta") says what its few pixels stand for: a furrowed, almost human face with puckered lips over rows of
teeth, whiskers, a crumpled ear of flushed skin (flesh, not a bag or a stud) behind each cap strap, a dark hide edged with yellow fur on the right shoulder with a
beast's long skull on it, and a fat ringed tail. The medallion is only in the game's model. The skin's realism is measured
against ESO's Sea Sload: drawn folds, leathery plates and pores in the sculpt, and mottled color.

- His model stands with straight arms, 102 units high. The sculpt carries it over to Skyrim's lowered arms: the head 1.22
  times larger about the shoulders, the gown to the ground, and slimmer at the hips so that hanging hands stay outside it.
- The game mesh is reduced from a smooth base (`Statue.base`, `coarse`), alike on both sides (`mirrored`), with the teeth and
  the skull as parts of their own: reduced from the full detail in one piece, both came out torn and lopsided.
- Fur is strips of drawn hairs with see-through tips, as Skyrim's fur trims are; sculpted tufts read as spikes.
- `Drawn` sculpts have no source model below them; the first stroke clears the clay (`bare`).

### <a id="gremlin"></a>The gremlin

**Code:** `gremlin/head.py`, `gremlin/body.py`, `gremlin/hands.py`, `gremlin/build.py`

What Jaganvir makes of Cyrus, on [the skeleton of his race](tes4_export_redguard.md#gremlin). The guide is his own model
(`GREMA001`), drawn with its textures on that skeleton: brown-orange skin, a short open crimson vest with a dark scalloped hem, a
pot belly with a navel, a big bare rump, thin legs, long splayed clawed feet, tiny arms, tall pointed ears, large pale eyes, a
sharp nose and bright yellow lower teeth. UESP adds the large feet and hands too small for a man's tools.

- He is sculpted at a person's height, where his resized bones stand; the race's height makes him 34 units high in the game.
- The vest is bound to the trunk's bones alone, so an arm that swings never pulls it along.
- What he sees of himself (`gremlin/hands.py`) is sculpted on a person's arm bones, for
  [first person](tes4_export_redguard.md#gremlin): three fingers and a thumb, the middle one on the bones of a person's middle
  and ring fingers. The claws are short: at 2.6 units they came out of the back of a closed fist.
- Lids are a shell round the eyeball with an almond cut out of it (`opening`); rolls laid over the eye read as sausages.

### <a id="ngasta-motion"></a>How N'Gasta moves

**Code:** `tes4_export/redguard_rig.py`, `sload/build.py`, `npc.py` (`RIG`), `TMRgSoup.S_PushCast`

He has a skeleton of his own and the motions of his own model (the user's request, 2026-12-24). Until then he hung on the
skeleton of Skyrim's people, whose animations do not fit him: his face lies 60 units ahead of a person's head bone, so that a
glance at the player, up to 75 degrees, swung the whole giant head aside; every pose that folds an elbow pulled his short arms
through the gown; and his spells left him standing still.

**The bones** (`BONES`) are where `NGASA001` itself bends. The model has no skeleton, only 100 frames of its points. Points that keep
their distances through all frames belong to one bone (`MOVED`, fitted to 0.1 to 1.2 units): the back, the head, each sleeve, each
hand and two joints of the tail. The hem never moves. A bone's turn in a frame is the rotation that best carries its points
there from the frame he stands in (`carried`). The model's sleeves turn 26 units farther out than the overhaul's slimmer arms, so
the source's body has arm bones of its own (`SLEEVES`), which turn as the overhaul's do (`ARMS`).

**The clips** are his animation groups: 0 idle, 20 walk, 102 cast, 121 death, and the gestures. Beaten, he throws back his
head and arms and holds that pose, laughing, until his script hides him (blocks 50 to 57); the steps of group 121 name frames
up to 107, and the last there is stands for those past it. The Creatures step builds
his behavior graph from them as from any creature's `.kf` files. His head turns 3 degrees at most against his body when he stands
or talks, 5 when he walks, 19 when he leans into a cast; nothing tracks the player with it. The model never travels, so the walk is
given the pace of Skyrim's people (`PACE`).

**His body in the physics** is one capsule round the trunk (`skeleton`), as Oblivion's ghosts have one, so he can be hit but has no
ragdoll: he dies by his own clip, and his script then dissolves him. Written as a Morrowind NIF, his skeleton was given
[synthetic ragdoll bodies](asset_convert_creature.md#morrowind-synthetic-ragdolls) on every bone his body's skin listed, the
weightless root and `NonAccum` among them. Those got capsules 0.6 units thick with next to no inertia, and on 2026-12-24 the
game hung as he was spawned (one thread for ever in Havok's union-find of linked bodies, `SkyrimSE.exe+0xbf7ed0` on 1.6.1170) or
crashed on the second. A skin's bone list must hold only bones that move points.

**The race.** The export writes a CREA that is never placed and names it in his NPC_ (`Rig`). `convert_NPC_` gives him that
creature's race and no face or hair; his name, stats, voice and lines stay a person's, and the race lets the player talk to it.

**Casting.** `NGASTATW` pushes group 102, waits for its frame 10 and sends off `ngasball`. `S_PushCast` enters the graph's cast
(`Spell_FireForget_LH`): he rears back, lifts his hands and holds them; the shot sends `Spell_Release` as it leaves
(`S_OpenShell`), and he throws them forward. The bolt itself is still the script's, for [the Flask](tes4_export_redguard.md#flask-catches).

**Talking.** All 79 of his lines to Cyrus are said through `rtxAnim(line, first, middle, last)`: 153-155-153, 153-10-153,
153-11-153, 155-154-153 or 153-154-153. Each of the five is a [gesture](asset_convert_creature.md#gestures) its responses name.

Without the overhaul the same bones carry the source's own figure (`own_body`). The overhaul's file, at the converted
body's path, wins over it; bodies stand in no scene, so the pack's own paths hold (`OWN_PATHS`).

### <a id="painted-sculpts"></a>Painted sculpts

**Code:** `grain.py`, `statue.py` (`Statue.painter`), `bake_blender.py` (`painted`)

The `PAINTS` of statues tint one noise between a few tones, which reads as stone or metal but as a toy on skin and cloth.
A sculpt with a `painter` gives every point its own color and gloss instead, and the bake only darkens the hollows.
`grain.py` has what living surfaces need: noise in several sizes, leathery cells, creases along drawn lines.

### <a id="in-the-hand"></a>In the hand

**Code:** `armory/build.py`, `redguard_overhaul.placed`

The palace's halberds, spears and shields became [things to carry](tes4_export_redguard.md#armory) on 2026-12-26, and what
served on a wall did not serve a hand's breadth from the eye: one mottled page of steel over everything (8 texels a unit),
wood with its grain across the shaft, a rim open at three corners, and two straps lying along the arm that goes through them.

- **Texels.** What is held has 25 or more a unit: blades have a page of their own along the edge (`weapons.pages.ground`).
- **Frame.** An item is built over its converted mesh, so its rows are in Skyrim's final frame: `in_hand` and `on_arm` read the
  exporter's own numbers, and the wall's shield (`ar_sheld`) is the same model upright.
- **First person** draws a shield from a copy of its own (`1stperson...`). The pack holds it and `placed` puts it beside its
  model, which the export names without the prefix.
- **An axe's edge is at -X.** The ogre's was at -Z, so its flat led every swing.

## <a id="joinery"></a>Joinery: small things put together of boards

**Code:** `joinery.py`; used by `furniture`, `cooperage`, `tableware`, `woven` and `graves`.

Furniture, crates and barrels have sources of 12 to 150 flat triangles whose pages paint the boards. Each is rebuilt on the source's own
measures out of the boards the page shows, the way a joiner would make it.

- **`board`, `box`, `shaped`** make one beveled board with slightly wandering edges. Its grain runs along it, and its seed gives it its own cut of
  the wood; `Joiner` also gives it its own shade. `shaped` cuts any flat outline, hollows included (`ears`).
- **`staves`, `head`, `hoop`** make a barrel; **`band`, `rivet`** its iron; **`banded`** a turned vessel whose strips use different parts of a page.
- **`cushion`** is a filled sack or pillow, pressed flat, creased and gathered at its ends.
- **`material`** is a page of one scan in one color, 72 units to a repeat, so all parts are equally sharp.
- **A board's ends must not hide under another.** Shading is baked per point, and a board with points only at its ends turned dark along its
  whole length when they were covered. End the board at its neighbor, or give it `stations` between.
- **`seen`** drops the faces of a board that look away from the only side it can be seen from.
- **`patchy`** is a `material` with stains grown over it. Its `edge` is how gradually they fade: .3 suits flaking rust, 1.4 to 1.7 bone and
  gold, where sharp stains read as camouflage.
- **`Joiner.chain`** hangs real links. **`evened`** (`relief.py`) splits long edges of a finished model, for the reason given above for boards.
- **One model per item.** An item's inventory model is its world model; none is built twice.
- **Parts that move** are drawn as `node/skin` (`RGLid/redwood`): `replace_geometry` puts them below that node of the source, so the chest still opens.
- **Textures of Skyrim's** are named with `Look(files=...)`, never copied: the jars' silver and the sacks' cloth.

## <a id="set-pieces"></a>Buildings and other set pieces

`setpiece.py` is the shared path for a model whose source is mostly flat faces under painted pages (the town gate, the
temple). The town gate, the observatory, the lighthouse and the fountains are built with
[house parts](#houses) as well. The faces are split, facets under a chosen angle rounded, and
every point is pushed in or out by the height map of the skin drawn there, so the relief is in the outline as well as
in the normal map. Open edges are pinned ([why](#open-edges)). `deepened` turns a source page into a skin without
listing its materials: the page is enlarged without its dither, its own light and dark become height, and a grain adds
what 128 pixels cannot show. Pages with a clear drawing (an emblem, a frame) are drawn from places instead ([ship timber](#ship-timber)), which keeps the
outlines sharp. Moldings follow the lines where two source pages meet, posts follow the corners of one page, so no
trim position is invented. A molding a page only paints (`Band`) becomes real along the texture line it is painted on.

Rounding is capped by `BULGE`, a share of a facet's **width** (its height over its longest edge). A 30-degree facet of a
round tower rises about 0.066 of its chord, and the chord is the short side. Uncapped, the cone on the observatory's dome bulged above its own
apex and left a dent there; capped by the longest edge, tree limbs swelled between their joints like sausages.
`straight` simplifies a line before it looks for corners: the dome rim's contour has 1,070 points whose jitter read as
784 corners, and the molding came out in chips.

## <a id="timbers"></a>Timber framing

**Code:** `timbers.py`.

Scaffolds, sheds and trestles are dozens of square timbers that share corner points, so the welded source mesh is one piece. `long_groups`
parts it by faces: two faces belong to one timber when both run the same way (along each triangle's second longest edge) and share an edge
running that way, or are coplanar. `section` reads a timber's two end rings from whatever faces are left of it, slanted cuts included, and
`spars` splices parts that meet end to end and bend less than 37 degrees, so a bent post stays one post. `hewn` lofts a chamfered,
slightly uneven beam through the rings, and `decked` cuts real planks to a floor's outline.

## <a id="organic"></a>Grown things

**Code:** `organic.py`; used by `bone_boat`, `remains`, `goblin_lamps` and others. `stalagmites` has its own flowstone.

`tusk` lofts a bone, horn or root through a few cross-sections, each with its own thickness, width and way across, and makes it slightly uneven all
over; `finer` runs a soft curve through the sections first. `squared` and `through` make rounded blocks between four corners.

A stalagmite is the source's own surface, split, rounded and pushed out along its normals by upright flutes and soft drip shelves. The texture is laid
round the stone's spine and shrinks with its thickness, so it is stretched nowhere, not even at the tip. Open edges may only sink, since they meet the cave.

## <a id="plates"></a>Dwarven plates

**Code:** `dwarven_plates.py`; used by `dwarven_furnace`, `dwarven_banners`, `dwarven_clock`, `dwarven_pipes` and `cavern_irons`.

Flat work placed in the world, on the corners of a source face: `plate` is a beveled plate on any convex outline, `framed` a mitered panel, `slotted` a
vent, `wall` a riveted side, `red_glass` the furnace's fire doors. Use it where the source's faces are few and large; where a page draws curves, use
[plated machines](#plated-machines).

A ring round a column is turned as its own part. Carved from the column's page, the page's seam split it and left a toothed edge, so columns are carved
flat, bent round afterwards, and given their rings last.

## <a id="houses"></a>Houses

**Code:** `building.py` (shared parts), `town/` (the harbor town's 34 houses, towers and arches), `quarter/` (the palace district's 10).

A house is a [set piece](#set-pieces) whose timbers, roofs, doors, windows and trim are real parts, still cut from the
source's own faces. The rule: what can be recognized in a texture by itself (a door, a window, a frieze, a sill, a corner
stone) has its major detail in the model. Flat masonry is not such a thing: blocks raised 2 units on a flat wall doubled a
house's triangles, left notches where two pages met, and looked the same as their normal map.

- **Timbers** (`raised`): the source draws a frame as strips of their own page, flat in the wall. Each strip stands 4 units
  off the plaster with sides back to it. A part that touches no other page (an awning's post) is left as it is, since
  raising a closed post thickens it on every side.
- **Roofs** (`Courses`, `lay_patch`): the roof is cut along the texture lines its courses and tile joints are painted on,
  and every course rises toward its lower edge. Polygons are kept whole until the last cut: cutting triangles again and
  again left the tavern with 1,119,966 triangles.
- **Doors, windows, trim** (`Fitting`): the pieces traced for the page are cut out of the wall's own triangles and built as
  solids, each at its own height: planks, battens, straps, rivets and bolt of a door; frame and bars of a window. A door or
  window also sits back in the wall. A piece that ends on the page's edge has no joint there, so a corner stone goes on
  round the corner of the house.
- **Openings** (`Fitting.holes`): an arch, window or doorway is cut out of the wall and its back set in, at several depths if
  the page shows a window inside a blind arch. A hole gets sides only along its traced outline: source walls have triangles
  that meet halfway along each other's edges, and sides built on every open edge drew dark diagonals across the arches.
  Pieces wider than their page end at its edges, because a piece that overlapped its own next repeat baked to black.

<a id="flaked-paint"></a>**The red wall and its flaked paint** (`town/pages.py`: `red_wall`, `flaked`; the harbor wall's gates use the same two).
Pages 90_1 and 90_2 draw one wall lying on its side: the last 11 texels are the tan course over the red one. Laid as one stone with
the red foot course that the page wraps onto, that course came out red, above its own joint. 90_2 is the same wall with the red gone
from some stones. One color for each stone put red on the wrong ones, and a stone that runs over the page's edge turned red at the
bare end too, a red sliver where the wall meets the bridge. `flaked` paints the wall twice, red and bare, with the same stones, and
takes the red only where the source has it (`RED_LEFT`). Both pages share every joint, so stones go on round a corner.

<a id="traced"></a>**Stones that turn the corner** (`traced.py: quoined`, called by `building.house` with the `stones` layouts of `laid.py`).
Redguard lays its stone pages on each face alone, so at many edges the courses of one face do not meet those of the next: a picture
of stones on a box. The sweep of 2026-12-28 found 78 of the 89 models with stone corners to have some. Most are the edges of flat tops.
`quoined` traces every stone the page draws on each flat side and compares, edge by edge, where the joints arrive:

- Where they agree (within 2.5 units) nothing changes. A stone over the page's edge already turns such a corner.
- Where they do not, the stones of one face go on round the edge: those of a long top down over a wall, otherwise those of the broader
  face, so a wall's stones go into its windows and never a window's out onto the wall. The next face shows the same
  stone as far in as it is deep, up to 52 or 32 units by turns (24 down from a top, or the wall's whole narrow top course). The picture
  is the stone's part behind the edge turned over, and its last 12 units are the stone's far end, so it stops at its drawn joint.
- Curves, which `rounded` bends, are left out: their facets are one wall.

Only texture places change, so the walls keep their color, relief and wear. An earlier version cut all these walls into plain blocks as the
gatehouse is; it lost the rough hewn faces of the harbor's walls, and domes came out half flat.
Left alone: the palace's marble (its beds meet, only the upright joints differ), the plaster houses' corner stones, `catador2`.

<a id="quarry"></a>**Walls of solid blocks** (`quarry.py`). A few models are cut from blocks outright: the gatehouse and the two sloping
bridges. A `Block` is a solid between planes. `Quarry.cut` fills the source's shape with them, and every flat side shows the blocks
it cuts through, so a stone on a corner turns it and a rail's stone goes on down both sides. Joints are grooves 5 deep that run out
at an edge at the same depth on both faces. A sliver too narrow for a face is left to the joint, with mortar behind it; without that the
sky showed through. `town/bridges.py` takes the stones' sizes and places from
page 131_0, and each block the color of the stone it copies (`laid.shares`), so pale and dark stones lie as the page has them. The rails have a sloping course on top,
because the page's level beds cut the slope into slivers. What is left of a side is cleaned to plain polygons after every stone:
shapely gave back a stone's whole outline for a leftover with stray lines in it, and plates stood out of the rails.

<a id="gatehouse"></a>**The bridge gatehouse** (`town/gatehouse.py`, `mkblg2`). The stones are where pages 90_0 to 90_2 draw them. The ones that run
over the page's edge (`CORNERS`) are the corner stones. The red ends at the same stones as in the source, and a stone is painted whole. The source
draws no clear stones on the tan course, the coping and the deck, and none over the door: their joints, and the lintel, are ours.

<a id="log-ends"></a>**Log ends** (`town/logs.py`, `hbjump02`). The harbor house has a stone box on its side wall, there to climb by. It is five round logs
that run out of the wall, their tops and ends where the box's were, in the color of the beams over its door. The collision stays the box.

A source roof whose triangles are each mapped a little apart is laid in pieces, with dark folds between them (the
harbor towers `hbbld01` and `hbbld03`). `building.sloped` gives every slope the map of its largest face first, and turns
the verges and small dormer cheeks into plain clay.

## <a id="scenery"></a>Scenery Redguard never had

**Code:** `scenery/` (`cliffs.py`, `moat.py`, `aloe.py`, `sandstone.py`, `build.py`, `place.py`), `tes4_export/redguard_scenery.py`, `tes5_import/redguard_overhaul_import.py`, `tes4_export/redguard_swaps.py`, `tes4_export/redguard_swap_strata.py`

On Stros M'Kai only. Records and references are all in `Redguard Visual Overhaul.esp`, so Vanilla has none.
`place.py` lays them out once and writes `tes4_export/redguard_scenery.json`, the authored list; the export places it as it is.
The ids in it (`cliff-001`) are the keys of the FormIDs: laying out anew gives a number to another rock.

- **The cliffs are Skyrim's own meshes** (`scenery` in `redguard_swaps.json`: seven `rockcliff`, four `mountaincliff`), made on each
  player's machine from their game and never packed, with [our own picture of the rock](#sandstone). Rocks of our
  own, sculpted and strewn as 893 small pieces, looked like debris, showed holes and were lost in the distance (user, 2026-12-27).
- **No hole can show and none can float.** The meshes are open where Skyrim buries them, so every edge that no other
  triangle runs back along (`rim_of`) must lie under the land. Direction matters: a second shape laid right on the first hides
  open edges from a plain count. A cliff is sized to its cliff's whole height, stands at its foot or on another that does, and what
  shows of it must be one patch. The largest gain in covered steep land goes first.
- <a id="cliffs-far"></a>**Their distant meshes are our own** (`redguard_swap_far.py`, made with the swaps). The generic ones keep 5% of a model's
  points (about 220 triangles), recompute the normals and drop the vertex colors, whose mean on these rocks is .68: from the sea the cliffs were
  pale, flat shards that turned to rock when their cell loaded. Skyrim gives its mountain cliffs 517, 205 and 38 triangles and `rockcliff`
  none, so each piece gets about 400, 130 and 40 points, the rock's own normals, a texture darker by .68 and no blended dirt.
- **Check a layout by casting rays, not by eye** (`scenery/holes.py`): cameras round every cliff and along both sides of the moat; a ray
  that first meets the back of a triangle has found a hole. The final layout has 744 views and no stray ray. The check fails when more
  than 6 rays meet at one spot, because an average hid a slit 280 units long in the palace's rampart.
- Paths keep 150 units of headroom, and paths, models, palms and plants 40 units on every side.
- **Aloe** grows in small clusters on level dirt, dune and dry meadow (grounds 3, 42, 63, 35 to 38) and gives the game's own
  `RGItem44Aloe`; picked, it shows its cut leaves.

<a id="moat"></a>**The moat is masonry only where it is a building's foot**: all round the palace, and on the city's side from the
drawbridge to the sea outlet. Both are straight, one height and full of houses. The first build walled every bank; the canal, the waterfall,
the outlet and the outer banks were plainly natural, and stone there needed odd levels, short pieces and moved land (user, 2026-12-27).

- **Drawn, not found.** Walls fitted to the bank the land happens to have came out leaning every way, with sheared stones and open corners.
  `moat_lines.json` draws the foot of the `palace`'s and the `city`'s wall just inside the edge of the water as straight runs: a walk
  at 800 and a rampart at 1328 behind it. The city's wall ends in a tower at each end, so no cut end shows.
- <a id="grade"></a>**The paving is set into the ground** (`scenery/grade.py`). Land vertices are 128 units apart, so the ground at a wall's back edge
  is a slope between a vertex under the wall and one behind it. The first builds sank every vertex within 182 units of the walk's back edge
  (the farthest two corners of a land triangle lie apart) and raised none: a pit 20-120 units deep ran along 94% of the walls (user,
  2026-12-27). Now `settled` solves for the vertices' heights: hidden under the walk and the rampart in either way a land square can be cut in two,
  as near as can be to 6 units under the paving for 80 units behind it. Under the stone the land may be as low as the bed, which lets it climb
  steeper to the edge. What is left lies within 2-7 units of the paving, 14-24 at the worst corners.
  Every square that shares a moved vertex is held under the stone, not only those behind the wall: left out, land stood 147 units over the walk.
  With the land this close, grass came up through the outer stones: the vertices round the paving take their ground's grassless twin (`_grassless`).
- <a id="moat-water"></a>**The water is widened to the walls** (`scenery/moat_water.py`). The converter's stream follows Redguard's stepped water squares; the
  straight channel left eleven dry slivers up to 112 units wide along its diagonals (user, 2026-12-27). The pieces by the walls are models of the mod
  with the missing grid squares added, one square on under the stone, and as opaque as they are deep there. The plugin gives them to
  the island's activators (`models` in `_CHANGES.json`): the EXTPALAC scene shares the converted meshes and has no walls.
- **Other land does not move**, but what the straight channel digs. The
  export writes those cells' LAND into the overhaul's plugin, with a ground that grows no grass under the paving (`changed_land`).
- **Every wall is a swept closed solid** with a level top. Its lines run straight between the miters of its corners: set
  square to the front instead, stations near an inner corner cross one another and turn inside out. A short side needs room for the whole
  depth behind it (a rampart 566 units deep needs a diagonal of 469); `Mason.wall` refuses a line without it.
- <a id="no-shared-planes"></a>**No two faces lie in one plane where they overlap**, or they flicker. The first build had 39 such places: the end of a wall
  against the end of the pier on it, and a stair's landing level with the walk. A wall now ends inside a tower, the palace's line starts between
  two corners, a landing lies 8 units under the walk, and the lowest step stays above the floor.
- <a id="ashlar"></a><a id="no-seams"></a>**Every stone is a block of its own** (`ashlar.py`, `stonework.py`). Walls first wore a flat picture of stones. Wrapped round a wall it
  showed what no mason builds: leaning joints, a joint down the edge of a corner, coping bent round a bend (user, 2026-12-27, twice). Now each block has its own
  faces and tone and a V joint sunk 5 units round it; the stone's picture has no joints. The rules of the layout, held by `tests/test_redguard_moat.py`:
  - All walls, towers and buttresses share one set of levels, so rows run on from one to the next. Beds are level and joints upright; a sloping rail
    or stair cuts its stones to the slope and keeps their beds level.
  - An outer corner is one stone in every course, 112 units on one side and 62 on the other, the next course the other way round. No joint lies on the edge.
  - Coping, bands and paving meet at a bend in one joint cut along it. No stone is bent.
  - No joint stands near the one under it. Paving lies in rows along its wall. A step is one stone, a post is whole drums under one cap.
  - All of it is shaded as one model, so no seam shows where two cells' pieces meet.
  - Far away a piece is its solid body with a flat picture of courses (`moatwall_*_far.nif`, `distant_nif`): thinning thousands of loose blocks leaves rags.
- <a id="straight-channel"></a>**The channel by the drawbridge is one diagonal.** The land there jogs twice by up to 106 units. `reshaped` digs what then rises over
  the water between the two walls to the bed; the stream's own surface reaches 256 units under its banks, so it needs no change.
- <a id="bridge"></a>**The drawbridge's heads are part of the wall** (`bridge.py`: `pebkbrbs`, `peftbrbs`). The source stands each on a sloped foot in front of the
  bank, open at the back; before a wall it left gaps, and it was a second and third kind of stone. The foot goes, the wall runs on beneath,
  and the head stands on a corbel of level courses, each further out than the one under it. Its stones are `stonework.py`'s (`city_head`, `palace_head`),
  to the source's own heights and slopes; its collision is the source's with that corbel.
- **There is a way out of the water**: stairs by the drawbridge up to the walk and on to the rampart, and [rocks to hop up](#climbs).

<a id="masonry-routes"></a>**People walk on the masonry** (`scenery/routes.py`). Navmesh grows from pathgrid points, and Redguard's walk maps have none on
walls that are the overhaul's: the walks, the stairs and the bridge had no navmesh, nor had the whole palace side. The ways are worked out
from the walls' plan (the city's walk and rampart, both flights, the bridge, the palace's rampart all round), listed as `walk` in
`redguard_scenery.json`, joined to the town's nearest nodes, and exported as PGRDs of the overhaul's that only its navmesh build reads. The palace's
lower walk has none: no stair leads to it.
The palace's buildings are thin hollow shells, and the grown mesh ran through their walls in 64 places, a false short cut through the halls: cut pins
(`navmesh_pins/Redguard.esm.json`, `RGISLANDX2Y2` to `X4Y4`) take the ground inside them out. All 199 points then lie on one connected mesh
(2026-12-28). On the ledge between two of the buildings the way runs 46 units from the edge (`NARROW`), not in the middle of the paving, which is under them.

<a id="overhaul-navmesh"></a>**The plugin carries navmesh for the cells it changes** (`tes5_import/redguard_overhaul_navmesh.py`), or people walk into rocks and
through the moat's walls. The whole island is navmeshed again as Redguard.esm's import does it, with the scenery, the moved land and the bridge's heads
in place. Cells nothing changed in come out of the geometry cache byte for byte, so whatever differs from Redguard.esm's navmesh is what the scenery touched, neighbors
whose seams moved included: only that is written, under the id the cell's navmesh already has, and each door on a changed one gets its triangle anew.

<a id="canyon"></a>**The other banks are a canyon** (`canyon` in `place.py`): the same rocks as the cliffs, in smaller sizes, on the land as Redguard has
it. They may stand 110 units out into the water, and stop 10 short of the masonry. `--only canyon` lays them out anew and keeps the rest of the list.

<a id="climbs"></a>**Boulders are set as steps** (`climbs.py`): two flights by the waterfall, one on the north bank and one at the
outlet. Rocks laid for looks left two ways out in the whole canyon, by a search that stands on faces under 45 degrees and jumps 58 units. Each
step is a boulder whose level top is at least 80 units wide, 46 over the last one and 88 further along the bank (a jump is 76). The other rocks
close in round a flight but never rise through it, and the boulders' sizes are drawn by lot: alike and alone on the slope, they looked like beads.

<a id="sandstone"></a>**The rock is layered sandstone** (`sandstone.py`, `redguard_swap_strata.py`). Tinting Skyrim's own slab kept its relief and looked like
painted granite (user, 2026-12-27). Skyrim's texture places follow each rock's own twists, so beds laid by them would run every way: the triangles
get new places by height instead, and the beds run level round every rock however it is turned. What faces up shows a bed's plain face. The
pictures are Poly Haven's `cliff_side` and `sandstone_cracks` (CC0), so they ship; shape, dirt, vertex light and collision stay Skyrim's.

<a id="palm-wind"></a>**The palms sway.** Skyrim moves only a TREE whose model has a `BSLeafAnimNode` root, the tree flag on its shader and a weight in
each vertex's alpha (`Family.wind`: nothing at the crown, more toward the tips). Such a shape also needs an alpha property: without
one Skyrim draws nothing of it, and the first build's palms were bare trunks (four variants side by side in game, 2026-12-26). Redguard.esm's palms are statics, so the
overhaul's plugin adds a TREE for each palm (`trees` in `_CHANGES.json`) and gives every reference of the static that TREE. Its leaves swing by 15 at a rate of .3 (`PALM_CNAM`), picked in game from 10 to 25.
The shapes are lit exactly as a vanilla tree's leaves (`swaying`: no specular, own emit, soft light 2.0 with the leaf's own picture). The
first build kept our usual shine, and its fronds were pale and see-through in the user's game. No test instance showed that, so
matching vanilla removes every difference rather than one proven cause.

## <a id="scanned-materials"></a>Scanned materials

**Code:** `scans.py` (one material per page), `compose.py` (pages made of pieces), `<family>/pages.py` (what each page shows).

The source's pages are 64 to 256 texels, so fine detail has to come from somewhere. It comes from CC0 scans (ambientCG,
downloaded to `references/ambientcg` on the first build); color comes from the source page. Which source suits is
decided per surface: a scan for stone, plaster, wood and iron, a generated or redrawn page where the source has a drawing
of its own (an emblem, a carpet), and a vanilla Skyrim texture may be named by its path but never copied into the pack.

- **Pieces are whole.** Two scans blended by the source's colors gave plaster running over half stones. `composed` traces
  each stone, board and strap from the source and lays it whole, with its own cut of the scan, its own shade and a worn
  edge; plaster or mortar is set back between them. The model's `Fitting` uses the same tracing, so the relief and the
  drawing always agree.
- **Small patterns are laid, not enlarged** (`ornament.py`): brick, herringbone, mosaic, beading, and the gilded wreath,
  medallion and flower, which the source paints in 10 to 40 texels.
- **Rough masonry** (`Set.hewn`): the scan alone reads as polished slabs on 250-unit blocks, so each block's face is made uneven too.
- **Blurring the source's color.** Its stains repeat with every page and turn into blotches on a large plain face; there `blur` goes
  up to 20 to 28 texels (the lighthouse's white walls, the observatory's roof), and the scan supplies the variety.
- **Irregular stones** (`rubble`): the stones are found between the joints the source draws, then each gets a worn face.
- **Realism, not illustration.** Wood049 and Wood051 have soft, wavy grain that looks painted; Wood062 (weathered, cracked) and
  Wood067 replaced them. Grain runs along each board. Iron is dark and pitted (`forged`): rubbed bright only in patches along its
  edges, since an even bright outline and orange rust looked like a cartoon. `aged` settles dirt in the hollows and stains
  every page unevenly.

## <a id="ship-timber"></a>Ship timber

**Code:** `boats/timber.py`, `boats/drawings.py`, `boats/paint.py`.

The boats were first drawn with generated grain (`skins.wood_grain`), before scans were in use, and looked like a cartoon beside
the rest: smooth stretched noise, a flat shade for each board, even seams (2026-12-25). They keep the source's own designs, now
in scanned wood:

- **Each board is its own cut** of Wood062 (`deal`), measured from its butt joint, so a page still meets itself at its edges.
- **Paint wears where it would** (`coated`): off board edges and raised grain first, thin round each bare patch, and the grain
  shows through it.
- **Poles and rails take straight pine** (Wood092, `round_timber`), not oak: wrapped round a pole, a scan with pores looked like cork.
- **Rails, posts and ribs are whole timbers** laid over the boards (`Patch` kind `beam`), with their grain along them and a
  shadow round them. As mere paint, the hull's seams ran straight across them.
- **Ramps stay straight** (`ship.ramps`). The hull is rounded wherever faces turn under 38 degrees, and `boat2`'s ramps to the
  stern deck meet both decks at about 33, so they swelled into a hump over their straight collision (2026-12-28).
- **Straight things are drawn, not traced.** Tracing a dithered 128-texel page made ragged blobs of the bulwark's scuppers, the
  studs and the stern plaque. `drawings.Patch` draws them from the places the page gives. The sail's stripes are traced once along their
  own bow (`stripes`).

The palms and the Hunding statue were from the same time. The palms' leaf bases are now scanned bark (Bark012) and their leaflets
scanned fiber (Wood058, `palms/build.py`). The statue's sculpt did not change: its bake lays scanned old bronze over it from all sides
(`bake_blender.scanned`, `hunding/build.py`), 460 units to a repeat, since its 4096 page holds only about 1.5 texels a unit.

<a id="scanned-leaves"></a>The rope bridge (weathered oak), the island plants and the observatory's ivy followed on 2026-12-26. A broad leaf is one
leaf lifted out of a scanned set (`foliage.scanned_leaf`: LeafSet023 hearts, LeafSet022 ovals, LeafSet017 ivy), spread row by row
between its own edges so its veins run as the model's leaf does, in the source's greens. `calm` smooths the edges it is spread by:
a lobed ivy leaf needs a lot, or its midrib wriggles. Blades and stems are scanned fiber (`blade_skin`, `stem_skin`), shared with the palms.

## <a id="carved-pages"></a>Carved pages

**Code:** `relief.py`, `<family>/pages.py` (`LAYERS`).

For panels, rings and carving that are neither rows of stones ([compose](#scanned-materials)) nor gold tracery (`inlay.py`). A page is a
list of layers, each a shape given as a distance function in source pixels. `emboss` cuts the model along each shape's outline and raises
or sinks it, and `carved` paints the same shapes, so the model and the texture can't disagree. The first layer wins where two overlap.

`Look(solid=.4)` is clear glass: blended over what is behind it, without writing depth, as the vials are. The share is written in the vertices' alpha: the game draws a material alpha under 1 as a screen of dots (seen on the light beams 12-24). Two finishes a `Look` can add in any family: `glow` lights glass with its own colors (the lamp cage and amber glass shared by the lanterns
and the tavern bar are in `lanterns/lamps.py`), and `cutout` drops the texture's clear parts (the leaves of `vile_trees/`).

- **Torn stone** (`broken`): a source pillar breaks off in two or three flat faces. The finished model is warped round them by one field
  that is continuous in space, so the parts stay joined and the rings' ends turn ragged with the stone.
  Two parts that meet are cut at different points along their joint, so each part is first cut wherever another's corner lies on its
  edge (`met`). Without that the warp pulls them apart.
- **Borders** (`thinned(held=True)`): `emboss` thins each page alone, before the parts are joined. Its open borders are held to a tenth of a
  unit there; a coarse limit used to move them by several units and open slits between pages (`dr_exhs2`).
- **Holes at a border** (`building.ending`): a groove that runs off the edge of its page's faces gets a side there too.
- **Paint** (`Layer` with no `height` and no `lift`): color alone, following the wood under it, without the dirt a raised edge collects.

## <a id="plated-machines"></a>Plated machines

**Code:** `plated.py`, `relief.py`, `building.py`

A dwarven machine is flat plates with a drawing on each. `plated.carve` takes one `Drawing` for the whole shell and
builds every page by the cheapest means that shows its drawing:

- **Curved outlines** are embossed (`relief.emboss`): each layer is cut out along its outline and set at its height.
- **Straight slots, courses and studs** are exact `Fitting` holes and parts (`building.fit`). The coursed wall of the
  dwarven towers has only straight joints, so it is cut this way.
- **Rivets, gems and bosses** are real domes (`plated.domed`), placed by their pixel on the page.
- A page with nothing solid on it is only split and softened.

Large flat plates (`Drawing.plates`) are cut in half until no edge is long (`halved`). Without that, the baked shade of
a rim stretches over the whole plate, because one thin triangle carries it from edge to edge.

The house `dr_exhs2` has one side whose rune frieze the source maps on a slant, which shows as a bar code.
`dwarven_houses` sets the height of that page from the height of the wall instead.

## <a id="maps"></a>Maps

**Code:** `papers/charts.py`, `papers/west_tamriel.json`

The cartographer's two wall maps (`cg_map` Summurset Isle, `cg_map1` Hammerfell) are pieces of one map, Hugh Riley's
map of West Tamriel, too small in the source page to read. The game holds it far larger: `system/rgmap.gxa` is the
whole map, and ten loading screens show parts of it behind their figures at 2.76 times its width and 2.49 times its
height. Laid over each other by correlation, those parts give every name, town and shore, and the redrawn maps were
checked by laying them over that picture.

- Names are spelled as the game's art spells them (SKAVEN, Wight, Old fall, Mold, Cliff Keep, Scutters Pond). UESP's
  transcription ("Lore:Map of West Tamriel") reads the first three differently and leaves out the last three.
  "Karnver Falls" and "Oulnim Gate" are half hidden by a figure and follow UESP.
- One hamlet of High Rock is left off: a figure covers its last letter in every picture ("Gelders To_").
- `west_tamriel.json` holds the shores, borders and rivers traced from the map, in the loading screens' scale.

## <a id="land"></a>The land

**Code:** `land/grounds.py` (the pages), `land/build.py` (where each goes).

Redguard's ground pictures are 64 texels, stretched over 341 units. `build.py` reads the LTEX records of the export and
writes a page of 2048 texels (its normal map 1024) at each texture they name, the
[ground twins'](tes4_export_redguard.md#ground-twins) included. The twins are what makes the land varied and its borders
ragged; the pages only fill them.

- **A page is scans laid over one another by height** (`over`): grass stands in the hollows of its soil, stones lie in
  their dirt, with a thin shadow at the edge.
- **Nothing in a page may stand out**, since it repeats 12 times a cell. A scan's own broad light and dark are divided
  out (`leveled_scan`), and patches are many and soft: the first pages had 5 to 8 bright earth patches a side, and each
  could be found again in every repeat. A page seen once (a rim, a steep) may be bolder.
- **Colors** start at Redguard's mean color and are calmer. Its sand (189, 137, 98) burnt out to white at noon.
- **Ground 46 is dried, cracked earth, not paving**: it covers open hillsides. Painted as flagstones it looked like a road.
- **Gloss is low** (0.12 to 0.3): Skyrim's land takes its shine from the normal map's alpha, and full alpha looks wet.
- **One page serves several grounds** (the palace grounds' own copies too). The pack holds it once and lists the other
  paths in `repeats.json`; unpacking writes them all.

Steep land still stretches its texture downhill, as Skyrim's own does: the land's texture is laid from above.

## <a id="rooms"></a>Rooms: halls, tunnels and caves seen from inside

`dwarven_halls` and `catacomb_rooms` hold whole rooms. Their walls face inward, so the outside pictures say little:

- Look at them with `review.py <model> --inside --focus x,y,z,1 --views yaw:pitch,...`, which stands at that spot with a wide
  lens and a light without shadows.
- Pages with a pattern (bands, arches, panels, floor stones) are cut by `plated.carve` and stay flat; bare rock is curved by
  `Shell.rounded` and then torn by `relief.broken`. Floors are left out of the tearing, so feet stay on the source's collision.
- A room is budgeted as a room: 5,000 to 90,000 triangles, with `fineness` and `longest` larger for the great ones. At the size
  of a small room a shaft 3,600 units wide came to 163,000; at 24 and 80 it is 72,000.
- **A page can differ by scene.** `206_0` is brown rock in the catacombs and blue on the island, because each scene has its own
  palette. A painter names the scene in the stem (`catacomb/206_0`), which `source_image` understands.
- In a drawing the first layer that covers a spot wins, so a plate on a sunken ground is listed before the ground.
- A passage the source closes with a picture of fallen stones is closed with stones (`rockfall`), and a heap of gold is a slumped
  heap of painted coins with loose ones lying on it (`hoard`).

## <a id="ground-models"></a>Ground models

**Code:** `ground_models/`: `works.py` (shape and blend), `terrain.py` (the converted land), `tufts.py` (plants), `build.py`.

Where Redguard's height map could not make a shape, a model drawn with the terrain's own pictures stands in for land. The
sign is authored: a model with faces of texture bank 302. Nine of ISLAND's have them besides the campfire and a paved
house; next to painted land they were smooth slabs with a hard, bald foot.

- **Each stands in one place, so it is built for that place.** The land's heights and ground shares there are read from
  the export (`Terrain`).
- **The foot continues the land's own blend** (`materials`). Within 95 units over the land a face fades into the grounds
  the land shows at that very point, in their shares, from the same files at the same scale. Rebuild these models after
  the land's layout changes.
- **Higher up the slope decides**: level faces keep their ground, banks take its steep twin, walls are rock.
- **How it is drawn** (`layer_shapes`): rock lies whole under everything, since it alone writes depth; every other texture
  is a decal over the same triangles with its opacity in the vertices, and triangles hidden by a later one are left out.
- **Relief** (`roughened`): split and rounded, then noise and level strata, strong on walls (13 to 85 units) and 1.5 to
  4 on faces one walks on, because the collision stays the converted one. Within reach of the player the big walls stay
  calmer. Edges shared with other faces or models do not move. Strata thinner than 2.6 edges turned into rows of dots.
- **Plants** (`tufts.py`): Skyrim grows grass on land only, so the models carry the [grass pack's](tes4_export_redguard.md#grass)
  plants at the pack's own densities, thicker along the seam. They do not sway.
- **What is not ground** keeps its converted look (the ruins' masonry), and the mill is built by the [town's](#houses) builder.
- **Boulders** (`rock1`-`5`) stand in many places, so they are worked alone: gray stone, mossy where it faces up.

## <a id="sculpted-pages"></a>Sculpted pages

**Code:** `mold.py`, `<family>/pages.py` (`MOLDS`).

Scrollwork, leaves and faces have no flat outline to cut along, so they are modeled as a height field on the page: domes, tapering
strokes, leaves, spirals and a horned face, in source pixels, mirrored where the source is. `lay_mold` pushes the model's faces out by the
field (split finely only where it slopes, and still along the page's outer edges, where other models meet it); `molded` shades the texture
from the same field and puts only its fine part in the normal map, since the model already carries the broad part.

## <a id="polygon-count"></a>Polygon count

**Code:** `thin.py`, `Family.thin`.

The aim is about Skyrim's detail: its houses measure 6,000 to 17,000 triangles and Jorrvaskr 20,103. More is fine, many times more
means something is wrong. The refined models were far over it (tavern 94,067, temple 112,545) because flat faces are split
into 34-unit squares to carry relief and baked shading.

`thinned` runs on every finished model, after the occlusion bake. It moves a point onto its neighbor when the surface, the
normals, the texture coordinates and the baked tint all stay within `LIMITS`, measured as one distance from the planes of the
original triangles in all eleven values (Garland and Heckbert's quadric error, extended to attributes). Corners where three materials
meet never move, and an edge between two materials only shortens along itself, so nothing opens. `Family.thin` scales the
limits, by one number or by four (place, normal, texture coordinate, tint). They multiply `LIMITS`, so numbers under 1 keep
*more* triangles: `(.9, .3, .012, .08)`, written as if they were the limits themselves, left the temple with 98,582; `(3, 2, 1.5, 2)`
gave 40,333 with no visible change. The observatory's dome (51,544) is the largest set piece, 2,000 units across.
