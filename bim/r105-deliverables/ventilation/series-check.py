#!/usr/bin/env python3
"""Independent idealized one-path control (no parallel branches, no stack)."""
import math

def flow_m3h(speed, delta_cp, areas, cd=0.60):
    return 3600 * cd * speed * math.sqrt(delta_cp / sum(a**-2 for a in areas))

tests = [
    ("analytical two openings", 1.5, 0.80, [0.10, 0.10], 204.91559238),
    ("summer isolated C east to A balcony south", 0.8, 1.16, [0.165, 2.698*2, 2*2, 0.3005], 268.90328384),
    ("winter isolated B balcony north to A balcony south, B door open", 1.95, 0.75, [0.0877, 0.76*2, 0.9*2, 2*2, 0.3005], 306.22097509),
    ("winter same, B door only undercut", 1.95, 0.75, [0.0877, 0.0075, 0.9*2, 2*2, 0.3005], 27.24954140)
]
for label, speed, delta_cp, areas, target in tests:
    got = flow_m3h(speed, delta_cp, areas)
    assert math.isclose(got, target, rel_tol=1e-8)
    print(f"{label}: {got:.3f} m³/h")
