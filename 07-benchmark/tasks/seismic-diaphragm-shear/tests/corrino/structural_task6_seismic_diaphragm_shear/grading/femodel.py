"""DAP-2 reference implementation: the two-stage lateral model of Building B.

Stage A - jointed precast wall segment (in the plane of the wall)
    Each panel of a wall segment is a Timoshenko cantilever (fixed at the foundation, free at the
    top) with three degrees of freedom at its top: lateral u, vertical v, rotation th.  Adjacent
    panels are joined by the vertical shear spring formed by their joint connectors.  The roof
    chord ties the tops of the panels of one segment to a common lateral displacement.  Condensing
    the segment on that common displacement gives the segment's lateral stiffness k_seg and, for a
    unit segment force, the shear carried by every panel joint and the overturning couple at the
    base of every panel.

Stage B - semi-rigid roof diaphragm (in plan)
    A plane-stress membrane mesh of the roof (10 ft target, DAP-2 3.2) whose constitutive matrix is
    written directly in force-per-unit-length terms: axial rigidity A' (kip/in) and shear rigidity
    G' (kip/in) taken from the deck attachment pattern of the zone the element sits in.  Chords,
    collectors and drag struts are two-node bars along the lines the designer populates.  Each wall
    segment is a spring from the boundary nodes it spans to ground, acting in the direction the wall
    line resists.  The inertia of the roof, of the units and of the wall weight tributary to the
    roof is applied as element and edge loads, with the accidental eccentricity applied as a plan
    moment about the centre of mass (DAP-2 5.4).

Everything is linear, sparse and deterministic; the same code produces the answer key and grades a
submission, so the key can never disagree with the grader about the physics.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import coo_matrix, csc_matrix
from scipy.sparse.linalg import splu

FT = 12.0  # inches per foot


# ======================================================================================
# Stage A - jointed precast wall segment
# ======================================================================================
@dataclass
class PanelSeg:
    """One continuous run of precast panels between openings on a wall line."""
    seg_id: str
    line: str
    start: float          # ft along the wall line
    length: float         # ft
    kind: str             # 'pier' | 'spandrel'
    panel_edges: list     # ft coordinates of panel joints inside the segment, incl. both ends
    open_h: float = 0.0   # height of an opening that interrupts a spandrel segment, ft


def panel_edges(start: float, length: float, panel_w: float) -> list:
    """Panel joint positions inside a segment: whole panels from the low end, remainder last."""
    edges = [start]
    x = start
    while length - (x - start) > panel_w + 1e-6:
        x += panel_w
        edges.append(x)
    edges.append(start + length)
    return edges


def _panel_k(L_ft: float, h_ft: float, t_in: float, Ec_ksi: float, Gc_ksi: float,
             cracked: float, open_h_ft: float = 0.0) -> np.ndarray:
    """3x3 top stiffness of one panel: dofs (u lateral, v vertical, th rotation), base fixed.

    DAP-2 4.3: cantilever with flexural and shear flexibility; a segment interrupted by an opening
    over a height `open_h` keeps its length but its flexural and shear rigidity are reduced by the
    solid fraction of the height.
    """
    h = h_ft * FT
    L = L_ft * FT
    t = t_in
    frac = 1.0 - (open_h_ft / h_ft if h_ft > 0 else 0.0)
    frac = max(frac, 0.05)
    I = cracked * t * L ** 3 / 12.0 * frac
    A = t * L * frac
    Av = 5.0 / 6.0 * A
    EI = Ec_ksi * I
    GA = Gc_ksi * Av
    EA = Ec_ksi * t * L          # axial: uncracked gross, DAP-2 4.4

    # flexibility of a cantilever at the top for (u, th) with shear: standard Timoshenko terms
    f_uu = h ** 3 / (3.0 * EI) + h / GA
    f_ut = h ** 2 / (2.0 * EI)
    f_tt = h / EI
    F = np.array([[f_uu, f_ut], [f_ut, f_tt]])
    kut = np.linalg.inv(F)
    k = np.zeros((3, 3))
    k[0, 0], k[0, 2], k[2, 0], k[2, 2] = kut[0, 0], kut[0, 1], kut[1, 0], kut[1, 1]
    k[1, 1] = EA / h
    return k


def wall_segment_model(seg: PanelSeg, h_ft: float, t_in: float, Ec: float, Gc: float,
                       cracked: float, joint_k_kip_in: float) -> dict:
    """Assemble and condense a jointed wall segment.

    Returns k_seg (kip/in), the joint shear per unit segment force (kip/kip), the base overturning
    moment per panel per unit segment force (kip-in/kip) and the panel axial force per unit force.
    """
    edges = seg.panel_edges
    m = len(edges) - 1
    ndof = 3 * m
    K = np.zeros((ndof, ndof))
    lens = []
    for i in range(m):
        L = edges[i + 1] - edges[i]
        lens.append(L)
        K[3 * i:3 * i + 3, 3 * i:3 * i + 3] += _panel_k(L, h_ft, t_in, Ec, Gc, cracked, seg.open_h)

    # joint springs: relative vertical slip between the adjacent edges of panels i and i+1
    #   slip = (v_i + th_i * L_i/2) - (v_{i+1} - th_{i+1} * L_{i+1}/2)
    joints = []
    for j in range(m - 1):
        a, b = j, j + 1
        c = np.zeros(ndof)
        c[3 * a + 1] += 1.0
        c[3 * a + 2] += lens[a] * FT / 2.0
        c[3 * b + 1] -= 1.0
        c[3 * b + 2] += lens[b] * FT / 2.0
        K += joint_k_kip_in * np.outer(c, c)
        joints.append(c)

    # the diaphragm chord ties the panel tops to one lateral displacement: u_i = U for all i
    T = np.zeros((ndof, 1 + 2 * m))
    T[:, 0] = 0.0
    for i in range(m):
        T[3 * i + 0, 0] = 1.0            # u_i follows U
        T[3 * i + 1, 1 + 2 * i] = 1.0    # v_i
        T[3 * i + 2, 2 + 2 * i] = 1.0    # th_i
    Kr = T.T @ K @ T
    # static condensation on U (dof 0)
    kuu = Kr[0, 0]
    kua = Kr[0, 1:]
    Kaa = Kr[1:, 1:]
    try:
        Kaa_inv_kua = np.linalg.solve(Kaa, kua)
    except np.linalg.LinAlgError:
        Kaa_inv_kua = np.linalg.lstsq(Kaa, kua, rcond=None)[0]
    k_seg = kuu - kua @ Kaa_inv_kua

    # recover the internal state for a unit segment force
    U = 1.0 / k_seg if k_seg > 0 else 0.0
    a = -Kaa_inv_kua * U
    q = np.zeros(1 + 2 * m)
    q[0] = U
    q[1:] = a
    d = T @ q
    joint_shear = [abs(joint_k_kip_in * float(c @ d)) for c in joints]
    panel_M, panel_N = [], []
    for i in range(m):
        L = lens[i]
        kp = _panel_k(L, h_ft, t_in, Ec, Gc, cracked, seg.open_h)
        di = d[3 * i:3 * i + 3]
        f = kp @ di                       # (H_i, N_i, M_top_i)
        H = f[0]
        N = f[1]
        M_base = H * h_ft * FT - f[2]     # base moment of the panel
        panel_M.append(abs(M_base))
        panel_N.append(abs(N))
    return {"k_seg": float(k_seg), "joint_shear": joint_shear, "panel_M": panel_M,
            "panel_N": panel_N, "panel_len": lens, "n_panels": m}


# ======================================================================================
# Stage B - semi-rigid roof diaphragm
# ======================================================================================
class Diaphragm:
    """Plane-stress membrane mesh of the roof with bar chords and wall springs."""

    def __init__(self, lx, ly, mesh_ft, openings, absent_box=None):
        self.lx, self.ly, self.mesh = lx, ly, mesh_ft
        nx, ny = int(round(lx / mesh_ft)), int(round(ly / mesh_ft))
        self.nx, self.ny = nx, ny
        self.xs = np.linspace(0.0, lx, nx + 1)
        self.ys = np.linspace(0.0, ly, ny + 1)
        self.nid = -np.ones((nx + 1, ny + 1), dtype=int)
        self.elems = []          # (i, j, n0, n1, n2, n3) ccw
        live = np.ones((nx, ny), dtype=bool)
        for i in range(nx):
            for j in range(ny):
                xc = 0.5 * (self.xs[i] + self.xs[i + 1])
                yc = 0.5 * (self.ys[j] + self.ys[j + 1])
                for op in openings:
                    x0, x1, y0, y1 = op
                    if x0 - 1e-9 < xc < x1 + 1e-9 and y0 - 1e-9 < yc < y1 + 1e-9:
                        live[i, j] = False
                if absent_box is not None:
                    x0, x1, y0, y1 = absent_box
                    if x0 - 1e-9 < xc < x1 + 1e-9 and y0 - 1e-9 < yc < y1 + 1e-9:
                        live[i, j] = False
        self.live = live
        n = 0
        for i in range(nx + 1):
            for j in range(ny + 1):
                used = False
                for di in (-1, 0):
                    for dj in (-1, 0):
                        ii, jj = i + di, j + dj
                        if 0 <= ii < nx and 0 <= jj < ny and live[ii, jj]:
                            used = True
                if used:
                    self.nid[i, j] = n
                    n += 1
        self.nn = n
        for i in range(nx):
            for j in range(ny):
                if live[i, j]:
                    self.elems.append((i, j, self.nid[i, j], self.nid[i + 1, j],
                                       self.nid[i + 1, j + 1], self.nid[i, j + 1]))
        self._dof_cache = None
        self.xy = np.zeros((n, 2))
        for i in range(nx + 1):
            for j in range(ny + 1):
                if self.nid[i, j] >= 0:
                    self.xy[self.nid[i, j]] = (self.xs[i], self.ys[j])

    # ---- element stiffness (2x2 Gauss, plane stress written in force-per-length terms) ----
    # The element stiffness is LINEAR in the two rigidities, k = A'*K_A + G'*K_G, and every
    # element of the mesh is the same rectangle, so the two basis matrices are formed once.
    _BASIS = {}

    @classmethod
    def _basis(cls, dx_in, dy_in):
        key = (round(dx_in, 6), round(dy_in, 6))
        if key not in cls._BASIS:
            xy = np.array([[0.0, 0.0], [dx_in, 0.0], [dx_in, dy_in], [0.0, dy_in]])
            cls._BASIS[key] = (cls._quad_k(xy, 1.0, 0.0), cls._quad_k(xy, 0.0, 1.0))
        return cls._BASIS[key]

    @staticmethod
    def _quad_k(xy, Aax, Gp):
        D = np.array([[Aax, 0.0, 0.0], [0.0, Aax, 0.0], [0.0, 0.0, Gp]])
        gp = 1.0 / math.sqrt(3.0)
        k = np.zeros((8, 8))
        for xi in (-gp, gp):
            for eta in (-gp, gp):
                dN = 0.25 * np.array([[-(1 - eta), (1 - eta), (1 + eta), -(1 + eta)],
                                      [-(1 - xi), -(1 + xi), (1 + xi), (1 - xi)]])
                J = dN @ xy
                detJ = np.linalg.det(J)
                dNx = np.linalg.solve(J, dN)
                B = np.zeros((3, 8))
                for a in range(4):
                    B[0, 2 * a] = dNx[0, a]
                    B[1, 2 * a + 1] = dNx[1, a]
                    B[2, 2 * a] = dNx[1, a]
                    B[2, 2 * a + 1] = dNx[0, a]
                k += B.T @ D @ B * detJ
        return k

    def _dofs(self):
        """Cached (nelem, 8) dof table and the per-element rigidity lookup coordinates."""
        if getattr(self, "_dof_cache", None) is None:
            dofs = np.empty((len(self.elems), 8), dtype=np.int64)
            cen = np.empty((len(self.elems), 2))
            for e, (i, j, n0, n1, n2, n3) in enumerate(self.elems):
                dofs[e] = (2 * n0, 2 * n0 + 1, 2 * n1, 2 * n1 + 1,
                           2 * n2, 2 * n2 + 1, 2 * n3, 2 * n3 + 1)
                cen[e] = (0.5 * (self.xs[i] + self.xs[i + 1]), 0.5 * (self.ys[j] + self.ys[j + 1]))
            self._dof_cache = (dofs, cen)
        return self._dof_cache

    def assemble(self, zone_of, pattern_props, bars, springs):
        """zone_of(xc, yc) -> (Aax, Gp); bars: list of (n0, n1, EA); springs: (node, dirvec, k)."""
        dofs, cen = self._dofs()
        ne = len(self.elems)
        dx = (self.xs[1] - self.xs[0]) * FT
        dy = (self.ys[1] - self.ys[0]) * FT
        KA, KG = self._basis(dx, dy)
        rig = np.array([zone_of(cen[e, 0], cen[e, 1]) for e in range(ne)])
        ke = rig[:, 0, None, None] * KA[None] + rig[:, 1, None, None] * KG[None]   # (ne,8,8)
        rows = np.repeat(dofs, 8, axis=1).ravel()
        cols = np.tile(dofs, (1, 8)).ravel()
        vals = ke.reshape(ne, 64).ravel()

        erows, ecols, evals = [rows], [cols], [vals]

        def add(dlist, kmat):
            d = np.asarray(dlist, dtype=np.int64)
            erows.append(np.repeat(d, len(d)))
            ecols.append(np.tile(d, len(d)))
            evals.append(np.asarray(kmat).ravel())

        for (n0, n1, EA) in bars:
            p0, p1 = self.xy[n0] * FT, self.xy[n1] * FT
            dvec = p1 - p0
            L = float(np.linalg.norm(dvec))
            if L < 1e-9 or EA <= 0:
                continue
            c, s = dvec[0] / L, dvec[1] / L
            k = EA / L * np.array([[c * c, c * s, -c * c, -c * s],
                                   [c * s, s * s, -c * s, -s * s],
                                   [-c * c, -c * s, c * c, c * s],
                                   [-c * s, -s * s, c * s, s * s]])
            add([2 * n0, 2 * n0 + 1, 2 * n1, 2 * n1 + 1], k)
        for (node, dirv, k) in springs:
            c, s = dirv
            add([2 * node, 2 * node + 1], k * np.array([[c * c, c * s], [c * s, s * s]]))
        K = coo_matrix((np.concatenate(evals),
                        (np.concatenate(erows), np.concatenate(ecols))),
                       shape=(2 * self.nn, 2 * self.nn)).tocsc()
        return K

    def element_shear(self, u, zone_of, pattern_props):
        """Unit shear flow q (kip/ft) at each element centroid."""
        dofs, cen = self._dofs()
        dx = (self.xs[1] - self.xs[0]) * FT
        dy = (self.ys[1] - self.ys[0]) * FT
        # gradient of the bilinear shape functions at the element centre, constant for a rectangle
        dNx = np.array([[-0.5 / dx, 0.5 / dx, 0.5 / dx, -0.5 / dx],
                        [-0.5 / dy, -0.5 / dy, 0.5 / dy, 0.5 / dy]])
        ue = u[dofs]                                    # (ne, 8)
        gxy = np.zeros(len(dofs))
        for a in range(4):
            gxy += dNx[1, a] * ue[:, 2 * a] + dNx[0, a] * ue[:, 2 * a + 1]
        gp = np.array([zone_of(cen[e, 0], cen[e, 1])[1] for e in range(len(dofs))])
        q = gp * gxy * FT
        return {(self.elems[e][0], self.elems[e][1]): float(q[e]) for e in range(len(dofs))}


def solve(K, F):
    lu = splu(csc_matrix(K))
    return lu.solve(F)
