"""Step 3, Convert: the run, as lanes on a time axis, the selected lane's details, and the log.

A run is a list of lanes, each one step of one command (or one load-order action, or one task
done in this process). convert.py's phase banners move the running lane along, and each step's
sub-step lines move it through its sub-steps; a lane's bar is its real duration once done, and
its sub-steps' estimates (`eta`, from what the plugins hold, scaled by this run's measured speed)
while queued or running.
See: docs/commentary/core_gui.md#convert
"""

import re
import time

import version as version_info
from core.gui import disk, eta, native, runner
from core.gui.config import STEPS, step_names
from core.gui.tasks import REFRESHED, Task, Tasks
from core.gui.window import RAIL, model, paint_rail
from core.process_job import RC_CANCELLED
from output_layout import DATA_ROOT
from preflight import RC_MISSING_DEP

#: A step label without its number: "3. Meshes" -> "Meshes".
LABELS = {key: label.split(". ", 1)[-1] for key, _f, label, *_r in STEPS}
#: A skipped step's text, by whether the plugins still owe it.
SKIP_TEXT = {False: "Up to date, skipped", True: "Not selected, still owed"}
#: How convert.py says that another conversion holds the build queue.
WAITING_TEXT = "Waiting for the running heavy job to finish"
#: The same, as the window says it.
WAITING_SHOWN = "Waiting for another conversion to finish"
#: The most a run's measured speed may scale its remaining estimates, either way.
SPEED_LIMIT = 4.0
#: Seconds of on-time sub-steps the run's speed starts from, so it moves only with real evidence.
SPEED_PRIOR = 30.0
#: A running sub-step's progress rate counts once 1/PROGRESS_MIN of its count is done.
PROGRESS_MIN = 50
#: A progress line: "  123/4567 ..." as the mesh, navmesh and other batches print it, "...: 5% (12.0/572.0 MB)" a download.
PROGRESS_RE = re.compile(r"^\s*(?:\S.*% \()?(\d+)(?:\.\d+)?/(\d+)\b")
#: A running sub-step past its estimate still ends at least this many seconds after now...
OVERRUN_MIN = 5.0
#: ...or this share of the time it has run, whichever is longer: it is still running.
OVERRUN_SHARE = 0.1
#: Log lines kept on screen; the run log on disk has every line.
LOG_SHOWN = 500
#: How often the timeline is redrawn while running, in seconds.
PAINT_EVERY = 0.25
#: Pixels the running bar's stripes move each redraw, and the stripes' period.
STRIPE_STEP, STRIPE_PERIOD = 2, 16
#: Step key -> what the step does, as its detail card says it.
DESCRIPTIONS = {key: text for key, _f, _l, text, *_r in STEPS}


#: How a lane may end -> its name on screen and its pill's tone; those of `ENDED` ran, for `Lane.took` seconds.
LANE_ENDS = {"done": ("Done", "good"), "stopped": ("Stopped", "bad"), "unrun": ("Not started", "idle")}
ENDED = ("done", "stopped")


