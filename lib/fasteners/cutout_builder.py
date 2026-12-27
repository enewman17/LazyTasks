"""Dual-mode (Parametric & Direct Modeling) hexagon nut cutout builder + Hole-style snap, Edit Existing, & CustomGraphics preview."""

from dataclasses import dataclass
import json
import math
from typing import Any, Callable, Dict, List, Optional, Tuple
import uuid
import adsk.core
import adsk.fusion

from ..palette.core import refresh_viewport
from ..palette.preview import Preview

_PREVIEW_GROUP_ID = 'LazyTasks_Preview'
_ATTR_GROUP = 'LazyTasks_Cutouts'
_FACE_ATTR_GROUP = 'LazyTasks'
_FACE_ATTR_KEY = 'cutout_id'


@dataclass
class SnapTarget:
    """A 3D snap point on a planar face (hole center, sketch point, vertex, or centroid)."""
    point: adsk.core.Point3D
    kind: str       # 'hole' | 'sketch' | 'vertex' | 'center'
    label: str


@dataclass
class TargetPlacement:
    """Resolved planar face, body, component, center point, normal, and local basis."""
    face_token: str
    body_token: str
    center: Tuple[float, float, float]
    normal: Tuple[float, float, float]
    u_axis: Tuple[float, float, float]
    v_axis: Tuple[float, float, float]
    label: str
    snap_label: str = ''

    def center_point(self) -> adsk.core.Point3D:
        return adsk.core.Point3D.create(*self.center)

    def normal_vec(self) -> adsk.core.Vector3D:
        return adsk.core.Vector3D.create(*self.normal)

    def u_vec(self) -> adsk.core.Vector3D:
        return adsk.core.Vector3D.create(*self.u_axis)

    def v_vec(self) -> adsk.core.Vector3D:
        return adsk.core.Vector3D.create(*self.v_axis)

    def plane(self) -> adsk.core.Plane:
        return adsk.core.Plane.create(self.center_point(), self.normal_vec())

    def resolve_entities(
        self, design: adsk.fusion.Design
    ) -> Optional[Tuple[adsk.fusion.BRepFace, adsk.fusion.BRepBody, adsk.fusion.Component]]:
        """Safely re-resolve live Fusion entities from entityTokens."""
        try:
            faces = design.findEntityByToken(self.face_token)
            bodies = design.findEntityByToken(self.body_token)
            if not faces or not bodies:
                return None
            face = adsk.fusion.BRepFace.cast(faces[0])
            body = adsk.fusion.BRepBody.cast(bodies[0])
            if face is None or body is None or not face.isValid or not body.isValid:
                return None
            return face, body, body.parentComponent
        except Exception:
            return None


def _orthonormal_basis(normal: adsk.core.Vector3D) -> Tuple[adsk.core.Vector3D, adsk.core.Vector3D]:
    """Compute two perpendicular unit vectors lying in the plane perpendicular to ``normal``."""
    n = normal.copy()
    n.normalize()
    ref = adsk.core.Vector3D.create(1, 0, 0) if abs(n.x) < 0.9 else adsk.core.Vector3D.create(0, 1, 0)
    u = n.crossProduct(ref)
    u.normalize()
    v = n.crossProduct(u)
    v.normalize()
    return u, v


def _face_center_and_normal(face: adsk.fusion.BRepFace) -> Tuple[adsk.core.Point3D, adsk.core.Vector3D]:
    """Return the centroid/pointOnFace and outward normal of a planar BRepFace."""
    pt = face.pointOnFace
    try:
        props = face.areaProperties(adsk.fusion.CalculationAccuracy.LowCalculationAccuracy)
        if props and props.centroid:
            pt = props.centroid
    except Exception:
        pass
    ev = face.evaluator
    ok, normal = ev.getNormalAtPoint(pt)
    if not ok:
        normal = adsk.core.Vector3D.create(0, 0, 1)
    normal.normalize()
    return pt, normal


