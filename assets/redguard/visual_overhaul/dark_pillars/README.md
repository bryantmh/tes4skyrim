# The Necromancer's Isle pillars

[Statues](../../../../docs/commentary/assets_redguard_visual_overhaul.md#statues) of the four pillars on N'Gasta's isle:

- `ncpiller`: a skull stands half out of each side; the cracks its texture draws are the joints of irregular fitted stones.
- `ncpillr1`: the plain pedestal on the same stones.
- `ncpill01`: a post with three pairs of ringed claws. The source's mesh has open seams where its claws meet the post, which
  confuse inside and outside, so the post is laid anew as a block.
- `ncpill02`: the slender post, its carved panels sunken for real, under a block and a long thorn.

```powershell
python assets/redguard/visual_overhaul/dark_pillars/build.py [--models ncpiller]
```
