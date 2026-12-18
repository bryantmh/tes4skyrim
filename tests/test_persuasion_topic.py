"""The "Persuasion" topic: Morrowind's persuasion window for a TES4 source's actors, from Skyrim's dialogue."""
from types import SimpleNamespace

from tes5_import.actors import attribute_tables
from tes5_import.actors.attribute_tables import persuade_lines, write_attribute_tables
from tes5_import.dialogue.morrowind_sidecar import PERSUADE_INDEX, SIDECAR_DIR
from tes5_import.dialogue.morrowind_teleport import EFFECT_FORMS_TABLE
from tes5_import.dialogue import persuasion_topic as topic


class _Writer:
    """Records what the topic writes; FormIDs are counted."""

    def __init__(self):
        """Nothing written yet."""
        self.records, self.groups, self._next = [], [], 0x800

    def derive_formid(self, _site, _key):
        """The next FormID."""
        self._next += 1
        return self._next

    def add_record(self, sig, data):
        """Keeps one record."""
        self.records.append((sig, data))

    def add_raw_group(self, sig, data):
        """Keeps one group's bytes."""
        self.groups.append((sig, data))


def _write(monkeypatch, faction=0x1234, tes3=False, master=None):
    """Runs the topic with the given disposition faction and source rule."""
    monkeypatch.setattr(topic, 'disposition_faction', lambda: faction)
    monkeypatch.setattr(topic, 'tes3_rule', lambda: tes3)
    writer = _Writer()
    return topic.persuasion_topic(writer, master), writer


def test_a_tes4_source_gets_one_persuasion_topic_whose_line_persuades(monkeypatch):
    """Quest, branch and topic, and a silent line that runs TES4_Persuade for disposition-faction actors.

    See: docs/commentary/morrowind_runtime.md#persuasion-in-skyrims-dialogue
    """
    quests, writer = _write(monkeypatch)
    assert len(quests) == 1
    assert [sig for sig, _ in writer.records] == ['QUST', 'DLBR']
    [(sig, group)] = writer.groups
    assert sig == 'DIAL'
    assert topic.PERSUADE_SCRIPT.encode() in group
    assert b'Persuasion' in group
    assert (0x1234).to_bytes(4, 'little') in group


def test_no_topic_without_tes4_actors_or_for_morrowind(monkeypatch):
    """A run with no disposition faction, or a TES3 source (its own dialogue persuades), writes nothing."""
    assert _write(monkeypatch, faction=0)[0] == set()
    assert _write(monkeypatch, tes3=True)[0] == set()


def test_a_dependent_plugin_reuses_its_masters_topic(monkeypatch):
    """The master already owns the quest: nothing is written again."""

    class _Master:
        """A master index that holds the quest."""

        def find_by_edid(self, _sig, edid):
            """The quest's FormID when asked for it."""
            return 0x01000800 if edid == topic.PERSUASION_QUEST else 0

    quests, writer = _write(monkeypatch, master=_Master())
    assert quests == set() and not writer.records and not writer.groups


def test_each_named_npc_is_listed_for_the_runtime_by_its_editor_id():
    """`FormID=EditorID` rows; an NPC without an EditorID has no NPC_.txt row to name."""
    npcs = [{'FormID': '00012345', 'EditorID': 'SEKithlan'}, {'FormID': '00012346', 'EditorID': ''}]
    assert persuade_lines(npcs) == ['00012345=SEKithlan']


def test_a_tes4_plugin_names_its_disposition_faction_for_the_runtime(tmp_path, monkeypatch):
    """The runtime reads and writes a persuaded actor's rank through effects_formid.txt's `disposition` row.

    See: docs/commentary/morrowind_runtime.md#persuasion-in-skyrims-dialogue
    """
    monkeypatch.setattr(attribute_tables, 'disposition_rows',
                        lambda plugin, _masters: [f'disposition={plugin}|01D441AE'])
    write_attribute_tables({}, SimpleNamespace(masters=[]), str(tmp_path / 'Oblivion.esm'))
    rows = (tmp_path / SIDECAR_DIR / 'Oblivion' / EFFECT_FORMS_TABLE).read_text(encoding='utf-8').split()
    assert 'disposition=Oblivion.esm|01D441AE' in rows


def test_a_game_without_persuasion_lists_no_one(tmp_path):
    """Redguard has no persuasion: no actor is listed, and an older build's list is deleted."""
    stale = tmp_path / SIDECAR_DIR / 'Redguard' / PERSUADE_INDEX
    stale.parent.mkdir(parents=True)
    stale.write_text('00012345=RGPRISONER', encoding='utf-8')
    npcs = {'NPC_': [{'FormID': '00012345', 'EditorID': 'RGPRISONER'}]}
    write_attribute_tables(npcs, SimpleNamespace(masters=[]), str(tmp_path / 'Redguard.esm'), persuasion=False)
    assert not stale.exists()