def resolve_target_info(entities: list) -> Optional[TargetPlacement]:
    """Resolve a planar BRepFace (and optional circular edge/vertex/sketchPoint center) into a TargetPlacement."""
    if not entities:
        return None

    face: Optional[adsk.fusion.BRepFace] = None
    center_override: Optional[adsk.core.Point3D] = None
    snap_label = ''

    for ent in entities:
        if isinstance(ent, adsk.fusion.BRepFace):
            if isinstance(ent.geometry, adsk.core.Plane):
                face = ent
        elif isinstance(ent, adsk.fusion.BRepEdge):
            geom = ent.geometry
            if isinstance(geom, (adsk.core.Circle3D, adsk.core.Arc3D)):
                center_override = geom.center
                snap_label = 'Hole Center'
            if face is None:
                for f in ent.faces:
                    if isinstance(f.geometry, adsk.core.Plane):
                        face = f
                        break
        elif isinstance(ent, adsk.fusion.BRepVertex):
            center_override = ent.geometry
            snap_label = 'Vertex'
            if face is None:
                for f in ent.faces:
                    if isinstance(f.geometry, adsk.core.Plane):
                        face = f
                        break
        elif isinstance(ent, adsk.fusion.SketchPoint):
            center_override = ent.worldGeometry
            snap_label = 'Sketch Point'

    if face is None or not face.isValid:
        return None

    body = face.body
    if body is None or not body.isValid or not body.isSolid:
        return None

    face_pt, normal = _face_center_and_normal(face)
    center = center_override if center_override is not None else face_pt
    u, v = _orthonormal_basis(normal)

    label = f'{body.name}'
    if snap_label:
        label = f'{body.name} ({snap_label})'

    return TargetPlacement(
        face_token=face.entityToken,
        body_token=body.entityToken,
        center=(center.x, center.y, center.z),
        normal=(normal.x, normal.y, normal.z),
        u_axis=(u.x, u.y, u.z),
        v_axis=(v.x, v.y, v.z),
        label=label,
        snap_label=snap_label,
    )


def extract_center_on_plane(
    ent,
    plane_origin: adsk.core.Point3D,
    plane_normal: adsk.core.Vector3D,
) -> Optional[Tuple[Tuple[float, float, float], str]]:
    """Extract a 3D hole center or sketch point if it lies on the target face plane."""
    pt: Optional[adsk.core.Point3D] = None
    kind_lbl = ''
    if isinstance(ent, adsk.fusion.BRepEdge):
        geom = ent.geometry
        if isinstance(geom, (adsk.core.Circle3D, adsk.core.Arc3D)):
            pt = geom.center
            kind_lbl = 'Hole Center'
    elif isinstance(ent, adsk.fusion.SketchPoint):
        pt = ent.worldGeometry
        kind_lbl = 'Sketch Point'
    elif isinstance(ent, adsk.fusion.BRepVertex):
        pt = ent.geometry
        kind_lbl = 'Vertex'

    if pt is None:
        return None

    v = plane_origin.vectorTo(pt)
    dist = v.dotProduct(plane_normal)
    if abs(dist) > 0.05:
        return None
    proj = adsk.core.Point3D.create(
        pt.x - plane_normal.x * dist,
        pt.y - plane_normal.y * dist,
        pt.z - plane_normal.z * dist,
    )
    return (proj.x, proj.y, proj.z), kind_lbl


def collect_snap_targets(face: adsk.fusion.BRepFace) -> List[SnapTarget]:
    """Collect hole centers, sketch points on the face plane, and face centroid for snapping."""
    targets: List[SnapTarget] = []
    if face is None or not face.isValid or not isinstance(face.geometry, adsk.core.Plane):
        return targets

    face_pt, normal = _face_center_and_normal(face)
    targets.append(SnapTarget(point=face_pt, kind='center', label='Face Center'))

    try:
        for i in range(face.edges.count):
            edge = face.edges.item(i)
            geom = edge.geometry
            if isinstance(geom, (adsk.core.Circle3D, adsk.core.Arc3D)):
                targets.append(SnapTarget(point=geom.center, kind='hole', label='Hole Center'))
    except Exception:
        pass

    try:
        comp = face.body.parentComponent
        for si in range(comp.sketches.count):
            sk = comp.sketches.item(si)
            if not sk.isVisible:
                continue
            pts = sk.sketchPoints
            for pi in range(pts.count):
                sp = pts.item(pi)
                wp = sp.worldGeometry
                v = face_pt.vectorTo(wp)
                dist = abs(v.dotProduct(normal))
                if dist < 1e-3:
                    targets.append(SnapTarget(point=wp, kind='sketch', label='Sketch Point'))
    except Exception:
        pass

    return targets


