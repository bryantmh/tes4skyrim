# Choosing what a quest marker points at

The game shows an arrow on the compass and map for the quest page the player reached last. You choose the thing
the arrow points at. The arrow leads through doors by itself: for someone inside a building, point at the person
and the game shows the way to the building first.

Your batch is `in/NNN.txt`. Each quest lists its journal pages in order. A numbered page `[0722] st10: ...` needs
an answer from you; a `(context)` page does not. Under each numbered page:
- `next:` lines come from the game's scripts: who (or what) writes a LATER page, in which dialogue topic, and what
  must be carried (`needs item:X`) or killed (`needs dead:X`) for it. This is the best evidence. The nearest page
  is first, but it may be a side branch, a failure (someone dies, the player refuses) or a shortcut: read the text of
  the later pages to pick the way the quest normally goes on.
- `TARGETS ALLOWED` closes the quest: `target | name | type | where it stands`. You may ONLY use targets from
  this quest's own list, copied exactly up to the first ` | `. `cell:Name` is the door into that place. The list
  also holds things that merely share a word with the text; ignore those.

Write `out/NNN.txt`: exactly one line per numbered page, four fields separated by TAB characters, no header:

    0722<TAB>target<TAB>confidence<TAB>reason

- target: one target, or several separated by `;` only when the player needs ALL of them or may use any of them (at most 4), or
  `NONE`.
- confidence: high, medium or low.
- reason: under 15 words, naming what proves it.

Rules
1. Ask: this page was just written. Where must the player go NEXT? Usually that is who or what writes the next
   page. Not what the page says is already done, and not the quest giver unless the player must go back to them.
2. If the next page `needs` an item or a death the player does not have yet, point at that item's holder or place,
   or at the one to kill, not at the person who waits for it. If the text shows it is already done, point at the
   person who waits.
3. Prefer the most exact thing: the person, the item, the chest. If the player only has to reach a place, or the
   person is not in the list, use `cell:` of the place the text names.
4. People can be moved by scripts, so "where it stands" may be a holding room that has nothing to do with the
   text. If so, and the text names the place, use a `mark` item standing in that place (ids like `..._mark_...`), or
   `cell:` of it. Otherwise point at the person and say medium.
5. Do not spoil: if the page is a search or a mystery and has not told the player where to look or whom to ask, do
   not point at the answer. Point at the next person or place the text does name, or answer NONE.
6. If the page is an ending in all but name (nothing is left to do), answer NONE.
7. A place that shares only one word with the text is not that place. Someone with the same name in another town is
   not that person. A wrong arrow is worse than no arrow. Never guess: NONE is a good answer; if unsure, say low.
8. `high` means the scripts and the text agree on it. Anything you had to infer is medium.
9. Journals ending in `_Status`, `_a`, `_Message` and the like track one part of the quest just above or below them with
   the same title. Read that quest's pages and scripts too: if the part is done, point where the main quest goes on.
10. When any commoner or guard of a town will do, or the player only has to reach a town, use a town banner or sign
   standing IN that town (never a road sign that merely points toward it).
11. "find out", "search for", "look around" pages: a `high` arrow to the hidden answer is the most common mistake.
    If the text does not name the person or the place, rule 5 applies.

# Checking the answers

Read the guide above first: it is what the author was told, and the rules you check against. Each `review/NNN.txt` holds
only quests with a doubtful answer, listed under `ANSWERS TO CHECK`. Judge those answers and no others: a page that is not
listed there was answered with high confidence and is not yours to review; long ones are cut short with "...".

Copy nothing you agree with. Write `fix/NNN.txt` holding only the lines you change, in the same four-field format
(`page<TAB>target<TAB>confidence<TAB>reason`, the reason saying what was wrong), an empty file when all are right.
A target must come from the quest's own TARGETS ALLOWED.

Where the author goes wrong most:
- the arrow gives away a search or a mystery the page has not solved for the player (rule 5);
- it points at the one who waits for an item instead of where the item is, or at something the player already did or has;
- it follows a failure, death or side branch instead of the way the quest goes on;
- it points at a holding room, a road sign, or a same-named person or place elsewhere;
- NONE or a vague place although the list holds the person or thing the page plainly sends the player to;
- several targets where one is meant.
Change an answer only when you can name the evidence; two equally good answers are not a fault. If a page is
truly unclear, NONE is right.
