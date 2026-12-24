"""Geometry and UV diagnostics for rigid props. Reads only.

    python run_blender.py audit_surface.py -- --scene Gun.blend --out surface.json [--strict]"""
import argparse
from collections import defaultdict
import fnmatch
import hashlib
import json
from pathlib import Path
import struct
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig

SKIN = set(rig.load()['skin'])


def digest(path):
    with path.open('rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def maps(files):
    """Read staged PNG dimensions. Only the assigned BaseColor sets density."""
    result = {}
    for filename in files:
        for key, channels in json.loads(filename.read_text('utf-8-sig')).items():
            if key in result:
                raise ValueError(f'Duplicate slot {key}')
            result[key] = {}
            for role in ('BaseColor', 'Normal', 'ORM'):
                f = (filename.parent / channels[role]).resolve()
                if not f.is_relative_to(filename.parent.resolve()):
                    raise ValueError(f'Expected a local map for {key} {role}')
                with f.open('rb') as fp:
                    header = fp.read(24)
                if header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR':
                    raise ValueError(f'Expected PNG {f.name}')
                size = struct.unpack('>II', header[16:])
                if not all(size):
                    raise ValueError(f'Empty texture {f.name}')
                result[key][role] = dict(name=f.name, size=size, sha256=digest(f))
    return result


def array(data, attr, width, kind=np.float32):
    out = np.empty(len(data) * width, dtype=kind)
    data.foreach_get(attr, out)
    return out.reshape(-1, width)


def quantile(values, area):
    """5th, median and 95th percentile weighted by mesh area, not tessellation."""
    order = np.argsort(values)
    mass = np.cumsum(area[order])
    if not mass.size or mass[-1] <= 0:
        return None
    indices = np.searchsorted(mass, mass[-1] * np.array([.05, .50, .95]))
    return np.round(values[order[indices]], 3).tolist()


def summary(samples):
    area, density, stretch, flip = samples.T
    out = dict(area=round(float(area.sum()), 5),
               stretch_p05_p50_p95=quantile(stretch, area),
               over_2x_area_pct=round(float(100 * area[stretch > 2].sum() / area.sum()), 4),
               negative_uv_area_pct=round(float(100 * area[flip > 0].sum() / area.sum()), 4))
    if np.all(density > 0):
        out['px_per_unit_p05_p50_p95'] = quantile(density, area)
    return out


def uv_metrics(positions, uvs, size):
    """Map local tangent-plane distances to pixel distances using a 2x2 Jacobian."""
    a, b = positions[:, 1] - positions[:, 0], positions[:, 2] - positions[:, 0]
    u, v = uvs[:, 1] - uvs[:, 0], uvs[:, 2] - uvs[:, 0]
    area = np.linalg.norm(np.cross(a, b), axis=1)
    signed = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    # Ignore invalid samples for percentiles and report their counts explicitly.
    geometry = area > 2e-12
    valid = geometry & (np.abs(signed) > 2e-12)
    al = np.linalg.norm(a[valid], axis=1)[:, None]
    ax = np.sum(a[valid] * b[valid], axis=1)[:, None] / al
    ay = area[valid, None] / al
    row = u[valid] * size / al if size else u[valid] / al
    col = (v[valid] * (size or (1, 1)) - ax * row) / ay
    values = np.linalg.svd(np.stack((row, col), axis=1), compute_uv=False)
    stretch = values[:, 0] / np.maximum(values[:, 1], 1e-30)
    density = np.sqrt(values.prod(axis=1)) if size else np.zeros(len(values))
    samples = np.column_stack((area[valid] / 2, density, stretch, signed[valid] < 0))
    return samples, ~geometry, geometry & ~valid, area / 2


def edge_report(mesh, coords):
    """Count UV discontinuities between adjacent source faces sharing an edge."""
    seen = {}
    counts = defaultdict(int)
    for poly in mesh.polygons:
        prev = poly.loop_start + poly.loop_total - 1
        for nxt in poly.loop_indices:
            loop = mesh.loops[prev]
            i, j = loop.vertex_index, mesh.loops[nxt].vertex_index
            edge = loop.edge_index
            ends = coords[[prev, nxt] if i < j else [nxt, prev]]
            if edge not in seen:
                seen[edge] = (ends, i, poly.use_smooth)
            else:
                first, start, smooth = seen[edge]
                if counts[edge] == 1:
                    if i == start:
                        counts['winding_conflicts'] += 1
                    split = np.max(np.abs(first - ends)) > 1e-5
                    sharp = not (smooth and poly.use_smooth) or mesh.edges[edge].use_edge_sharp
                    if split:
                        counts['uv_cuts'] += 1
                        if not sharp:
                            counts['cuts_on_smooth_edges'] += 1
                    elif sharp:
                        counts['hard_edges_without_uv_cut'] += 1
            counts[edge] += 1
            prev = nxt
    return dict(open_edges=sum(n == 1 for k,n in counts.items() if isinstance(k, int)),
                multi_face_edges=sum(n > 2 for k,n in counts.items() if isinstance(k, int)),
                loose_edges=len(mesh.edges) - len(seen),
                **{k: v for k,v in counts.items() if isinstance(k, str)})


def folded(points, tris):
    """Triangles turned back over a neighbour, as bevels leave them in narrow relief. Returns indices and areas."""
    n = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    size = np.linalg.norm(n, axis=1)
    n, area = n / np.maximum(size, 1e-12)[:, None], size / 2
    edges = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1)
    face = np.tile(np.arange(len(tris)), 3)
    key = edges[:, 0].astype(np.int64) * (int(tris.max()) + 1) + edges[:, 1]
    order = np.argsort(key, kind='stable')
    key, face = key[order], face[order]
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    pair = first[np.diff(np.r_[first, len(key)]) == 2]
    a, b = face[pair], face[pair + 1]
    bad = (n[a] * n[b]).sum(axis=1) < -.9
    hit = np.unique(np.where(area[a] <= area[b], a, b)[bad])
    return hit[area[hit] > 1e-5], area