def snap_point_on_face(
    raw_pt: adsk.core.Point3D,
    snap_targets: List[SnapTarget],
    snap_radius_cm: float = 0.35,
) -> Tuple[adsk.core.Point3D, str]:
    """Snap ``raw_pt`` to the closest hole center / sketch point within ``snap_radius_cm``."""
    priority = {'hole': 0, 'sketch': 1, 'vertex': 2, 'center': 3}
    best_prio = 99
    best_dist = snap_radius_cm
    best_pt = raw_pt
    best_label = ''

    for t in snap_targets:
        d = raw_pt.distanceTo(t.point)
        threshold = snap_radius_cm * (0.6 if t.kind == 'center' else 1.0)
        if d <= threshold:
            p = priority.get(t.kind, 9)
            if p < best_prio or (p == best_prio and d < best_dist):
                best_prio = p
                best_dist = d
                best_pt = t.point
                best_label = t.label

    return best_pt, best_label


def _hex_vertices_3d(
    center: adsk.core.Point3D,
    u_axis: adsk.core.Vector3D,
    v_axis: adsk.core.Vector3D,
    across_flats_cm: float,
    angle_deg: float,
    normal_offset_cm: float = 0.0,
    normal: Optional[adsk.core.Vector3D] = None,
) -> List[adsk.core.Point3D]:
    """Compute the 6 3D corner points of a regular hexagon."""
    radius = across_flats_cm / math.sqrt(3.0)
    base_rad = math.radians(angle_deg)
    pts: List[adsk.core.Point3D] = []
    for i in range(6):
        theta = base_rad + i * (math.pi / 3.0)
        cu = math.cos(theta) * radius
        cv = math.sin(theta) * radius
        x = center.x + u_axis.x * cu + v_axis.x * cv
        y = center.y + u_axis.y * cu + v_axis.y * cv
        z = center.z + u_axis.z * cu + v_axis.z * cv
        if normal is not None and normal_offset_cm != 0.0:
            x += normal.x * normal_offset_cm
            y += normal.y * normal_offset_cm
            z += normal.z * normal_offset_cm
        pts.append(adsk.core.Point3D.create(x, y, z))
    return pts


class CutoutPreview(Preview):
    """Wireframe + crosshair preview (custom graphics) for one or more hex cutouts."""

    def clear(self, refresh: bool = True) -> None:
        super().clear(refresh=False)
        # Sweep any orphaned LazyTasks_Preview groups from active design
        try:
            design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
            if design:
                cgs = design.rootComponent.customGraphicsGroups
                for i in range(cgs.count - 1, -1, -1):
                    g = cgs.item(i)
                    if getattr(g, 'id', '') == _PREVIEW_GROUP_ID:
                        g.deleteMe()
        except Exception:
            pass
        if refresh:
            refresh_viewport()

    def update(
        self,
        design: adsk.fusion.Design,
        placement: Optional[TargetPlacement],
        across_flats_cm: float,
        depth_cm: float,
        angle_deg: float,
        extra_centers: Optional[List[Tuple[float, float, float]]] = None,
    ) -> None:
        centers = extra_centers if extra_centers is not None else ([placement.center] if placement else [])
        if (not centers or across_flats_cm <= 0 or depth_cm <= 0
                or placement.resolve_entities(design) is None):
            self.clear()
            return

        try:
            group = self.begin()
            if group is None:
                return
            group.id = _PREVIEW_GROUP_ID

            normal = placement.normal_vec()
            u_axis = placement.u_vec()
            v_axis = placement.v_vec()

            coords_list: List[float] = []
            ch = across_flats_cm * 0.22

            for ctr_tuple in centers:
                center = adsk.core.Point3D.create(*ctr_tuple)
                top_pts = _hex_vertices_3d(center, u_axis, v_axis, across_flats_cm, angle_deg, 0.002, normal)
                bot_pts = _hex_vertices_3d(center, u_axis, v_axis, across_flats_cm, angle_deg, -depth_cm, normal)

                for i in range(6):
                    j = (i + 1) % 6
                    coords_list.extend([top_pts[i].x, top_pts[i].y, top_pts[i].z,
                                        top_pts[j].x, top_pts[j].y, top_pts[j].z])
                    coords_list.extend([bot_pts[i].x, bot_pts[i].y, bot_pts[i].z,
                                        bot_pts[j].x, bot_pts[j].y, bot_pts[j].z])
                    coords_list.extend([top_pts[i].x, top_pts[i].y, top_pts[i].z,
                                        bot_pts[i].x, bot_pts[i].y, bot_pts[i].z])

                for axis in (u_axis, v_axis):
                    coords_list.extend([
                        center.x - axis.x * ch + normal.x * 0.003,
                        center.y - axis.y * ch + normal.y * 0.003,
                        center.z - axis.z * ch + normal.z * 0.003,
                        center.x + axis.x * ch + normal.x * 0.003,
                        center.y + axis.y * ch + normal.y * 0.003,
                        center.z + axis.z * ch + normal.z * 0.003,
                    ])

            cg_coords = adsk.fusion.CustomGraphicsCoordinates.create(coords_list)
            lines = group.addLines(cg_coords, [], False)
            lines.weight = 2.0
            is_snapped = bool(placement.snap_label) or (extra_centers is not None)
            color = (
                adsk.core.Color.create(16, 185, 129, 255)
                if is_snapped
                else adsk.core.Color.create(20, 184, 166, 255)
            )
            lines.color = adsk.fusion.CustomGraphicsSolidColorEffect.create(color)
            self.end()
        except Exception:
            self.clear()


