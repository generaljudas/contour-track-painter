"""Prepare Greece foliage off the editor thread and return it in bounded pages."""
import threading
import uuid

PAGE_SIZE = 16_000
_lock = threading.Lock()
_job = None


def start(stage, revision, *, imperial=False, manual=(), forest=False, pavement=False, stage_dressing=None):
    import numpy as np
    from imported_track import is_imported
    from project import track

    if not isinstance(stage, str) or not is_imported(stage):
        raise ValueError('Autofill requires a full LiDAR track.')
    route = track(stage)
    if route.info.get('test_window'):
        raise ValueError('Autofill requires a full LiDAR track.')
    if revision != route.revision:
        raise ValueError('REVISION_CONFLICT: reopen the track before generating foliage.')

    manual = np.asarray(manual, dtype=float)
    valid = manual.shape == (0,) or (manual.ndim == 2 and manual.shape[1] == 2 and np.isfinite(manual).all())
    if type(imperial) is not bool or type(forest) is not bool or not valid:
        raise ValueError('Expected an Imperial flag and finite hand-painted XY positions.')
    if type(pavement) is not bool or (pavement and not forest):
        raise ValueError('Pavement requires Welsh Forest.')
    if pavement:
        from application import require_forest_pavement
        require_forest_pavement()
        from stage_dressing import validate
        validate(stage_dressing)
    if imperial and forest:
        raise ValueError('Choose either Welsh Forest or Imperial dunes.')
    global _job
    with _lock:
        if _job and _job['status'] == 'running':
            raise ValueError('Autofill is already running. Wait for it to finish.')
        job = dict(id=uuid.uuid4().hex, stage=stage, revision=revision, status='running',
                   message='Preparing Autofill…', abandoned=False)
        _job = job
        worker = threading.Thread(target=_generate, args=(route, job, imperial, manual, forest, pavement, stage_dressing), daemon=True)
        try:
            worker.start()
        except RuntimeError:
            _job = None
            raise
        return _state(job)


class _Abandoned(Exception):
    pass


def paved_clearance(route, generated, stage_dressing):
    """Called on freshly generated woodland, before merging the user's painting."""
    import forest_rails
    from new_stage_cook import paved_track
    from tape_planner import clear_for_tape

    track = paved_track(route)
    rails = forest_rails.plan(track)
    from munster_understory import clear_wheel_path
    planted = clear_wheel_path(track, generated)
    placed = forest_rails.clear(planted, rails)
    remaining = len(placed)
    if stage_dressing and stage_dressing['tape']:
        placed = clear_for_tape(track, placed, stage_dressing['density'], rails['reservations'])
    stats = dict(rail_runs=len(rails['reservations']), cleared_for_rails=len(planted)-remaining,
                 cleared_for_cuts=len(generated)-len(planted),
                 cleared_for_tape=remaining-len(placed))
    return placed, stats


def _generate(route, job, imperial, manual, forest, pavement=False, stage_dressing=None):
    def progress(message):
        with _lock:
            if job['abandoned']:
                raise _Abandoned
            job['message'] = message

    try:
        if forest:
            from forest_fill import generate
            result = generate(route, progress=progress, manual=manual, pavement=pavement)
        else:
            from greece_soft_fill import generate
            result = generate(route, progress=progress, imperial=imperial, manual=manual)
        placements = result['placements']
        if pavement:
            from collections import Counter
            progress('Fitting the forest around guardrails and rally tape.')
            placements, stats = paved_clearance(route, placements, stage_dressing)
            result['stats'].update(stats, placed=len(placements),
                                   asset_counts=dict(Counter(p['asset'] for p in placements)))
        update = dict(status='ready', message='Autofill is ready.', placements=placements,
                      total=len(placements), summary=result['stats'])
    except _Abandoned:
        update = None
    except Exception as exc:
        update = dict(status='error', message=str(exc) or type(exc).__name__)
    global _job
    with _lock:
        if job['abandoned']:
            _job = None
        elif update is not None:
            job.update(update)


def _find(identity):
    if _job is None or _job['id'] != identity or _job['abandoned']:
        raise ValueError('This Autofill session has ended. Start it again.')
    return _job


def _state(job):
    return {key: value for key, value in job.items() if key not in ('placements', 'abandoned')}


def status(identity):
    with _lock:
        return _state(_find(identity))


def page(identity, offset):
    with _lock:
        job = _find(identity)
        if job['status'] != 'ready':
            raise ValueError('Autofill is still preparing placements.')
        total = job['total']
        if type(offset) is not int or not 0 <= offset <= total:
            raise ValueError('Invalid placement offset.')
        end = min(offset + PAGE_SIZE, total)
        return dict(placements=job['placements'][offset:end], total=total,
                    next_offset=end if end < total else None)


def close(identity):
    global _job
    with _lock:
        # An editor navigation and the completed request may both close the job.
        if _job and _job['id'] == identity:
            if _job['status'] == 'running':
                _job['abandoned'] = True
            else:
                _job = None
    return {'closed': True}