def inspect(obj, textures, bucket, errors, warnings):
    mesh = obj.data
    uv = mesh.uv_layers.active
    result = dict(triangles=len(mesh.loop_triangles), vertices=len(mesh.vertices),
                  custom_normals=mesh.has_custom_normals,
                  construction_modifiers=[m.type for m in obj.modifiers if m.type != 'ARMATURE'])
    if not result['triangles'] or uv is None:
        errors.append(f'{obj.name}: missing UV or triangle data')
        return result
    transform = np.asarray(obj.matrix_world, float)[:3, :3]
    result['reflected_transform'] = bool(np.linalg.det(transform) < 0)
    xyz = array(mesh.vertices, 'co', 3).astype(float) @ transform.T
    coords = array(uv.uv, 'vector', 2).astype(float)
    normals = array(mesh.corner_normals, 'vector', 3)
    if not all(np.isfinite(v).all() for v in (coords, xyz, normals)):
        errors.append(f'{obj.name}: nonfinite geometry, UV or normals')
        return result
    if len(normals) != len(mesh.loops) or np.any(np.linalg.norm(normals, axis=1) < .5):
        errors.append(f'{obj.name}: invalid corner normals')
    result.update(uv_name=uv.name, uv_index=mesh.uv_layers.active_index,
                  outside_unit=bool((coords < -1e-5).any() or (coords > 1.00001).any()),
                  **edge_report(mesh, coords))
    tris = mesh.loop_triangles
    corners = array(tris, 'vertices', 3, np.int32)
    points = xyz[corners]
    turned, face_area = folded(points, corners)
    result.update(folded_faces=len(turned), folded_area=round(float(face_area[turned].sum()), 6))
    if len(turned):
        spot = points[turned[face_area[turned].argmax()]].mean(axis=0)
        warnings.append(f'{obj.name}: {len(turned)} folded faces, {result["folded_area"]:.4f} area, largest near '
                        + ', '.join(f'{v:.2f}' for v in spot))
    uv_faces = coords[array(tris, 'loops', 3, np.int32)]
    indices = array(tris, 'material_index', 1, np.int32).ravel()
    result['surfaces'] = {}
    for idx in np.unique(indices):
        material = obj.material_slots[idx].material if idx < len(obj.material_slots) else None
        if not material:
            errors.append(f'{obj.name}: no material for slot {idx}')
            continue
        key = material.name
        size = textures[key]['BaseColor']['size'] if key in textures else None
        sel = indices == idx
        samples, flat, collapsed, area = uv_metrics(points[sel], uv_faces[sel], size)
        zero_face = int(flat.sum())
        zero_uv = int(collapsed.sum())
        face_indices = np.flatnonzero(sel)[flat | collapsed]
        row = dict(zero_geometry=zero_face, zero_uv=zero_uv, total_area=float(area.sum()),
                   zero_uv_area=float(area[collapsed].sum()),
                   example_polygon_ids=sorted(set(tris[int(i)].polygon_index for i in face_indices))[:12])
        if len(samples):
            row.update(summary(samples))
            bucket[key].append(samples)
        if zero_face or zero_uv:
            errors.append(f'{obj.name} {key}: collapsed geometry {zero_face}, UV triangles {zero_uv}')
        result['surfaces'][key] = row
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--maps', type=Path, action='append', default=[])
    parser.add_argument('--include', action='append', help='Case-sensitive Blender object glob')
    parser.add_argument('--strict', action='store_true', help='Fail on errors after saving diagnostics')
    opts = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if opts.out.suffix.lower() != '.json' or opts.out.exists():
        parser.error('Choose a fresh JSON report path')
    textures = maps(opts.maps)
    bpy.ops.wm.open_mainfile(filepath=str(opts.scene.resolve()), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    widgets = {b.custom_shape for a in scene.objects if a.type == 'ARMATURE' for b in a.pose.bones}
    objects = [o for o in scene.objects if o.type == 'MESH' and o not in widgets and o.name not in SKIN]
    if opts.include:
        for pattern in opts.include:
            if not any(fnmatch.fnmatchcase(o.name, pattern) for o in objects):
                parser.error('No match for ' + pattern)
        objects = [o for o in objects if any(fnmatch.fnmatchcase(o.name, p) for p in opts.include)]
    if not objects:
        parser.error('No props in scene')
    bucket, errors, warnings = defaultdict(list), [], []
    items = {o.name: inspect(o, textures, bucket, errors, warnings) for o in objects}
    surfaces = {k: summary(np.concatenate(v)) for k,v in bucket.items()}
    counts = {k: sum(o.get(k, 0) for o in items.values()) for k in
              ('triangles','vertices','custom_normals','open_edges','multi_face_edges','loose_edges',
               'winding_conflicts','hard_edges_without_uv_cut','uv_cuts','cuts_on_smooth_edges','outside_unit','folded_faces','folded_area')}
    for key in ('total_area','zero_geometry','zero_uv','zero_uv_area'):
        counts[key] = sum(s[key] for obj in items.values() for s in obj.get('surfaces',{}).values())
    counts['zero_uv_area_pct'] = round(100 * counts['zero_uv_area'] / max(counts['total_area'],1e-30), 4)
    report = dict(scene=opts.scene.name, sha256=digest(opts.scene), unit_m=scene.unit_settings.scale_length,
                  selection=opts.include, totals=counts, surfaces=surfaces,
                  maps={k:textures[k] for k in surfaces if k in textures},
                  missing_map_sizes=sorted(set(surfaces)-textures.keys()),
                  objects=items, errors=errors, warnings=warnings)
    opts.out.parent.mkdir(parents=True,exist_ok=True)
    with opts.out.open('x',encoding='utf8') as handle:
        json.dump(report,handle,allow_nan=False,indent=2)
    print('SURFACE_REPORT',len(items),'objects',counts,len(errors),'errors',len(warnings),'warnings',flush=True)
    if opts.strict and errors:
        raise ValueError(errors[:5])


if __name__ == '__main__':
    main()