def _to_native_space(
    face: adsk.fusion.BRepFace,
    body: adsk.fusion.BRepBody,
    centers: List[Tuple[float, float, float]],
    normal: adsk.core.Vector3D,
    u_axis: adsk.core.Vector3D,
    v_axis: adsk.core.Vector3D,
) -> Tuple[
    adsk.fusion.BRepFace,
    adsk.fusion.BRepBody,
    adsk.fusion.Component,
    List[adsk.core.Point3D],
    adsk.core.Vector3D,
    adsk.core.Vector3D,
    adsk.core.Vector3D,
]:
    """Convert occurrence proxy entities & world coordinates into the owning component's native space."""
    occ = face.assemblyContext
    native_face = face.nativeObject if (occ and face.nativeObject) else face
    native_body = body.nativeObject if (occ and body.nativeObject) else body
    comp = native_body.parentComponent

    n = normal.copy()
    u = u_axis.copy()
    v = v_axis.copy()
    pts = [adsk.core.Point3D.create(*c) for c in centers]

    if occ is not None:
        inv = occ.transform2.copy()
        inv.invert()
        for p in pts:
            p.transformBy(inv)
        n.transformBy(inv)
        u.transformBy(inv)
        v.transformBy(inv)

    n.normalize()
    u.normalize()
    v.normalize()
    return native_face, native_body, comp, pts, n, u, v


def _save_cutout_metadata(
    design: adsk.fusion.Design,
    cutout_id: str,
    record: Dict[str, Any],
) -> None:
    try:
        design.attributes.add(_ATTR_GROUP, cutout_id, json.dumps(record))
    except Exception:
        pass


def find_cutout_from_entities(design: adsk.fusion.Design, entities: list) -> Optional[Dict[str, Any]]:
    """Return saved cutout metadata dict if any entity in ``entities`` belongs to a LazyTasks cutout."""
    if not entities or not design:
        return None
    for ent in entities:
        cutout_id: Optional[str] = None
        try:
            if isinstance(ent, adsk.fusion.BRepFace):
                attr = ent.attributes.itemByName(_FACE_ATTR_GROUP, _FACE_ATTR_KEY)
                if attr is None and ent.nativeObject:
                    attr = ent.nativeObject.attributes.itemByName(_FACE_ATTR_GROUP, _FACE_ATTR_KEY)
                if attr:
                    cutout_id = attr.value
            elif isinstance(ent, adsk.fusion.ExtrudeFeature):
                attr = ent.attributes.itemByName(_FACE_ATTR_GROUP, _FACE_ATTR_KEY)
                if attr:
                    cutout_id = attr.value
        except Exception:
            pass

        if cutout_id:
            try:
                rec_attr = design.attributes.itemByName(_ATTR_GROUP, cutout_id)
                if rec_attr:
                    data = json.loads(rec_attr.value)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
    return None


