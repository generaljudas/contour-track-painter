"""Prepare Greece foliage off the editor thread and return it in bounded pages."""
import threading
import uuid

PAGE_SIZE = 16_000
_lock = threading.Lock()
_job = None


def start(stage, revision, *, imperial=False, manual=(), forest=False, pavement=False, stage_dressing=None,
          landmarks=None, manual_items=(), road_texture_width_m=None, wildshift_seed=None, wildshift_history=()):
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
    trial = None
    if wildshift_seed is not None:
        from wildshift import Profile, validate_history
        if pavement or imperial:
            raise ValueError('Wildshift is only available for Forest and Desert Gravel.')
        trial = Profile(wildshift_seed)
        validate_history(wildshift_history)
    elif wildshift_history:
        raise ValueError('Wildshift history requires a seed.')
    if landmarks is not None:
        from landmarks import manual_inputs, options
        from road_appearance import validate_width
        landmarks = options(landmarks,forest)
        validate_width(road_texture_width_m)
        if len(manual):
            raise ValueError('With landmarks, send manual_items instead of manual XY pairs.')
        manual_items = manual_inputs(manual_items)
        manual = np.asarray([(p['x'],p['y']) for p in manual_items],dtype=float)
    elif manual_items:
        raise ValueError('Pass manual XY pairs for a fill without landmarks.')
    global _job
    with _lock:
        if _job and _job['status'] == 'running':
            raise ValueError('Autofill is already running. Wait for it to finish.')
        job = dict(id=uuid.uuid4().hex, stage=stage, revision=revision, status='running',
                   far_away={'preset': 'forest_360' if forest else 'imperial_360' if imperial else 'elatia_360'},
                   message='Preparing Autofill…', abandoned=False)
        _job = job
        worker = threading.Thread(target=_generate,
            args=(route,job,imperial,manual,forest,pavement,stage_dressing,landmarks,manual_items,road_texture_width_m),
            kwargs=dict(trial=trial, history=tuple(wildshift_history)), daemon=True)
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


def _generate(route, job, imperial, manual, forest, pavement=False, stage_dressing=None,
              landmarks=None, manual_items=(), road_texture_width_m=None, *, original=None, kept=None, trial=None, history=()):
    def progress(message):
        with _lock:
            if job['abandoned']:
                raise _Abandoned
            job['message'] = message

    try:
        options = dict(trial=trial) if trial else {}
        if original is not None:
            result = original
        elif forest:
            from forest_fill import generate
            result = generate(route, progress=progress, manual=manual, pavement=pavement, **options)
        else:
            from greece_soft_fill import generate
            result = generate(route, progress=progress, imperial=imperial, manual=manual, **options)
        placements = result['placements']
        if pavement and original is None:
            from collections import Counter
            progress('Fitting the forest around guardrails and rally tape.')
            placements, stats = paved_clearance(route, placements, stage_dressing)
            result['stats'].update(stats, placed=len(placements),
                                   asset_counts=dict(Counter(p['asset'] for p in placements)))
        if landmarks is not None:
            from landmarks import enrich
            base = dict(result,placements=placements)
            job['_source'] = dict(route=route,imperial=imperial,manual=manual,forest=forest,pavement=pavement,
                                  stage_dressing=stage_dressing,manual_items=manual_items,
                                  road_texture_width_m=road_texture_width_m,original=base,trial=trial,history=history)
            job['_proposals'] = {}
            result = enrich(route,base,landmarks,forest=forest,pavement=pavement,imperial=imperial,
                            manual_items=manual_items,verge=road_texture_width_m,progress=progress,
                            kept=kept,proposals=job['_proposals'])
            placements = result['placements']
        if trial:
            from wildshift import inspect_route
            progress('Wildshift trial · checking repeated views…')
            result['stats']['wildshift'] = inspect_route(route, placements, trial.seed, history)
        update = dict(status='ready', message='Autofill is ready.', placements=placements,
                      total=len(placements), summary=result['stats'])
    except _Abandoned:
        update = None
    except Exception as exc:
        update = dict(status='error', message=str(exc) or type(exc).__name__)
    global _job
    with _lock:
        if job['abandoned']:
            if _job is job:
                _job = None
        elif update is not None:
            job.update(update)


def _find(identity):
    if _job is None or _job['id'] != identity or _job['abandoned']:
        raise ValueError('This Autofill session has ended. Start it again.')
    return _job


def _state(job):
    return {key: value for key, value in job.items() if key not in ('placements', 'abandoned', '_source', '_proposals')}


def status(identity):
    with _lock:
        return _state(_find(identity))


def remix(identity, settings, keep=()):
    """Reuse this session's original planting. Never layer new sites on an earlier result."""
    from landmarks import options
    from project import track
    global _job
    with _lock:
        prior = _find(identity)
        if prior['status']!='ready' or '_source' not in prior:
            raise ValueError('Wait for a complete fill made with landmarks.')
        source = prior['_source']
        spec = options(settings,source['forest'])
        if spec is None:
            raise ValueError('Choose a new landmark variation.')
        if (not isinstance(keep,(list,tuple))
                or not all(isinstance(k,str) and k in prior['_proposals'] for k in keep)
                or len(keep)!=len(set(keep))):
            raise ValueError('Keep only distinct site groups from the latest layout.')
        kept = {k:prior['_proposals'][k] for k in sorted(keep)}
        if kept and (spec['mode']!=prior['summary']['landmarks']['settings']['mode']
                     or any(g.kind not in spec['families'] for g in kept.values())):
            raise ValueError('Keep the same landmark mode and include the families of all pinned sites.')
        if track(prior['stage']).revision!=prior['revision']:
            raise ValueError('REVISION_CONFLICT: reopen the route before generating landmarks.')
        job = dict(id=uuid.uuid4().hex,stage=prior['stage'],revision=prior['revision'],status='running',
                   far_away=prior['far_away'], message='Finding another landmark layout…',abandoned=False)
        worker = threading.Thread(target=_generate,kwargs=dict(source,job=job,landmarks=spec,kept=kept),daemon=True)
        worker.start()
        _job = job
        return _state(job)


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
