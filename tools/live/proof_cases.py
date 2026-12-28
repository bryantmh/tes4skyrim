"""Proof captured by a case run (`questtest`/`mwtest --proof T --phase P`): the repro is the case itself.

The runner hands the harness a `capture` line at each `shot`/`clip` step and, on an after run, when the step the
before failed at is done (`<prefix>SHOT_AT`); a failed case on a before run captures its failure moment and notes
the case and step in the manifest. Case step syntax:

    shot <name> [look <ref> [front|side|back|top] [dist]] [-- <what it shows>]
    clip <name> <seconds> [look <ref> ...] [-- <what it shows>]

See: docs/plans/e2e_blast_radius_and_proof.md#case-steps-shot-and-clip
"""
import json
import os

from tools.live import look, proof_capture, proof_store

#: The item name of the moment a case failed at, and of the same moment in the after run.
FAILED_STEP = 'main'
#: Frames per second of a case clip.
CLIP_FPS = 10.0


def shot_at(task: str, prefix: str) -> dict:
    """The env that makes the runner capture at the step the task's before failed at; {} when none is known."""
    manifest = proof_store.load(task)
    if manifest.get('case') is None or manifest.get('step') is None:
        return {}
    return {prefix + 'SHOT_AT': '%s\t%d' % (manifest['case'], manifest['step'])}


def split_shows(text: str) -> tuple:
    """`<words> -- <what it shows>` -> (words, shows)."""
    words, _, shows = text.partition(' -- ')
    return words.split(), shows.strip()


def capture(bridge, task: str, phase: str, fingerprint: str, line: dict) -> None:
    """Takes the frame or clip one `capture` line asks for into the task's proof folder; an after with no before, none."""
    words, shows = split_shows(line.get('what', ''))
    where = 'case %s step %d' % (line['in'], line['step'])
    if line['what'] == 'at_step':
        name, shows = FAILED_STEP, '%s (the step the before failed at)' % where
    else:
        name, shows = words[0], shows or where
    if phase == 'after' and 'before' not in proof_store.load(task).get('shots', {}).get(name, {}):
        return
    ref, view, dist = look.parse(words)
    framing = (int(ref, 16), view, dist) if ref else None
    if line['capture'] == 'clip':
        path = proof_store.item_path(task, phase, name, '.gif')
        proof_capture.clip(bridge, path, float(words[1]), CLIP_FPS, framing)
        source = 'clip'
    elif framing:
        path = proof_capture.framed(bridge, proof_store.item_path(task, phase, name), framing)
        source = 'case'
    else:
        path = proof_capture.frame(bridge, proof_store.item_path(task, phase, name))
        source = 'case'
    proof_store.record(task, phase, name, path, source=source, fingerprint=fingerprint, shows=shows)


def failed(bridge, task: str, fingerprint: str, line: dict) -> None:
    """A before run's failed case: captures the failure moment and keeps the case and step for the after run."""
    manifest = proof_store.load(task)
    manifest.update(case=line['case'], step=line.get('step'))
    proof_store.save(task, manifest)
    path = proof_capture.frame(bridge, proof_store.item_path(task, 'before', FAILED_STEP))
    proof_store.record(task, 'before', FAILED_STEP, path, source='case', fingerprint=fingerprint,
                       shows='case %s fails at step %s: %s' % (line['case'], line.get('step'), line.get('error', '')))


def capturing(respond, task: str, phase: str, fingerprint: str):
    """Wraps a game's `respond(bridge)` so the run also handles capture lines (and, before, the failure)."""
    def factory(bridge):
        """The line handler for one run."""
        inner = respond(bridge) if respond else None

        def reply(line: dict):
            """Captures what a capture line asks for; hands any other line to the game's own handler."""
            if 'capture' in line:
                capture(bridge, task, phase, fingerprint, line)
                return None
            if phase == 'before' and line.get('ok') is False:
                failed(bridge, task, fingerprint, line)
            return inner(line) if inner else None
        return reply
    return factory


def saving_shots(respond, folder: str):
    """Wraps a game's `respond(bridge)` so each `shot` step's frame lands in `folder`, with no proof task."""
    def factory(bridge):
        """The line handler for one run."""
        inner = respond(bridge) if respond else None

        def reply(line: dict):
            """Saves the frame a `shot` asks for; hands any other line to the game's own handler."""
            if line.get('capture') != 'shot' or line['what'] == 'at_step':
                return inner(line) if inner and 'capture' not in line else None
            words, _shows = split_shows(line['what'])
            ref, view, dist = look.parse(words)
            path = os.path.join(folder, words[0] + '.png')
            if ref:
                proof_capture.framed(bridge, path, (int(ref, 16), view, dist))
            else:
                proof_capture.frame(bridge, path)
            print('saved %s' % path)
            return None
        return reply
    return factory


def from_failure(results: str, case: str) -> dict:
    """The failure line of `case` in runner results file `results`; exits when it did not fail there."""
    with open(results, encoding='utf-8', errors='replace') as f:
        lines = [json.loads(text) for text in f if text.strip()]
    found = [line for line in lines if line.get('case') == case and not line.get('ok')]
    if not found:
        raise SystemExit('%s has no failure of case %r' % (results, case))
    return found[-1]