def create_nut_cutout(
    design: adsk.fusion.Design,
    placement: TargetPlacement,
    across_flats_cm: float,
    depth_cm: float,
    angle_deg: float,
    feature_name: str = 'Fastener Cutout',
    centers: Optional[List[Tuple[float, float, float]]] = None,
    meta: Optional[Dict[str, Any]] = None,
    track_sketch: Optional[Callable[[adsk.fusion.Sketch], Any]] = None,
) -> Tuple[bool, str]:
    """Create one or more hex nut cutouts using Parametric or Direct Modeling workflow."""
    if across_flats_cm <= 0 or depth_cm <= 0:
        return False, 'Across-flats and depth must be greater than zero.'

    target_centers = centers if centers is not None else [placement.center]
    if not target_centers:
        return False, 'No target center points specified.'

    resolved = placement.resolve_entities(design)
    if resolved is None:
        return False, 'Selected face is no longer valid. Please re-select.'
    face, body, _ = resolved

    native_face, native_body, comp, pts, n, u, v = _to_native_space(
        face, body, target_centers,
        placement.normal_vec(), placement.u_vec(), placement.v_vec(),
    )

    cutout_id = (meta or {}).get('cutout_id') or uuid.uuid4().hex[:12]

    if design.designType == adsk.fusion.DesignTypes.ParametricDesignType:
        ok, msg, sk_tok, feat_tok = _cut_parametric(
            native_face, native_body, comp, pts, n, u, v,
            across_flats_cm, depth_cm, angle_deg, feature_name, cutout_id, track_sketch,
        )
    else:
        ok, msg = _cut_direct(
            native_body, comp, pts, n, u, v,
            across_flats_cm, depth_cm, angle_deg, feature_name, cutout_id,
        )
        sk_tok, feat_tok = '', ''

    if ok:
        record = dict(meta or {})
        record.update({
            'cutout_id': cutout_id,
            'face_token': placement.face_token,
            'body_token': placement.body_token,
            'centers': list(target_centers),
            'normal': list(placement.normal),
            'u_axis': list(placement.u_axis),
            'v_axis': list(placement.v_axis),
            'angle_deg': angle_deg,
            'sketch_token': sk_tok,
            'feature_token': feat_tok,
        })
        _save_cutout_metadata(design, cutout_id, record)

    return ok, msg


def _expand_groups(*features) -> List[adsk.fusion.TimelineGroup]:
    """Expand the collapsed timeline groups that hold ``features``; returns them."""
    groups: List[adsk.fusion.TimelineGroup] = []
    for feature in features:
        group = feature.timelineObject.parentGroup
        if group is not None and group.isCollapsed:
            group.isCollapsed = False
            groups.append(group)
    return groups


def _collapse_groups(groups: List[adsk.fusion.TimelineGroup]) -> None:
    for group in groups:
        try:
            if group.isValid:
                group.isCollapsed = True
        except Exception:
            pass


