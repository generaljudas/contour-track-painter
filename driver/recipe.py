"""Shared identity and review checks for Forward stage editions."""
import hashlib
import math

BUILD = '26756580'
FORMAT = 'contour-source-recipe/3'
# Names are stable display labels. Digests cover the lossless 1920x1080 RGB
# frames, independent of the source path and any private photo metadata.
PHOTOS = {
    'gold-hill': ('gold-hill.png', '1bdaefd45e533ca4958ef3322eaa634b9dd584e3f2124bec196822bad37d3abb'),
    'el-habal': ('hafren.png', '3d00f29f2563ab8030ba8bf11a05152e77490663a2a98d5eb9c26140980e7a10'),
    'panuco-forward': ('north-wales.png', '168f4c8e95f8e8263eddf5d40810c1cde9b8c26853552521012b2d201b72ffa8'),
    'castle-creek': ('castle-creek.png', '10555b3fd3ce31d9cde1e86de39ec4140eba151d669fa4bbf00ef073064b4564'),
    'free-draw-hairpin': ('free-draw-hairpin.png', '47d6481b6fee4e8c8d3dd549cc3c9470dc4c3527aab4100050ebeda0369245fd'),
}
# The list is intentionally closed. A package cannot specify a new install identity.
STAGES = {
    'gold-hill': ('lidar-8c25e502748d', 'FENCING/CONES TEST - Dunes', 0.06915508850282338),
    'el-habal': ('lidar-83d59aac2cc7', 'El Habal – La Noria', 6.200000),
    'panuco-forward': ('lidar-50fc9107d53d', 'Pánuco – Copala', 13.347335),
    'castle-creek': ('lidar-b757e67b50c8', 'Castle Creek, Arizona', 6.700000),
    'free-draw-hairpin': ('lidar-ebbcea16b100', 'Free Draw Hairpin Test', 1.3084604169355264),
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
