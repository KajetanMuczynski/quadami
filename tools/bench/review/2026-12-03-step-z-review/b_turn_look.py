# SPDX-License-Identifier: GPL-3.0-or-later
"""Why the control "one cell's places turned by one unit" passes the grid-map check on one solve."""
import sys
import common
from common import Z
for tag, record, g, dump in common.solves(None, sys.argv[1]):
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    zero.run()
    reading, _ = zero.read()
    c = sorted(reading)[len(reading) // 2]
    cyc, at, places, w, h = reading[c]
    print(tag, "cell", c, "W x H", (w, h), "places of its nodes", places)
