"""Choose and validate a frame-addressed multicamera sequence. All intervals are half open."""
import math
from bisect import bisect_right

import numpy as np

FORMAT = 'contour-switch/1'
PROJECT = 'contour-multicam/1'


def initial(rows, costs, frames, fps, pace=2.5):
    """Bounded search over likely edit points. Prefer full coverage, clean images and varied views."""
    if type(pace) not in (int, float) or not math.isfinite(pace) or not .5 <= pace <= 30:
        raise ValueError('Set the target shot length between 0.5 and 30 seconds.')
    target = round(fps*pace)
    step = max(1, round(target/10))
    points = set(range(0, frames, step)) | {frames}
    for row in rows:
        points.update([row['first'], row['stop']])
    points = sorted(points)
    # Optimize length on an edit grid. Refine locally at individual frame resolution.
    integrals = [np.r_[0., np.cumsum(c)] for c in costs]
    paths = {0: [(0., ())]}
    for pos, start in enumerate(points[:-1]):
        paths_here = paths.pop(start, [])
        if not paths_here:
            continue
        best = []
        seen = set()
        for score, path in sorted(paths_here):
            pair = tuple(k for _, k in path[-2:])
            if pair not in seen:
                best.append((score, path))
                seen.add(pair)
            if len(best) >= 12:
                break
        ends = points[pos+1:bisect_right(points, start + round(target*1.6))]
        for k, row in enumerate(rows):
            at = start-row['first']
            if at < 0 or start >= row['stop']:
                continue
            def penalty(candidate, k=k, row=row):
                score, path = candidate
                previous = [q for _, q in path[-4:][::-1]]
                if previous:
                    if previous[0] == k:
                        score += .95
                    elif rows[previous[0]]['role'].lower() == row['role'].lower():
                        score += .08
                    if k in previous[1:]:
                        score += (.36, .20, .07)[previous[1:].index(k)]
                elif row['role'].lower() in ('tv', 'trackside', 'crane'):
                    score -= .18
                return score
            winner = min(best, key=penalty)
            entry = penalty(winner)
            for end in ends:
                if end > row['stop']:
                    break
                length = (end-start)/target
                rhythm = (length-1)**2 * 1.4 + max(0., .45-length)*2
                quality = float(integrals[k][end-row['first']] - integrals[k][at])/fps
                uncertainty = max(0., row['p95_ms']-12)/110 * length
                paths.setdefault(end, []).append((entry+rhythm+quality+uncertainty, winner[1]+((start, k),)))
    if not paths.get(frames):
        raise ValueError('Cannot cover the complete edit. Include a continuous master.')
    _, path = min(paths[frames])
    cuts = []
    for at, k in path:
        if not cuts or cuts[-1]['camera'] != k+1:
            cuts.append({'frame': at, 'camera': k+1})
    for i in range(1, len(cuts)):
        at = cuts[i]['frame']
        left, right = cuts[i-1]['camera']-1, cuts[i]['camera']-1
        lo = max(at-step, cuts[i-1]['frame']+1, rows[right]['first'])
        hi = min(at+step, rows[left]['stop'], cuts[i+1]['frame']-1 if i+1 < len(cuts) else frames-1)
        def edge(j, at=at, left=left, right=right):
            a, b = j-rows[left]['first'], j-rows[right]['first']
            return (float(integrals[left][a]-integrals[right][b])
                    + .04*abs(at-j) + costs[left][a-1]+costs[right][b])
        cuts[i]['frame'] = min(range(lo, hi+1), key=edge)
    return cuts


def edit(project, cuts):
    return {'format': FORMAT, 'project': project['id'], 'in': 0, 'out': project['frames'],
            'sound': bool(project['audio']), 'cuts': cuts}


def validate(project, decision):
    """Reject missing coverage, spliced projects, out-of-range trims and stale frame assignments."""
    if (not isinstance(project, dict) or project.get('format') != PROJECT or not project.get('id')
            or not isinstance(decision, dict) or decision.get('format') != FORMAT
            or decision.get('project') != project['id']):
        raise ValueError('Choose a cut and camera project from the same session.')
    a, b = decision.get('in'), decision.get('out')
    if type(a) is not int or type(b) is not int or not 0 <= a < b <= project['frames']:
        raise ValueError('Trim endpoints must be ordered frames inside this project.')
    if type(decision.get('sound')) is not bool or decision['sound'] and not project.get('audio'):
        raise ValueError('Select the available game audio track or turn sound off.')
    cuts = decision.get('cuts')
    if not isinstance(cuts, list) or not cuts or len(cuts) > project['frames']:
        raise ValueError('Choose a nonempty list of camera switches.')
    by_id = {row['id']: row for row in project['cameras']}
    intervals = []
    end = project['frames']
    for switch in reversed(cuts):
        if not isinstance(switch, dict) or not {'frame', 'camera'} <= switch.keys():
            raise ValueError('A camera switch must have a frame and camera number.')
        cam, frame = switch.get('camera'), switch.get('frame')
        if type(frame) is not int or type(cam) is not int or cam not in by_id:
            raise ValueError('Unknown camera or non-integer frame.')
        row = by_id[cam]
        if not row['first'] <= frame < end <= row['stop']:
            raise ValueError(f"Camera {cam} cannot cover frames {frame}–{end-1}.")
        if a < end and frame < b:
            intervals.append((max(a, frame), min(b, end), row))
        end = frame
    if end != 0 or sum(hi-lo for lo, hi, _ in intervals) != b-a:
        raise ValueError('The cut leaves uncovered frames.')
    return intervals[::-1]


def issues(intervals, fps, start):
    """Only report risk in the selected picture, excluding unused takes and trimmed handles."""
    result = []
    for a, b, row in intervals:
        for lo, hi in row['flags']:
            left, right = max(a, row['first']+lo), min(b, row['first']+hi)
            if left < right:
                result.append({'camera': row['id'], 'first': left, 'frames': right-left,
                               'replay_s': round(start+left/fps, 6)})
    return result
