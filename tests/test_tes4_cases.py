"""The harness's half of a TES4 quest run: names, console lines and judged conditions."""
import pytest

from tools.live import tes4_cases


class FakeBridge:
    """Answers console commands from a table, recording what it was sent."""

    def __init__(self, answers):
        """`answers`: {command text: output}."""
        self.answers = answers
        self.sent = []

    def console(self, command, ref=None):
        """The table's output for `command`, with `ref` noted."""
        self.sent.append((command, ref))
        return self.answers.get(command, 'Script command "%s" not found.' % command.split()[0])


def names():
    """An index of a quest, a unique NPC placed once, a ref and an item."""
    index = tes4_cases.Names()
    index.ids = {'baurus': 0x05000202, 'baurusref': 0x05000303,
                 'cell_door': 0x05000404, 'amuletofkings': 0x05000505, 'guard': 0x05000606}
    index.quests = {'tutorial': 'Tutorial', 'tes4mq00': 'TES4MQ00'}
    index.placed = {0x05000202: [0x05000303], 0x05000606: [0x05000707, 0x05000808]}
    index.tes4_slots = [5]
    return index


def test_a_redguard_case_numbers_its_records_from_00_with_a_master(tmp_path):
    """Redguard's 00 is its own record at its load index, not its master Oblivion's."""
    path = tmp_path / 'Redguard.esm'
    fields = b''.join(b'MAST' + (len(m) + 1).to_bytes(2, 'little') + m + bytes(1) for m in (b'Skyrim.esm', b'Oblivion.esm'))
    path.write_bytes(b'TES4' + len(fields).to_bytes(4, 'little') + bytes(16) + fields)
    index = tes4_cases.Names()
    tes4_cases.index_plugin(index, str(path), [*tes4_cases.VANILLA_MASTERS, 'oblivion.esm', 'redguard.esm'])
    assert index.target('00C1EAB6') == '06C1EAB6'


def test_a_target_is_a_reference_or_the_single_placement_of_a_base():
    """talk/activate/take take a ref EditorID, a uniquely placed base, or a TES4 FormID."""
    index = names()
    assert index.target('Cell_Door') == '05000404'
    assert index.target('Baurus') == '05000303'
    assert index.target('0001a2b3') == '0501A2B3'
    with pytest.raises(SystemExit, match='placed 2 times'):
        index.target('Guard')
    with pytest.raises(SystemExit, match='no converted record'):
        index.target('Nobody')


def test_prepare_rewrites_only_the_step_targets(tmp_path):
    """A case file's talk/activate/take targets become hex; bodies keep their names."""
    cases = tmp_path / 'in.tes4test'
    cases.write_text('case c\ntalk Baurus\nrun\nplayer.moveto Cell_Door\nactivate "Cell_Door"\nend\n')
    out = tes4_cases.prepare(str(cases), names(), str(tmp_path / 'out.tes4test'))
    assert open(out).read() == ('case c\ntalk 05000303\nrun\nplayer.moveto Cell_Door\n'
                                'activate 05000404\nend\n')


def test_a_step_after_end_fails_before_launch(tmp_path):
    """Steps left after `end` are refused: the runner would have run them as part of the case before (rg-99..102)."""
    cases = tmp_path / 'in.tes4test'
    cases.write_text('case c\nwait 30\nend\n# note\nwait 30\nend\n')
    with pytest.raises(ValueError, match=':5: a step outside any case'):
        tes4_cases.prepare(str(cases), names(), str(tmp_path / 'out.tes4test'))


def test_until_names_the_actor_it_waits_for():
    """A condition that begins with a placed actor carries that actor; any other stays as written."""
    index = names()
    prepared = tes4_cases.prepared_line
    assert prepared('until 90 BaurusRef.GetDistance player <= 90\n', index) == (
        'until 90 @05000303 BaurusRef.GetDistance player <= 90\n')
    for line in ('until 90 player.GetPos z < 5\n', 'until 90 GetStageDone MQ16 20\n', 'until 90 Cell_Door.GetLocked == 1\n'):
        assert prepared(line, index) == line


def test_walk_and_hear_name_references_too():
    """A walk to a reference and a hear's speaker become hex; a point and `any` stay."""
    index = names()
    assert tes4_cases.prepared_line('walk Cell_Door\n', index) == 'walk 05000404\n'
    assert tes4_cases.prepared_line('walk 100 -20.5 3\n', index) == 'walk 100 -20.5 3\n'
    assert tes4_cases.prepared_line('hear 300 Baurus Stay close\n', index) == 'hear 300 05000303 Stay close\n'
    assert tes4_cases.prepared_line('bye if not Baurus\n', index) == 'bye if not 05000303\n'
    assert tes4_cases.prepared_line('bye if open\n', index) == 'bye if open\n'
    assert tes4_cases.prepared_line('hear 300 any\n', index) == 'hear 300 any\n'
    assert index.name_of('05000303') == 'baurusref'