def update_nut_cutout(
    design: adsk.fusion.Design,
    cutout_data: Dict[str, Any],
    placement: TargetPlacement,
    across_flats_cm: float,
    depth_cm: float,
    angle_deg: float,
    feature_name: str = 'Fastener Cutout',
    centers: Optional[List[Tuple[float, float, float]]] = None,
    meta: Optional[Dict[str, Any]] = None,
    track_sketch: Optional[Callable[[adsk.fusion.Sketch], Any]] = None,
) -> Tuple[bool, str]:
    """Update a previously created LazyTasks cutout in Parametric or Direct Modeling mode."""
    cutout_id = cutout_data.get('cutout_id', '')
    target_centers = centers if centers is not None else [placement.center]

    if design.designType == adsk.fusion.DesignTypes.ParametricDesignType:
        sk_tok = cutout_data.get('sketch_token', '')
        feat_tok = cutout_data.get('feature_token', '')
        try:
            sks = design.findEntityByToken(sk_tok) if sk_tok else []
            feats = design.findEntityByToken(feat_tok) if feat_tok else []
            sketch = adsk.fusion.Sketch.cast(sks[0]) if sks else None
            feat = adsk.fusion.ExtrudeFeature.cast(feats[0]) if feats else None
        except Exception:
            sketch, feat = None, None

        if sketch is not None and feat is not None and sketch.isValid and feat.isValid:
            resolved = placement.resolve_entities(design)
            if resolved is None:
                return False, 'Target face is no longer valid.'
            face, body, _ = resolved
            _, _, _, pts, n, u, v = _to_native_space(
                face, body, target_centers,
                placement.normal_vec(), placement.u_vec(), placement.v_vec(),
            )
            # Items of a collapsed timeline group are not in the timeline (index -1)
            # and cannot be rolled to: keep the cutout's group open while editing.
            groups = _expand_groups(sketch, feat)
            try:
                sk_z = adsk.core.Vector3D.create(
                    sketch.transform.getCell(0, 2),
                    sketch.transform.getCell(1, 2),
                    sketch.transform.getCell(2, 2),
                )
                sk_z.normalize()
                cut_sign = -1.0 if sk_z.dotProduct(n) > 0 else 1.0

                sketch.timelineObject.rollTo(False)
                lines = sketch.sketchCurves.sketchLines
                if lines.count == 6 * len(pts):
                    # Move existing hexagon vertices in-place so ExtrudeFeature profile stays intact
                    sketch.isComputeDeferred = True
                    try:
                        for c_idx, center in enumerate(pts):
                            pts_3d = _hex_vertices_3d(center, u, v, across_flats_cm, angle_deg)
                            pts_sk = [sketch.modelToSketchSpace(p) for p in pts_3d]
                            for i in range(6):
                                line = lines.item(c_idx * 6 + i)
                                sp = line.startSketchPoint
                                target_pt = adsk.core.Point3D.create(pts_sk[i].x, pts_sk[i].y, 0)
                                delta = sp.geometry.vectorTo(target_pt)
                                if delta.length > 1e-7:
                                    sp.move(delta)
                    finally:
                        sketch.isComputeDeferred = False
                else:
                    # Different pocket count: rebuild sketch & extrude
                    feat.deleteMe()
                    for i in range(lines.count - 1, -1, -1):
                        lines.item(i).deleteMe()
                    sketch.isComputeDeferred = True
                    try:
                        for center in pts:
                            pts_3d = _hex_vertices_3d(center, u, v, across_flats_cm, angle_deg)
                            pts_sk = [sketch.modelToSketchSpace(p) for p in pts_3d]
                            for i in range(6):
                                p1 = pts_sk[i]
                                p2 = pts_sk[(i + 1) % 6]
                                lines.addByTwoPoints(
                                    adsk.core.Point3D.create(p1.x, p1.y, 0),
                                    adsk.core.Point3D.create(p2.x, p2.y, 0),
                                )
                    finally:
                        sketch.isComputeDeferred = False
                    profile_coll = adsk.core.ObjectCollection.create()
                    for center in pts:
                        c_sk = sketch.modelToSketchSpace(center)
                        prof = _find_profile_containing(sketch.profiles, c_sk)
                        if prof is not None:
                            profile_coll.add(prof)
                    extrudes = sketch.parentComponent.features.extrudeFeatures
                    ext_in = extrudes.createInput(
                        profile_coll.item(0) if profile_coll.count == 1 else profile_coll,
                        adsk.fusion.FeatureOperations.CutFeatureOperation,
                    )
                    ext_in.participantBodies = [body]
                    ext_in.setOneSideExtent(
                        adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(depth_cm * cut_sign)),
                        adsk.fusion.ExtentDirections.PositiveExtentDirection,
                    )
                    feat = extrudes.add(ext_in)
                    feat_tok = feat.entityToken if feat else ''

                if feat and feat.isValid:
                    feat.timelineObject.rollTo(True)
                    dist_ext = adsk.fusion.DistanceExtentDefinition.cast(feat.extentOne)
                    if dist_ext and dist_ext.distance:
                        dist_ext.distance.value = depth_cm * cut_sign
                    feat.name = feature_name

                sketch.name = f'{feature_name} Sketch'
                design.timeline.moveToEnd()

                for fi in range(feat.faces.count):
                    try:
                        feat.faces.item(fi).attributes.add(_FACE_ATTR_GROUP, _FACE_ATTR_KEY, cutout_id)
                    except Exception:
                        pass

                record = dict(meta or {})
                record.update({
                    'cutout_id': cutout_id,
                    'face_token': placement.face_token,
                    'body_token': placement.body_token,
                    'centers': list(target_centers),
                    'normal': list(placement.normal),
                    'u_axis': list(placement.u_axis),
                    'v_axis': list(placement.v_axis),
                    'angle_deg': angle_deg,
                    'sketch_token': sk_tok,
                    'feature_token': feat_tok,
                })
                _save_cutout_metadata(design, cutout_id, record)
                return True, f'Updated parametric {feature_name}.'
            except Exception as ex:
                try:
                    design.timeline.moveToEnd()
                except Exception:
                    pass
                return False, f'Failed to update parametric cutout: {ex}'
            finally:
                _collapse_groups(groups)

    # Direct Modeling update: heal-delete tagged pocket faces, then re-cut
    resolved = placement.resolve_entities(design)
    if resolved is None:
        return False, 'Target body is no longer valid.'
    face, body, comp = resolved
    native_face, native_body, native_comp, pts, n, u, v = _to_native_space(
        face, body, target_centers,
        placement.normal_vec(), placement.u_vec(), placement.v_vec(),
    )

    if cutout_id:
        old_faces = adsk.core.ObjectCollection.create()
        for i in range(native_body.faces.count):
            f = native_body.faces.item(i)
            attr = f.attributes.itemByName(_FACE_ATTR_GROUP, _FACE_ATTR_KEY)
            if attr and attr.value == cutout_id:
                old_faces.add(f)
        if old_faces.count > 0:
            try:
                native_comp.features.deleteFaceFeatures.add(old_faces)
            except Exception as ex:
                return False, f'Could not heal existing direct cutout faces: {ex}'

    ok, msg = _cut_direct(
        native_body, native_comp, pts, n, u, v,
        across_flats_cm, depth_cm, angle_deg, feature_name, cutout_id,
    )
    if ok:
        record = dict(meta or {})
        record.update({
            'cutout_id': cutout_id,
            'face_token': placement.face_token,
            'body_token': placement.body_token,
            'centers': list(target_centers),
            'normal': list(placement.normal),
            'u_axis': list(placement.u_axis),
            'v_axis': list(placement.v_axis),
            'angle_deg': angle_deg,
            'sketch_token': '',
            'feature_token': '',
        })
        _save_cutout_metadata(design, cutout_id, record)
        return True, msg.replace('Created', 'Updated')
    return ok, msg


