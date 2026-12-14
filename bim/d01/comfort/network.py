"""Nine-zone, balanced-flow test. No external solver, no baseline flow as input.

Use the old model's exterior *pressures*, openings and Cd, not its indoor
pressures or flows. Internal arcs form a tree towards Living. Path superposition
enforces mass conservation; a convex pressure-loss solve closes the loops.
"""
import math

RHO = 1.2


def linear(matrix, rhs):
    """Tiny positive-definite system (up to seven independent window flows)."""
    a = [row[:] + [b] for row, b in zip(matrix, rhs)]
    n = len(a)
    for k in range(n):
        assert a[k][k] > 0
        for i in range(k + 1, n):
            m = a[i][k] / a[k][k]
            for j in range(k, n + 1):
                a[i][j] -= m * a[k][j]
    v = [0.] * n
    for i in reversed(range(n)):
        v[i] = (a[i][-1] - sum(a[i][j] * v[j] for j in range(i+1, n))) / a[i][i]
    return v


def solve(rows, cd, supply_minus_return=None, area_m2=None):
    """Flow in m³/h, pressure in Pa, positive in the stored edge direction."""
    supply = supply_minus_return or {}
    areas = area_m2 or {}
    assert abs(sum(supply.values())) < 1e-8 and cd > 0
    edges = {r['edge']: (r['from_node'], r['to_node']) for r in rows}
    area = {r['edge']: areas.get(r['edge'], float(r['area_m2'])) for r in rows}
    assert len(edges) == 16 and areas.keys() <= edges.keys() and min(area.values()) >= 0
    ext = {r['edge']: float(r['p1_Pa']) for r in rows if r['from_node'].startswith('out_')}
    inner = {a: e for e, (a, b) in edges.items() if e not in ext}
    nodes = set(inner) | {'Living'}
    assert len(inner) == len(ext) == 8 and supply.keys() <= nodes

    def path(node):
        result = []
        while node != 'Living':
            e = inner[node]
            assert e not in result and area[e] > 0
            result.append(e)
            node = edges[e][1]
        return result

    active = [e for e in ext if area[e] > 0]
    paths = {e: {e, *path(edges[e][1])} for e in active}
    # For a unit flow at exterior inlet j, send the same quantity out at 0.
    # Every column is a closed loop, so updating any column preserves balance.
    loops = [{e: int(e in paths[j])-int(e in paths[active[0]]) for e in edges}
             for j in active[1:]]
    k = {e: RHO / (2 * (3600 * cd * a)**2) if a else 0. for e, a in area.items()}
    q = {e: 0. for e in edges}
    for node, rate in supply.items():
        for e in path(node):
            q[e] += rate

    # Minimize sum(k |q|^3 / 3 - p_ext q); gradient = loop closure error (Pa).
    # Regularize derivative only at zero. Exact scalar line search avoids dampers.
    for iteration in range(80):
        drops = {e: k[e]*x*abs(x)-ext.get(e, 0.) for e, x in q.items()}
        gradient = [sum(col[e]*drops[e] for e in edges) for col in loops]
        if max(map(abs, gradient), default=0.) < 1e-13:
            break
        h = {e: 2*k[e]*max(abs(x), 1e-6) for e, x in q.items()}
        matrix = [[sum(h[e]*u[e]*v[e] for e in edges) for u in loops] for v in loops]
        dx = linear(matrix, [-g for g in gradient])
        dq = {e: sum(x*v[e] for x, v in zip(dx, loops)) for e in edges}

        def derivative(step):
            total = 0.
            for e in edges:
                x = q[e] + step*dq[e]
                total += (k[e]*x*abs(x)-ext.get(e, 0.))*dq[e]
            return total

        lo, hi = 0., 1.
        while derivative(hi) < 0:
            hi *= 2
            assert hi < 1e12
        for _ in range(65):
            m = (lo+hi)/2
            if derivative(m) < 0:
                lo = m
            else:
                hi = m
        for e in edges:
            q[e] += (lo+hi)/2*dq[e]
    else:
        raise ArithmeticError(('loop residual', rows[0]['case'], gradient))

    residual = {n: supply.get(n, 0.) for n in nodes}
    dp = {}
    for e, (a, b) in edges.items():
        if a in nodes:
            residual[a] -= q[e]
        residual[b] += q[e]
        if area[e]:
            dp[e] = k[e]*q[e]*abs(q[e])
        else:
            assert q[e] == 0.
    # Reconstruct the pressure at the common root independently from every
    # communicating window. A sealed envelope has no absolute pressure datum.
    roots = [ext[e]-dp[e]-sum(dp[j] for j in path(edges[e][1])) for e in active]
    err = max(roots)-min(roots) if roots else 0.
    mass = max(map(abs, residual.values()))
    assert mass < 1e-8 and err < 1e-9
    return q, dp, mass, err