def test_strike_and_rest_name_references_too():
    """A strike's target and a rest's bed become hex; a rest on the spot (`-`) stays."""
    index = names()
    assert tes4_cases.prepared_line('strike 3 Baurus\n', index) == 'strike 3 05000303\n'
    assert tes4_cases.prepared_line('rest 13 Cell_Door GetStage MQ == 1\n', index) == \
        'rest 13 05000404 GetStage MQ == 1\n'
    assert tes4_cases.prepared_line('rest 24 - GetCurrentTime >= 23\n', index) == 'rest 24 - GetCurrentTime >= 23\n'


def test_a_console_line_targets_its_reference_and_resolves_its_arguments():
    """`<name>.cmd` runs on that ref; arguments that are names become hex, a quest keeps its name."""
    assert tes4_cases.resolved('BaurusRef.GetDead', names()) == ('05000303', 'GetDead')
    assert tes4_cases.resolved('player.GetItemCount AmuletOfKings', names()) == (
        None, 'player.GetItemCount 05000505')
    assert tes4_cases.resolved('GetStage Tutorial', names()) == (None, 'GetStage Tutorial')
    assert tes4_cases.resolved('GetStage MQ00', names()) == (None, 'GetStage TES4MQ00')
    assert tes4_cases.resolved('player.moveto 00097A3B', names()) == (None, 'player.moveto 05097A3B')
    assert tes4_cases.resolved('GetStageDone Tutorial 10', names()) == (None, 'GetStageDone Tutorial 10')


def test_a_count_stays_a_number_when_a_record_is_named_like_it():
    """FO3 has a record whose EditorID is `1`: `additem X 1` keeps the count."""
    index = names()
    index.ids['1'] = 0x050B664E
    assert tes4_cases.resolved('player.placeatme Guard 1 500 0', index) == (None, 'player.placeatme 05000606 1 500 0')


def test_judge_reads_the_printed_value_and_compares():
    """A condition function's `>> value` is compared; a rejected command does not evaluate."""
    bridge = FakeBridge({'GetStage Tutorial': 'GetStage >> 10.00'})
    assert tes4_cases.judge(bridge, 'GetStage Tutorial >= 10', names()) == '1 10'
    assert tes4_cases.judge(bridge, 'GetStage Tutorial == 20', names()) == '0 10'
    assert tes4_cases.judge(bridge, 'GetBogus Tutorial == 1', names()) == '-1 null'


def test_judge_holds_an_and_only_when_every_part_does():
    """`a && b` holds when both hold and answers with the first part that does not (rg-104: three blades hidden at once)."""
    bridge = FakeBridge({'GetStage Tutorial': 'GetStage >> 10.00', 'GetStage Other': 'GetStage >> 5.00'})
    assert tes4_cases.judge(bridge, 'GetStage Tutorial == 10 && GetStage Other == 5', names()) == '1 5'
    assert tes4_cases.judge(bridge, 'GetStage Tutorial == 10 && GetStage Other == 6', names()) == '0 5'
    assert tes4_cases.judge(bridge, 'GetStage Other == 6 && GetStage Tutorial == 10 || GetStage Tutorial == 10',
                            names()) == '1 10'


def test_judge_reads_a_quest_variable_through_sqv():
    """`Quest.var` reads the quest script's variable, a Papyrus bool as 0 or 1."""
    bridge = FakeBridge({'sqv Tutorial': 'Current stage: 10\n::DoorOpen_var = True\n::Count_var = 3\n'})
    assert tes4_cases.judge(bridge, 'Tutorial.DoorOpen', names()) == '1 1'
    assert tes4_cases.judge(bridge, 'Tutorial.Count == 3', names()) == '1 3'
    assert tes4_cases.judge(bridge, 'Tutorial.Missing == 3', names()) == '-1 null'


def test_a_line_reaches_the_actor_a_script_variable_holds():
    """`<ref>.<variable>.<command>` runs on the reference the variable holds; an empty one is refused."""
    bridge = FakeBridge({'sv': '::Copy_var =  (FF0020FF)\n::Gone_var = None\n', 'kill': ''})
    assert tes4_cases.held_target(bridge, 'BaurusRef.copy.kill', names()) == ('FF0020FF', 'kill')
    assert tes4_cases.held_target(bridge, 'BaurusRef.kill', names()) is None
    assert not tes4_cases.console(bridge, 'BaurusRef.Gone.kill', names())[0]


def test_run_body_stops_at_the_first_rejected_line():
    """A run answers 1, or 0 with the failing line and what the console printed."""
    bridge = FakeBridge({'player.moveto 05000404': ''})
    assert tes4_cases.run_body(bridge, 'player.moveto Cell_Door\n', names()) == '1'
    reply = tes4_cases.run_body(bridge, 'player.moveto Cell_Door\nbogus thing\n', names())
    assert reply.startswith('0 "bogus thing: Script command')


def test_a_scripted_game_over_is_counted_and_its_line_kept(tmp_path):
    """The kill god mode refuses is counted; the case's errors still list it, and the next case starts at none."""
    path = tmp_path / 'Papyrus.0.log'
    path.write_text('')
    log = tes4_cases.PapyrusLog(str(path))
    path.write_text('[x] error:  (00000014): is invulnerable and cannot be killed..\n[x] error: other\n')
    assert log.game_overs() == 1 and len(log.new_errors()) == 2 and log.game_overs() == 0