def _cut_parametric(
    face: adsk.fusion.BRepFace,
    body: adsk.fusion.BRepBody,
    comp: adsk.fusion.Component,
    centers: List[adsk.core.Point3D],
    normal: adsk.core.Vector3D,
    u_axis: adsk.core.Vector3D,
    v_axis: adsk.core.Vector3D,
    across_flats_cm: float,
    depth_cm: float,
    angle_deg: float,
    feature_name: str,
    cutout_id: str,
    track_sketch: Optional[Callable[[adsk.fusion.Sketch], Any]] = None,
) -> Tuple[bool, str, str, str]:
    """Parametric Modeling path: Single Sketch on planar face (deferred compute) + Extrude Cut."""
    sketch = comp.sketches.add(face)
    if track_sketch is not None:
        track_sketch(sketch)
    sketch.name = f'{feature_name} Sketch'

    sk_transform = sketch.transform
    sk_z = adsk.core.Vector3D.create(
        sk_transform.getCell(0, 2),
        sk_transform.getCell(1, 2),
        sk_transform.getCell(2, 2),
    )
    sk_z.normalize()
    cut_into_body_sign = -1.0 if sk_z.dotProduct(normal) > 0 else 1.0

    sketch.isComputeDeferred = True
    try:
        lines = sketch.sketchCurves.sketchLines
        for center in centers:
            pts_3d = _hex_vertices_3d(center, u_axis, v_axis, across_flats_cm, angle_deg)
            pts_sk = [sketch.modelToSketchSpace(p) for p in pts_3d]
            for i in range(6):
                p1 = pts_sk[i]
                p2 = pts_sk[(i + 1) % 6]
                lines.addByTwoPoints(
                    adsk.core.Point3D.create(p1.x, p1.y, 0),
                    adsk.core.Point3D.create(p2.x, p2.y, 0),
                )
    finally:
        sketch.isComputeDeferred = False

    profile_coll = adsk.core.ObjectCollection.create()
    for center in centers:
        center_sk = sketch.modelToSketchSpace(center)
        prof = _find_profile_containing(sketch.profiles, center_sk)
        if prof is not None:
            profile_coll.add(prof)

    if profile_coll.count == 0:
        return False, 'Failed to locate closed hexagon profile(s) in sketch.', '', ''

    extrudes = comp.features.extrudeFeatures
    ext_input = extrudes.createInput(
        profile_coll,
        adsk.fusion.FeatureOperations.CutFeatureOperation,
    )
    ext_input.participantBodies = [body]
    dist_val = adsk.core.ValueInput.createByReal(depth_cm * cut_into_body_sign)
    extent = adsk.fusion.DistanceExtentDefinition.create(dist_val)
    ext_input.setOneSideExtent(extent, adsk.fusion.ExtentDirections.PositiveExtentDirection)

    feat = extrudes.add(ext_input)
    sk_tok = sketch.entityToken
    feat_tok = ''
    if feat is not None:
        feat.name = feature_name
        feat_tok = feat.entityToken
        try:
            feat.attributes.add(_FACE_ATTR_GROUP, _FACE_ATTR_KEY, cutout_id)
            for i in range(feat.faces.count):
                feat.faces.item(i).attributes.add(_FACE_ATTR_GROUP, _FACE_ATTR_KEY, cutout_id)
        except Exception:
            pass

    count_msg = f' ({len(centers)}x)' if len(centers) > 1 else ''
    return True, f'Created parametric {feature_name}{count_msg}.', sk_tok, feat_tok


