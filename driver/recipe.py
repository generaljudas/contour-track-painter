"""Shared identity and review checks for three Forward editions."""
import hashlib
import math

BUILD = '26756580'
FORMAT = 'contour-source-recipe/2'
# The list is intentionally closed. A package cannot specify a new install identity.
STAGES = {
    'el-habal': ('lidar-83d59aac2cc7', 'El Habal – La Noria', 6.001700),
    'panuco-forward': ('lidar-50fc9107d53d', 'Pánuco – Copala', 13.347335),
    'castle-creek': ('lidar-b757e67b50c8', 'Castle Creek, Arizona', 6.360882),
}


def require(condition, message='The stage download is damaged or unsupported.'):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_header(row, expected_format=FORMAT):
    key, title, km = STAGES[row['slug']]
    gates = row['timing_gates_m']
    require(row['format'] == expected_format and row['game_build'] == BUILD and
            row['stage'] == key and row['level'] == 'ContourLidar'+key[6:] and
            row['title'] == title and row['reverse'] is False and
            type(row['version']) is int and 0 < row['version'] < 1000000)
    require(len(gates) == 4 and all(math.isfinite(v) for v in gates) and
            all(x < y for x, y in zip(gates, gates[1:])) and
            abs((gates[-1]-gates[0])/1000-km) < .001)