def test_a_cast_at_an_actor_is_aimed_at_it():
    """The player turns to the actor, down a slope too; a cast at a plain reference goes as the case faces it."""
    spots = {'GetPos x': 'GetPos: X >> 100.00', 'GetPos y': 'GetPos: Y >> 0.00', 'GetPos z': 'GetPos: Z >> -100.00'}

    class Slope(FakeBridge):
        """The player at the origin, every other reference east of it and lower."""

        def console(self, command, ref=None):
            """`GetPos` by reference; every other line is recorded and accepted."""
            if command in spots:
                return 'GetPos: >> 0.00' if ref == tes4_cases.PLAYER else spots[command]
            sent.append(command)
            return ''

    sent = []
    tes4_cases.console(Slope({}), 'player.cast 05000505 BaurusRef right', names())
    tes4_cases.console(Slope({}), 'player.cast 05000505 Cell_Door right', names())
    assert sent == ['player.setangle z 90.0', 'player.setangle x 45.0', 'player.cast 05000505 05000303 right',
                    'player.cast 05000505 05000404 right']


def test_a_move_onto_an_actor_lands_in_front_of_it():
    """The player never lands inside an actor; an offset the case names, and a move to a plain ref, stay as written."""
    bridge = FakeBridge({'GetAngle z': 'GetAngle: Z >> 90.00', 'player.moveto 05000303 80 0 0': '',
                         'player.moveto 05000303 0 0 9': '', 'player.moveto 05000404': ''})
    for line in ('player.moveto BaurusRef', 'player.moveto BaurusRef 0 0 9', 'player.moveto Cell_Door'):
        assert tes4_cases.run_body(bridge, line, names()) == '1'
    assert [ref for command, ref in bridge.sent if command == 'GetAngle z'] == [0x05000303]


def test_stepping_aside_leaves_the_line_of_fire():
    """Beside the target, square to the caster's line, on the side the player is on."""
    class Placed(FakeBridge):
        """Answers GetPos from each reference's spot."""

        def console(self, command, ref=None):
            """The coordinate asked for, else the table's output."""
            spots = {0x05000303: (100, 0), 0x05000404: (0, 0), 0x14: (50, side)}
            if command.startswith('GetPos '):
                return 'GetPos >> %.2f' % spots[ref]['xy'.index(command[-1])]
            return super().console(command, ref)

    for side, zero, landed in ((10, '0', 120), (-10, '-0', -120)):
        bridge = Placed({'player.moveto 05000303 %s %d 0' % (zero, landed): ''})
        assert tes4_cases.run_body(bridge, 'player.moveto BaurusRef aside Cell_Door', names()) == '1', bridge.sent


class LoadingBridge(FakeBridge):
    """Refuses its first `refusals` console lines with `code`, then answers from the table."""

    def __init__(self, answers, refusals, code):
        """`refusals` lines are refused with a BridgeError of `code` before any answer."""
        super().__init__(answers)
        self.refusals, self.code = refusals, code

    def console(self, command, ref=None):
        """Refuses while refusals remain, then the table's output."""
        if self.refusals:
            self.refusals -= 1
            raise tes4_cases.BridgeError('game did not process the request in time', self.code)
        return super().console(command, ref)


def test_a_line_refused_during_a_movie_is_offered_again(monkeypatch):
    """E_LOADING (loading screen, PlayBink) is retried until the game takes the line; other errors fail at once."""
    monkeypatch.setattr(tes4_cases.time, 'sleep', lambda seconds: None)
    bridge = LoadingBridge({'GetStage Tutorial': 'GetStage >> 65.00'}, 2, 'E_LOADING')
    assert tes4_cases.console(bridge, 'GetStage Tutorial', names()) == (True, 'GetStage >> 65.00')
    failing = LoadingBridge({'GetStage Tutorial': 'GetStage >> 65.00'}, 1, 'E_INTERNAL')
    ok, output = tes4_cases.console(failing, 'GetStage Tutorial', names())
    assert not ok and output.startswith('ERROR')


def test_load_order_puts_masters_first(tmp_path, monkeypatch):
    """A master listed after a plugin in Plugins.txt still takes the lower load index, as the engine sorts it."""
    listed = tmp_path / 'Plugins.txt'
    listed.write_text('# x\n*Plain.esp\n*Game.esm\n*Flagged.esp\n*Light.esp\nOff.esm\n', encoding='utf-8')
    flags = {'flagged.esp': tes4_cases.MASTER_FLAG, 'light.esp': tes4_cases.LIGHT_FLAG}
    monkeypatch.setattr(tes4_cases, 'header_flags', lambda name: flags.get(name, 0))
    order = tes4_cases.load_order(str(listed))
    assert order[len(tes4_cases.VANILLA_MASTERS):] == ['game.esm', 'flagged.esp', 'plain.esp']