def _find_profile_containing(
    profiles: adsk.fusion.Profiles,
    pt: adsk.core.Point3D,
) -> Optional[adsk.fusion.Profile]:
    """Find the sketch profile whose bounding box contains ``pt`` (smallest area if nested)."""
    best: Optional[adsk.fusion.Profile] = None
    best_area = float('inf')
    for i in range(profiles.count):
        prof = profiles.item(i)
        bb = prof.boundingBox
        if bb.minPoint.x <= pt.x <= bb.maxPoint.x and bb.minPoint.y <= pt.y <= bb.maxPoint.y:
            area = (bb.maxPoint.x - bb.minPoint.x) * (bb.maxPoint.y - bb.minPoint.y)
            if area < best_area:
                best_area = area
                best = prof
    return best


def _cut_direct(
    body: adsk.fusion.BRepBody,
    comp: adsk.fusion.Component,
    centers: List[adsk.core.Point3D],
    normal: adsk.core.Vector3D,
    u_axis: adsk.core.Vector3D,
    v_axis: adsk.core.Vector3D,
    across_flats_cm: float,
    depth_cm: float,
    angle_deg: float,
    feature_name: str,
    cutout_id: str,
) -> Tuple[bool, str]:
    """Direct Modeling path: Pure TemporaryBRepManager 3-box intersection hex prisms + Combine Cut."""
    tbrep = adsk.fusion.TemporaryBRepManager.get()

    before_tokens = set()
    for i in range(body.faces.count):
        try:
            before_tokens.add(body.faces.item(i).entityToken)
        except Exception:
            pass

    n = normal.copy()
    n.normalize()
    overshoot = 0.001
    total_h = depth_cm + overshoot
    mid_offset = -(depth_cm - overshoot) * 0.5
    box_len = across_flats_cm * 2.5

    tools = adsk.core.ObjectCollection.create()
    for center in centers:
        mid_pt = adsk.core.Point3D.create(
            center.x + n.x * mid_offset,
            center.y + n.y * mid_offset,
            center.z + n.z * mid_offset,
        )
        prism: Optional[adsk.fusion.BRepBody] = None
        for k in range(3):
            theta = math.radians(angle_deg + k * 60.0)
            c, s = math.cos(theta), math.sin(theta)
            dir_l = adsk.core.Vector3D.create(
                u_axis.x * c + v_axis.x * s,
                u_axis.y * c + v_axis.y * s,
                u_axis.z * c + v_axis.z * s,
            )
            dir_l.normalize()
            dir_w = n.crossProduct(dir_l)
            dir_w.normalize()

            obb = adsk.core.OrientedBoundingBox3D.create(
                mid_pt,
                dir_l,
                dir_w,
                box_len,
                across_flats_cm,
                total_h,
            )
            box = tbrep.createBox(obb)
            if prism is None:
                prism = box
            else:
                tbrep.booleanOperation(prism, box, adsk.fusion.BooleanTypes.IntersectionBooleanType)

        if prism is not None:
            tools.add(comp.bRepBodies.add(prism))

    if tools.count == 0:
        return False, 'Failed to construct direct B-Rep hex prism(s).'

    combines = comp.features.combineFeatures
    comb_input = combines.createInput(body, tools)
    comb_input.operation = adsk.fusion.FeatureOperations.CutFeatureOperation
    comb_input.isKeepToolBodies = False
    feat = combines.add(comb_input)
    if feat is not None:
        feat.name = feature_name

    # Tag newly created pocket faces for Edit Existing
    for i in range(body.faces.count):
        try:
            f = body.faces.item(i)
            if f.entityToken not in before_tokens:
                f.attributes.add(_FACE_ATTR_GROUP, _FACE_ATTR_KEY, cutout_id)
        except Exception:
            pass

    count_msg = f' ({len(centers)}x)' if len(centers) > 1 else ''
    return True, f'Created direct-modeling {feature_name}{count_msg}.'