class Sub:
    """One sub-step of one plugin in a lane, with the log line it starts at; one without a `plugin` has no estimate."""

    __slots__ = ("plugin", "name", "estimate", "pattern", "start", "end", "progress", "cached")

    def __init__(self, plugin, name: str, estimate: float, marker, cached: bool = False):
        """Not started; `marker`: its first line's regex (None: its step's start); `cached`: estimated from a cache."""
        self.plugin, self.name, self.estimate, self.cached = plugin, name, estimate, cached
        self.pattern = re.compile(marker) if marker else None
        self.start = self.end = self.progress = None

    def took(self) -> float:
        """Seconds it ran (0 when it never did)."""
        return (self.end - self.start) if self.start is not None and self.end is not None else 0.0

    def paced(self, now: float):
        """Seconds still to run by its `done/total` rate; None until that counts."""
        if self.progress is None:
            return None
        t0, d0, done, total = self.progress
        return (now - t0) * (total - done) / (done - d0) if done - d0 >= max(1, total // PROGRESS_MIN) and now > t0 else None

    def left(self, now: float, speed: float) -> float:
        """Seconds still to run: from its `done/total` rate once that counts, else its estimate; past either, the
        overrun margin, since it is still running."""
        ran, left = now - self.start, self.paced(now)
        if left is None:
            left = self.estimate * speed - ran
        return max(left, OVERRUN_MIN, OVERRUN_SHARE * ran)

    def delay(self, seconds: float) -> None:
        """Count `seconds` just passed as waiting, not as running."""
        self.start += seconds
        if self.progress is not None:
            self.progress = (self.progress[0] + seconds, *self.progress[1:])


class Lane:
    """One step of one command (or one action, or one task), as its sub-steps."""

    __slots__ = ("label", "sub", "cmd", "step", "plugins", "size", "subs", "cur", "start", "end", "state")

    def __init__(self, label, sub, cmd, step, plugins, size=None):
        """Queued, without a time until `plan`; `size()` gives the bytes of a lane that is one download."""
        self.label, self.sub, self.cmd, self.step, self.plugins, self.size = label, sub, cmd, step, plugins, size
        self.subs = [Sub(None, "", 0.0, None)]
        self.cur = 0
        self.start = self.end = None
        self.state = "idle"

    @property
    def estimate(self):
        """Estimated seconds over every sub-step, or None before `eta` has given any."""
        return None if self.subs[0].plugin is None else sum(s.estimate for s in self.subs)

    def plan(self, subs: list, now: float) -> None:
        """Take `eta`'s sub-steps [`Sub`'s arguments]; a running lane starts on the first."""
        if not subs:
            return
        self.subs, self.cur = [Sub(*s) for s in subs], 0
        if self.state != "idle":
            self.subs[0].start = self.start
        if self.state in ENDED:
            self.subs[0].end = self.end

    def delay(self, seconds: float) -> None:
        """Count `seconds` just passed as waiting: the running lane and its sub-step begin that much later."""
        self.start += seconds
        self.current().delay(seconds)

    def took(self) -> float:
        """Seconds a finished lane ran."""
        return self.end - self.start

    def current(self) -> Sub:
        """The running sub-step (the last one once done)."""
        return self.subs[self.cur]

    def begin(self, now: float) -> None:
        """Start running, on the first sub-step."""
        self.state, self.start, self.cur = "run", now, 0
        self.subs[0].start = now

    def halt(self, now: float) -> None:
        """The run failed or was cancelled: the running lane stopped here, a queued one never starts."""
        if self.state == "run":
            self.state, self.end, self.current().end = "stopped", now, now
        elif self.state == "idle":
            self.state = "unrun"

    def observe(self, line: str, now: float) -> list:
        """Move to the sub-step `line` starts, if any; the sub-steps that finished."""
        here = self.current().plugin
        for j in range(self.cur + 1, len(self.subs)):
            sub = self.subs[j]
            starts = (line.startswith(f"[{sub.plugin}] ") if sub.plugin != here
                      else sub.pattern is not None and sub.pattern.search(line))
            if starts:
                return self._move(j, now)
        return []

    def _move(self, j: int, now: float) -> list:
        """Close the running sub-step and those skipped over; start sub-step `j`."""
        done = self.subs[self.cur]
        done.end = now
        for sub in self.subs[self.cur + 1:j]:
            sub.start = sub.end = now
        self.cur, self.subs[j].start = j, now
        return [done]

    def finish(self, now: float) -> Sub:
        """The lane ended: its running sub-step closes, the rest never ran."""
        self.state, self.end = "done", now
        last = self.current()
        last.end = now
        for sub in self.subs[self.cur + 1:]:
            sub.start = sub.end = now
        return last

    def report(self, done: int, total: int, now: float) -> None:
        """A `done/total` progress line for the running sub-step; a new total starts a new count."""
        sub = self.current()
        if sub.progress is None or sub.progress[3] != total:
            sub.progress = (now, done, done, total)
        else:
            sub.progress = (*sub.progress[:2], done, total)

    def length(self, now: float, speed: float) -> float:
        """Seconds the lane runs: real once ended, none when it never started; queued, its sub-steps' estimates; running, what it has run, what
        its running sub-step still needs (never nothing) and the later sub-steps. `speed` is this run's
        actual/estimated so far."""
        if self.state in ENDED:
            return self.took()
        if self.state == "unrun":
            return 0.0
        later = sum(s.estimate for s in self.subs[self.cur + 1:]) * speed
        if self.state == "idle":
            return self.subs[self.cur].estimate * speed + later
        return now - self.start + self.current().left(now, speed) + later


def lane_plan(lane: Lane, workers: int, session=None) -> list:
    """A conversion lane's sub-steps [`Sub`'s arguments] from what its plugins hold (`eta.IDLE_SECONDS` for a plugin
    with nothing the step works on); [] for a lane that never runs. Create LOD's lane is timed from `session`'s LOD
    choice, another load-order action's by its last run, a download by its size."""
    if lane.size is not None:
        return [(eta.INTERNET, eta.DOWNLOAD_SUBSTEP, eta.download_seconds(lane.size()), None)]
    if lane.step == eta.LOD_STEP:
        chosen = session.selection
        return [(lane.label, name, seconds, None)
                for name, seconds in eta.lod_plan(set(chosen.lod_worldspaces), chosen.lod_from)]
    if lane.cmd is None:
        return []
    if not lane.plugins:
        return [(lane.label, "", eta.action_seconds(lane.step), None)]
    subs, markers = [], dict(eta.SUBSTEPS.get(lane.step, ()))
    for plugin in lane.plugins:
        plan = eta.plugin_plan(plugin, [lane.step], workers).get(lane.step)
        subs += [(plugin, name, seconds, markers.get(name), eta.is_cached(plugin, lane.step, name))
                 for name, seconds in plan or ()] or [(plugin, "", eta.IDLE_SECONDS, None)]
    return subs


def _readable_plan(lane: Lane, workers: int, session) -> list:
    """`lane_plan`; a lane whose source cannot be opened ends at once with that error, and is timed so."""
    try:
        return lane_plan(lane, workers, session)
    except OSError:
        return [(lane.label, "", eta.IDLE_SECONDS, None)]


def estimates(lanes: list, workers: int, session=None) -> list:
    """Each lane's `lane_plan`, the last of each command also timing the pack (worker thread).

    See: docs/commentary/core_gui.md#run-estimates
    """
    last = {lane.cmd: lane for lane in lanes if lane.cmd is not None}
    plans = [(lane, _readable_plan(lane, workers, session)) for lane in lanes]
    return [plan + pack_plan(lane) if plan and last.get(lane.cmd) is lane else plan for lane, plan in plans]


def pack_plan(lane: Lane) -> list:
    """The pack sub-steps [(plugin, name, seconds, marker)] ending a command whose last lane is `lane`."""
    if lane.step not in eta.PACKING_STEPS:
        return []
    timed = [(plugin, eta.pack_seconds(plugin)) for plugin in lane.plugins]
    return [(plugin, eta.PACK_SUBSTEP, seconds, eta.PACK_MARKER) for plugin, seconds in timed if seconds]


def about(seconds: float) -> str:
    """An estimate as shown, never less than a second."""
    return f"~{runner.format_elapsed(max(1.0, seconds))}"


def bar_text(lane: Lane, span: tuple) -> tuple:
    """(text inside a lane's bar, shorter text when that does not fit): the running sub-step and its count, the
    queued estimate, a finished lane's time."""
    if lane.state in LANE_ENDS:
        return ("" if lane.state == "unrun" else runner.format_elapsed(span[1] - span[0])), ""
    if lane.state == "idle":
        return ("Queued" if lane.estimate is None else f"Queued · {about(lane.estimate)}"), "Queued"
    sub = lane.current()
    count = f" · {sub.progress[2]}/{sub.progress[3]}" if sub.progress else ""
    many = len({s.plugin for s in lane.subs}) > 1
    return (sub.name or "Running") + (f" · {sub.plugin}" if many and sub.plugin else "") + count, "Running"


def substep_rows(lane: Lane, now: float) -> list:
    """The detail card's row per sub-step (summed over the lane's plugins, in run order): its time once run, the
    running one's time so far against its estimate, the rest's estimates."""
    order, took, est, running = [], {}, {}, None
    for i, sub in enumerate(lane.subs):
        if sub.plugin is None or not sub.name:
            continue
        if sub.name not in est:
            order.append(sub.name)
        est[sub.name] = est.get(sub.name, 0.0) + sub.estimate
        took[sub.name] = took.get(sub.name, 0.0) + sub.took()
        if lane.state == "run" and i == lane.cur:
            running, took[sub.name] = sub.name, took[sub.name] + now - sub.start
    rows = []
    for name in order:
        if name == running:
            value = f"{runner.format_elapsed(took[name])} of {about(est[name])}"
        elif took[name] or lane.state == "done":
            value = runner.format_elapsed(took[name])
        else:
            value = about(est[name])
        rows.append({"k": ("• " if name == running else "") + name, "v": value})
    return rows


class RunView:
    """The Convert screen and the one run it shows."""

    def __init__(self, ctx):
        """Nothing has run yet."""
        self.ctx = ctx
        self.job = None
        self.cmd_now = None
        self.lanes = []
        self.lines, self.total, self.pushed = [], 0, 0
        self.log_rows = model([])
        self.stripe = 0
        self.sink = runner.RunLogSink()
        self.title = ""
        self.started = 0.0
        self.waiting = None
        self.shown_frac = 0.0
        self.planned = False
        self.finished_at = None
        self.selected = 0
        self.after = None
        self.on_success = {}
        self.code = None
        self.painted = 0.0
        self.last_stamp = {}
        self.again = None
        self.log_path = None
        self.tasks = Tasks(ctx, self)
        ui = ctx.ui
        ui.cancel_run = self.cancel
        ui.run_again = lambda: self.again() if self.again and not self.busy() else None
        ui.select_lane = self._select
        ui.clear_log = self._clear
        ui.open_run_log = self._open_log
        ui.log_caught_up = self._push_log
        ui.copy_log = self._copy
        ui.log_lines = self.log_rows

    def busy(self) -> bool:
        """True while a run is going."""
        return self.job is not None and self.code is None

    def start_conversion(self, groups: list, name: str, new_plugins=frozenset(), listed=None,
                         owed=frozenset()) -> None:
        """Convert each group (plugins owing the same steps) in its own convert.py; only the steps in `listed` (all
        when None) show as skipped lanes, those in `owed` marked as still owed."""
        lanes, cmds = [], []
        for i, (plugins, steps, two_sided) in enumerate(groups):
            cmds.append(runner.convert_cmd(self.ctx.session, plugins, steps, two_sided))
            sub = ", ".join(plugins[:2]) + (f" +{len(plugins) - 2}" if len(plugins) > 2 else "")
            lanes += [Lane(LABELS[s], sub, i, s, plugins) for s in steps]
        if len(groups) == 1:
            lanes += [Lane(LABELS[k], SKIP_TEXT[k in owed], None, k, []) for k, *_ in STEPS
                      if k not in groups[0][1] and (listed is None or k in listed)]
        plugins = [p for g in groups for p in g[0]]
        verb = "Converting" if set(plugins) <= set(new_plugins) else "Updating"
        self._begin(f"{verb} {', '.join(plugins[:3])}" + (f" and {len(plugins) - 3} more" if len(plugins) > 3 else ""),
                    lanes, runner.Run(cmds, {}, RC_MISSING_DEP), {"File": ", ".join(plugins), "Command": "Convert",
                     "Steps": step_names(sorted({s for g in groups for s in g[1]}, key=[k for k, *_ in STEPS].index))})
        self.again = lambda: self.start_conversion(groups, name, new_plugins, listed, owed)

    def _estimated(self, lanes: list, found: list) -> None:
        """Give each lane its sub-steps, if this run is still the one on screen."""
        if lanes is self.lanes:
            now, self.planned = time.monotonic(), True
            for lane, subs in zip(lanes, found):
                lane.plan(subs, now)
            self.paint(force=True)

    def start_commands(self, items: list, title: str, on_success=None) -> None:
        """Run commands one after another: `items` is [(label, argv, key, plugins it converts or absent)]; items sharing
        one argv are that command's steps."""
        cmds, lanes = [], []
        for label, argv, key, *plugins in items:
            if not cmds or cmds[-1] is not argv:
                cmds.append(argv)
            lanes.append(Lane(label, "", len(cmds) - 1, key, plugins[0] if plugins else []))
        self.on_success = on_success or {}
        self._begin(title, lanes, runner.Run(cmds, {}, RC_MISSING_DEP), {"Command": title})
        self.again = lambda: self.start_commands(items, title, on_success)

    def start_task(self, title: str, fn, done=None) -> None:
        """Run `fn(log)` in this process beside the pages; `done(result)` follows on success."""
        self.tasks.submit(title, fn, done)

    def start_shown_task(self, title: str, fn, done=None, key=None, size=None) -> None:
        """Run `fn(log)` in this process as a run on the Convert page, timed as the action `key` or as a download of
        `size()` bytes; `done(result)` follows on success."""
        task = Task(fn)
        self.after = (lambda: done(task.result)) if done else None
        self._begin(title, [Lane(title, "", 0, key, [], size)], task, {"Command": title})
        self.again = None

    def _begin(self, title: str, lanes: list, job, header: dict) -> None:
        """Show the new run and start it."""
        if self.busy():
            return
        if self.tasks.active():
            self.ctx.toast(f"Wait for {self.tasks.title} to finish")
            return
        self.title, self.lanes = title, lanes
        self._clear()
        self.selected = next((i for i, lane in enumerate(lanes) if lane.cmd is not None), 0)
        self.sink.begin(header, DATA_ROOT / "logs")
        if isinstance(job, runner.Run):
            job.env = runner.run_env(self.ctx.session, self.sink)
        self.job, self.code, self.finished_at = job, None, None
        self.waiting, self.shown_frac, self.planned = None, 0.0, False
        self.started = time.monotonic()
        self._log(f"{title} · {self.ctx.session.worker_count()} workers")
        job.start()
        self.ctx.ui.running = True
        self.ctx.ui.run_done = False
        self._aim_next(self.ctx.ui.view)
        self.ctx.go("convert")
        self.paint(force=True)
        session, workers = self.ctx.session, self.ctx.session.worker_count()
        self.ctx.work(lambda: estimates(lanes, workers, session), lambda found: self._estimated(lanes, found), counted=False)

    def _aim_next(self, origin: str) -> None:
        """Point the finished run's button at the rail step after `origin`; a run started here keeps its aim."""
        steps = [step for step in RAIL if step[0] != "convert"]
        index = next((i for i, (key, _title) in enumerate(steps) if key == origin), None)
        if index is None:
            return
        key, title = steps[min(index + 1, len(steps) - 1)]
        self.ctx.ui.next_view = key
        self.ctx.ui.next_text = f"{'Back to' if key == origin else 'Next:'} {title.lower()}"

    def tick(self) -> None:
        """Take the quiet jobs' and the run's events and redraw (called on the UI thread)."""
        self.tasks.tick()
        if self.job is None:
            return
        while not self.job.events.empty():
            self._event(*self.job.events.get_nowait())
        if self.code is None:
            self._hold(time.monotonic())
            self.paint()

    def _hold(self, now: float) -> None:
        """While another conversion holds the build queue, the time since the last look is nobody's running time."""
        if self.waiting is not None:
            running = self._running()
            if running is not None:
                running.delay(now - self.waiting)
            self.waiting = now

    def _queue_line(self, line: str) -> None:
        """The queue's own line starts the wait; any other line ends it."""
        now = time.monotonic()
        self._hold(now)
        self.waiting = now if line.lstrip().startswith(WAITING_TEXT) else None

    def _event(self, kind: str, value) -> None:
        """One event from the run."""
        if kind == "cmd":
            self.cmd_now = value
            self._advance(next((i for i, lane in enumerate(self.lanes) if lane.cmd == value), None))
        elif kind == "line":
            self._queue_line(value)
            self._phase(runner.phase_step(value))
            self._substep(value)
            self._log(value)
        else:
            self._finish(value)

    def _phase(self, step) -> None:
        """A phase banner: move to that step's queued lane in the running command; any other line changes nothing."""
        if step is None or getattr(self._running(), "step", None) == step:
            return
        index = next((i for i, lane in enumerate(self.lanes) if lane.cmd == self.cmd_now and lane.step == step
                      and lane.state == "idle"), None)
        if index is not None:
            self._advance(index)

    def _substep(self, line: str) -> None:
        """A sub-step's first line moves the running lane to it; a `done/total` line moves its progress."""
        running = self._running()
        if running is None:
            return
        now = time.monotonic()
        for sub in running.observe(line, now):
            self._learn(running, sub)
        hit = PROGRESS_RE.match(line)
        if hit and int(hit.group(2)) > 0:
            running.report(int(hit.group(1)), int(hit.group(2)), now)

    @staticmethod
    def _learn(lane: Lane, sub: Sub) -> None:
        """A sub-step or load-order action finished: this computer's times for it learn from it."""
        if sub.name in (eta.DOWNLOAD_SUBSTEP, eta.NAVMESH_DOWNLOAD):
            eta.learn(eta.DOWNLOAD_STEP, eta.DOWNLOAD_SUBSTEP, sub.estimate, sub.took(), eta.INTERNET)
        elif sub.plugin is not None and sub.name:
            step = eta.PACK_STEP if sub.name == eta.PACK_SUBSTEP else lane.step
            plugin = sub.plugin if lane.plugins else ""
            eta.learn(step, sub.name, sub.estimate, sub.took(), plugin, sub.cached)
        elif lane.step and not lane.plugins:
            eta.learn_action(lane.step, sub.took())

    def _running(self):
        """The running lane, or None."""
        return next((lane for lane in self.lanes if lane.state == "run"), None)

    def _advance(self, index) -> None:
        """Close the running lane and start lane `index`."""
        now = time.monotonic()
        running = self._running()
        if running is not None:
            self._learn(running, running.finish(now))
        if index is not None:
            self.lanes[index].begin(now)

    def _log(self, line: str) -> None:
        """Classify, keep and record one log line; only the last LOG_SHOWN or more are kept here."""
        tag = self.sink.take(line)
        self.lines.append({"text": line, "tag": tag or ""})
        self.total += 1
        if len(self.lines) > 2 * LOG_SHOWN:
            del self.lines[:-LOG_SHOWN]

    def _finish(self, code: int) -> None:
        """The run ended: verdict, error summary, records, and the other screens refreshed."""
        self.code, self.waiting = code, None
        if code == 0:
            self._advance(None)
        else:
            for lane in self.lanes:
                lane.halt(time.monotonic())
        self.finished_at = time.monotonic()
        self._log("")
        self._log(runner.verdict_line(code, RC_MISSING_DEP))
        if code not in (0, RC_CANCELLED):
            for line in (*runner.error_summary(self.sink), disk.full_text(self.ctx.session.out_root())):
                self._log(line)
        self.log_path = self.sink.path()
        self.sink.end(f"EXIT: {'OK' if code == 0 else 'ERRORS'}")
        if code == 0:
            self._succeeded()
        self.ctx.ui.running = False
        self.ctx.ui.run_done = code == 0
        self.ctx.toast("Done" if code == 0 else "Cancelled" if code == RC_CANCELLED else "Finished with errors")
        self.paint(force=True)
        self.ctx.session.selection.steps = None
        for name in REFRESHED:
            self.ctx.screens[name].run_finished()
        self.tasks.resume()

    def _succeeded(self) -> None:
        """Record finished load-order actions and run whatever follows a task."""
        for lane in self.lanes:
            key = lane.step
            if key in self.on_success:
                self.on_success[key]()
        if self.after is not None:
            after, self.after = self.after, None
            after()

    def cancel(self) -> None:
        """Stop the run after the current file; finished steps are kept."""
        if self.busy():
            self.job.cancel()
            self._log("Cancelling: stopping the running processes…")


    def _speed(self) -> float:
        """This run's actual time over the estimate, across its finished sub-steps of LEARN_MIN seconds or more,
        with SPEED_PRIOR seconds of on-time evidence so one early sub-step cannot swing it (1.0 before any)."""
        done = [sub for lane in self.lanes for sub in lane.subs if sub.plugin is not None and sub.end is not None
                and sub.estimate > 0 and sub.took() > 0 and max(sub.estimate, sub.took()) >= eta.LEARN_MIN]
        ratio = (sum(sub.took() for sub in done) + SPEED_PRIOR) / (sum(sub.estimate for sub in done) + SPEED_PRIOR)
        return min(SPEED_LIMIT, max(1 / SPEED_LIMIT, ratio))

    def _times(self, now: float) -> list:
        """(start, end) in seconds from the run's start for each lane; queued lanes follow the last one, never
        starting before now."""
        speed, clock = self._speed(), now - self.started
        cursor, out = clock, []
        for lane in self.lanes:
            if lane.cmd is None:
                out.append((0.0, 0.0))
                continue
            start = lane.start - self.started if lane.start is not None else cursor
            end = start + lane.length(now, speed)
            cursor = max(cursor, end)
            out.append((start, end))
        return out

    def paint(self, force: bool = False) -> None:
        """Redraw the timeline, the progress, the details and the log."""
        now = time.monotonic()
        if not force and now - self.painted < PAINT_EVERY:
            return
        self.painted = now
        ui = self.ctx.ui
        clock = self.finished_at or now
        spans = self._times(clock)
        total = max([end for _s, end in spans] + [1.0])
        ui.lanes = model(self._lane_row(i, lane, span, total) for i, (lane, span) in enumerate(zip(self.lanes, spans)))
        known = self.code is not None or self.planned
        ui.ticks = model(self._ticks(total) if known else [])
        elapsed = clock - self.started
        ui.now_pos = min(1.0, elapsed / total)
        ui.now_label = runner.format_elapsed(elapsed)
        self.stripe = (self.stripe + STRIPE_STEP) % STRIPE_PERIOD if self.code is None else 0
        ui.stripe_phase = self.stripe
        self.shown_frac = 1.0 if self.code == 0 else max(self.shown_frac, elapsed / total if known else 0.0)
        ui.run_frac = self.shown_frac
        left = "" if self.code is not None or not known else (
            f"bout {runner.format_elapsed(max(0.0, total - elapsed))} "
            + ("left" if self.waiting is None else "once it starts"))
        ui.run_title = self.title
        ui.run_time = (f"Finished in {runner.format_elapsed(elapsed)}" if self.code is not None
                       else runner.format_elapsed(elapsed) + (f" · a{left}" if left else ""))
        ui.workers_text = f"{self.ctx.session.worker_count()} workers"
        ui.skipped = ""
        ui.status_step = self._status()
        ui.status_elapsed = runner.format_elapsed(elapsed)
        ui.status_left = f"A{left}" if left else ""
        self._push_log()
        self._paint_detail()
        paint_rail(self.ctx)

    def _lane_row(self, i: int, lane: Lane, span: tuple, total: float) -> dict:
        """One lane as the timeline draws it."""
        full, short = (WAITING_SHOWN, "Waiting") if lane.state == "run" and self.waiting is not None else bar_text(lane, span)
        return {"label": lane.label, "sub": self._sub(lane, span), "start": span[0] / total, "end": span[1] / total,
                "state": "skip" if lane.cmd is None else lane.state, "selected": i == self.selected,
                "done_mark": lane.state == "done", "bar_text": full, "bar_short": short}

    def _sub(self, lane, span) -> str:
        """The line under a lane's name."""
        if lane.cmd is None:
            return lane.sub
        if lane.state == "done":
            took = runner.format_elapsed(span[1] - span[0])
            return f"{lane.sub} · {took}" if lane.sub else took
        if lane.state in LANE_ENDS:
            return LANE_ENDS[lane.state][0]
        if lane.state == "run" and self.waiting is not None:
            return "Waiting"
        if lane.state == "run":
            name = lane.current().name or lane.sub
            return "Running" + (f" · {name}" if name else "")
        return "Queued" + ("" if lane.estimate is None else f" · {about(lane.estimate)}") + (
            f" · {lane.sub}" if lane.sub else "")

    @staticmethod
    def _ticks(total: float) -> list:
        """Four or five evenly spaced labels on the time axis."""
        steps = (10, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200)
        every = next((s for s in steps if total / s <= 6), 14400)
        return [{"pos": t / total, "label": runner.format_elapsed(t)} for t in range(0, int(total) + 1, every)]

    def _status(self) -> str:
        """The status line's step."""
        if self.code is None:
            running = self._running()
            if running is None:
                return "Starting…"
            if self.waiting is not None:
                return WAITING_SHOWN
            name = running.current().name
            return f"Running · {running.label}" + (f" · {name}" if name else "")
        return "Done" if self.code == 0 else "Cancelled" if self.code == RC_CANCELLED else "Finished with errors"

    def _paint_detail(self) -> None:
        """The selected lane's card: its plugins, time so far or taken, estimate, and each sub-step."""
        ui = self.ctx.ui
        if not self.lanes:
            return
        lane = self.lanes[self.selected]
        states = {**LANE_ENDS, "run": ("Running", "run") if self.waiting is None else ("Waiting", "idle"),
                  "idle": ("Queued", "idle")}
        ui.detail_title = lane.label
        ui.detail_status, ui.detail_tone = ("Skipped", "idle") if lane.cmd is None else states[lane.state]
        ui.detail_text = DESCRIPTIONS.get(lane.step, "") if lane.step else ""
        now = self.finished_at or time.monotonic()
        rows = [{"k": "Plugins", "v": ", ".join(lane.plugins)}] if lane.plugins else []
        if lane.state in ENDED:
            rows.append({"k": "Took", "v": runner.format_elapsed(lane.took())})
        elif lane.state == "run":
            rows.append({"k": "So far", "v": runner.format_elapsed(now - lane.start)})
        if lane.estimate is not None:
            rows.append({"k": "Estimated", "v": about(lane.estimate)})
        ui.detail_rows = model(rows + substep_rows(lane, now))

    def _select(self, index: int) -> None:
        """Show one lane's details."""
        self.selected = index
        self.paint(force=True)

    def _push_log(self) -> None:
        """Show new lines, unless the reader has scrolled up (they wait until the view is back at its end); the
        list keeps the last LOG_SHOWN, added and dropped a row at a time so Slint lays out only what changed."""
        fresh = self.total - self.pushed
        if not self.ctx.ui.log_follow or not fresh:
            return
        if fresh >= LOG_SHOWN:
            del self.log_rows[:]
            fresh = LOG_SHOWN
        for row in self.lines[-fresh:]:
            self.log_rows.append(row)
        if len(self.log_rows) > LOG_SHOWN:
            del self.log_rows[:len(self.log_rows) - LOG_SHOWN]
        self.pushed = self.total

    def _copy(self) -> None:
        """Hand the log lines on screen to the Copy button, as one text."""
        self.ctx.ui.log_copy = chr(10).join(row["text"] for row in self.log_rows)

    def _clear(self) -> None:
        """Empty the log on screen; the run log on disk is untouched."""
        self.lines, self.total, self.pushed = [], 0, 0
        del self.log_rows[:]
        self.ctx.ui.log_follow = True

    def _open_log(self) -> None:
        """Open the run's log file (or the logs folder)."""
        path = self.sink.path() or self.log_path
        native.open_path(str(path) if path else str(DATA_ROOT / "logs"))

    def rail_state(self) -> tuple:
        """(state, summary) for the rail."""
        if self.job is None:
            return "idle", "Nothing running"
        if self.code is None:
            timed = [lane for lane in self.lanes if lane.cmd is not None]
            done = sum(1 for lane in timed if lane.state == "done")
            return "active", f"Running · {done} of {len(timed)}"
        return ("done", "Finished") if self.code == 0 else ("warn", "Stopped")

    def record_global(self, key: str) -> None:
        """Remember that a load-order action finished, so it reads as up to date."""
        try:
            self.last_stamp[key] = runner.global_stamp(self.ctx.session, key)
            version_info.record_step_run(key, None)
        except Exception:
            pass
