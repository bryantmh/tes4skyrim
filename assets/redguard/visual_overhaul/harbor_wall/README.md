# Harbor approach wall and town gate

`hundwl01`, the wall beside the Hunding statue: the source wall in large, roughly dressed stones, with moldings and a finial on the turret ([method](../../../../docs/commentary/assets_redguard_visual_overhaul.md#refining)). The Hunding build uses `wall.roughened` and the same skin for the piece of this wall inside the statue's model, so the two match.

`twngate1`–`twngate9`, the town gate, its towers and the walls beside it ([method](../../../../docs/commentary/assets_redguard_visual_overhaul.md#set-pieces)), share its masonry: `masonry.py` paints the stones, the star tiles and the crowned fist and lists the parts the models build; `gate.py` adds moldings around the tile bands, corner posts and turned finials.

`hbarch`, `hbgate` and the portcullises `hbgate1` and `hbgate2` (`harbor.py`) use the same masonry and emblem.

`oqgate01`â€“`oqgate05`, the old quarter's gate and wall (`wall.py`), are the same dressed stone.

```powershell
python assets/redguard/visual_overhaul/harbor_wall/build.py
```
