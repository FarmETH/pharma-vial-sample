"""Reusable pharma vial: model, materials, label/cap variants, stills.
Run: Blender -b -P vial.py -- <mode> [samples]
modes: test | hero | singles | detail | turn
Units: 1 Blender unit = 10 cm (vial body radius 0.12 = 12 mm).
"""
import bpy, bmesh, math, sys, os
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'renders')
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['test']
MODE = argv[0]
SAMPLES = int(argv[1]) if len(argv) > 1 else 200
K = float(argv[2]) if len(argv) > 2 else 0.34
WS = float(argv[3]) if len(argv) > 3 else 0.02
GLASS_TINT = float(os.environ.get('GLASS_TINT', '18'))
LABEL_BACK_GLOW = float(os.environ.get('LABEL_BACK_GLOW', '0.35'))

VARIANTS = {
    'blue':  dict(cap=(0.035, 0.115, 0.50, 1), label='label-blue.png'),
    'red':   dict(cap=(0.52, 0.025, 0.045, 1), label='label-red.png'),
    'amber': dict(cap=(0.58, 0.26, 0.012, 1), label='label-amber.png'),
    'green': dict(cap=(0.020, 0.30, 0.13, 1), label='label-green.png'),
}

# ---------- scene reset ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons['cycles'].preferences
try:
    prefs.compute_device_type = 'METAL'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    scene.cycles.device = 'GPU'
except Exception as e:
    print('GPU setup failed, CPU:', e)
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 24
scene.cycles.transmission_bounces = 24
scene.cycles.glossy_bounces = 12
scene.cycles.transparent_max_bounces = 24
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception as e:
    print('view', e)


def set_in(node, names, value):
    for n in names if isinstance(names, (list, tuple)) else [names]:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return
    print('missing input', names)


def principled(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes['Principled BSDF']


# ---------- materials ----------
def mat_glass():
    m, b = principled('Glass')
    set_in(b, 'Base Color', (1, 1, 1, 1))
    set_in(b, 'Roughness', 0.0)
    set_in(b, 'IOR', 1.50)
    set_in(b, ['Transmission Weight', 'Transmission'], 1.0)
    # faint blue-green body tint: longer path at the edges reads darker,
    # which draws the glass outline the way real borosilicate does
    nt = m.node_tree
    va = nt.nodes.new('ShaderNodeVolumeAbsorption')
    va.inputs['Color'].default_value = (0.80, 0.90, 0.88, 1)
    va.inputs['Density'].default_value = GLASS_TINT
    nt.links.new(va.outputs[0], nt.nodes['Material Output'].inputs['Volume'])
    return m


def mat_liquid():
    m, b = principled('Liquid')
    set_in(b, 'Base Color', (0.985, 0.99, 1.0, 1))
    set_in(b, 'Roughness', 0.0)
    set_in(b, 'IOR', 1.335)
    set_in(b, ['Transmission Weight', 'Transmission'], 1.0)
    return m


def mat_rubber():
    m, b = principled('Rubber')
    set_in(b, 'Base Color', (0.16, 0.165, 0.175, 1))
    set_in(b, 'Roughness', 0.62)
    return m


def mat_alu():
    m, b = principled('Aluminium')
    set_in(b, 'Base Color', (0.80, 0.81, 0.82, 1))
    set_in(b, 'Metallic', 1.0)
    set_in(b, 'Roughness', 0.28)
    # fine brushed look: stretched noise into roughness
    nt = m.node_tree
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1, 1, 260)
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 9
    nz.inputs['Detail'].default_value = 6
    rmp = nt.nodes.new('ShaderNodeMapRange')
    rmp.inputs['To Min'].default_value = 0.20
    rmp.inputs['To Max'].default_value = 0.38
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
    nt.links.new(nz.outputs[0], rmp.inputs['Value'])
    nt.links.new(rmp.outputs[0], b.inputs['Roughness'])
    return m


def mat_cap(name, color):
    m, b = principled('Cap_' + name)
    set_in(b, 'Base Color', color)
    set_in(b, 'Roughness', 0.34)
    set_in(b, ['Coat Weight', 'Clearcoat'], 0.25)
    return m


def mat_label(name, png):
    """Printed face outside; plain white paper back on the inside face so the
    label never shows as a dark band when seen through glass and liquid."""
    m, b = principled('Label_' + name)
    nt = m.node_tree
    out = nt.nodes['Material Output']
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(os.path.join(HERE, png))
    tex.extension = 'EXTEND'
    nt.links.new(tex.outputs['Color'], b.inputs['Base Color'])
    set_in(b, 'Roughness', 0.42)
    set_in(b, ['Coat Weight', 'Clearcoat'], 0.15)
    set_in(b, ['Coat Roughness', 'Clearcoat Roughness'], 0.25)
    # inner side = shading normal points toward the vial axis
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    vt = nt.nodes.new('ShaderNodeVectorTransform')
    vt.vector_type = 'NORMAL'; vt.convert_from = 'WORLD'; vt.convert_to = 'OBJECT'
    nt.links.new(geo.outputs['Normal'], vt.inputs['Vector'])
    tc = nt.nodes.new('ShaderNodeTexCoord')
    flat = nt.nodes.new('ShaderNodeVectorMath'); flat.operation = 'MULTIPLY'
    flat.inputs[1].default_value = (1, 1, 0)
    nt.links.new(tc.outputs['Object'], flat.inputs[0])
    dot = nt.nodes.new('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'
    nt.links.new(vt.outputs['Vector'], dot.inputs[0])
    nt.links.new(flat.outputs['Vector'], dot.inputs[1])
    lt = nt.nodes.new('ShaderNodeMath'); lt.operation = 'LESS_THAN'
    lt.inputs[1].default_value = 0.0
    nt.links.new(dot.outputs['Value'], lt.inputs[0])
    back_d = nt.nodes.new('ShaderNodeBsdfDiffuse')
    back_d.inputs['Color'].default_value = (0.86, 0.86, 0.85, 1)
    back_t = nt.nodes.new('ShaderNodeBsdfTranslucent')
    back_t.inputs['Color'].default_value = (0.9, 0.9, 0.88, 1)
    back0 = nt.nodes.new('ShaderNodeMixShader')
    back0.inputs[0].default_value = 0.6
    nt.links.new(back_d.outputs[0], back0.inputs[1])
    nt.links.new(back_t.outputs[0], back0.inputs[2])
    # paper back glows softly with the light coming through it
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (1, 1, 0.99, 1)
    em.inputs['Strength'].default_value = LABEL_BACK_GLOW
    back = nt.nodes.new('ShaderNodeAddShader')
    nt.links.new(back0.outputs[0], back.inputs[0])
    nt.links.new(em.outputs[0], back.inputs[1])
    ft = nt.nodes.new('ShaderNodeBsdfTranslucent')
    ft.inputs['Color'].default_value = (0.9, 0.9, 0.9, 1)
    front = nt.nodes.new('ShaderNodeMixShader')
    front.inputs[0].default_value = 0.06
    nt.links.new(b.outputs[0], front.inputs[1])
    nt.links.new(ft.outputs[0], front.inputs[2])
    mix = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(lt.outputs[0], mix.inputs[0])
    nt.links.new(front.outputs[0], mix.inputs[1])
    nt.links.new(back.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    return m


# ---------- geometry ----------
def lathe(name, profile, mat, steps=160, sharp=38):
    """Revolve (r, z) profile around Z. Profile order defines outward normals."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        r = max(r, 1e-5)
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / steps),
                                    r * math.sin(2 * math.pi * i / steps), z)) for i in range(steps)])
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(steps):
            j = (i + 1) % steps
            try:
                bm.faces.new((a[i], a[j], b[j], b[i]))
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(sharp))
    except Exception as e:
        print('sharp', e)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def arc(c, r, a0, a1, n=8):
    """points on a circle arc in the (r,z) plane, angles in degrees"""
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def smooth_path(pts, n=14):
    """Catmull-Rom through control points for the shoulder curves"""
    out = []
    P = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = map(Vector, (P[i - 1], P[i], P[i + 1], P[i + 2]))
        for k in range(n):
            t = k / n
            v = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
            out.append((v.x, v.y))
    out.append(tuple(pts[-1]))
    return out


R, H, T = 0.12, 0.40, 0.011        # body radius, body height, wall thickness
NR, NZ = 0.066, 0.475              # neck radius, neck start height
LR, LZ0, LZ1 = 0.100, 0.512, 0.552  # lip radius, lip bottom/top
BORE = 0.052


def build_vial(name, variant, loc=(0, 0, 0), rot=0.0):
    v = VARIANTS[variant]
    parent = bpy.data.objects.new(name, None)
    scene.collection.objects.link(parent)
    parent.location = loc
    parent.rotation_euler[2] = rot

    outer = [(0, 0.014), (0.05, 0.012), (0.085, 0.006)]
    outer += arc((R - 0.014, 0.014), 0.014, -90, 0, 8)          # heel
    outer += [(R, H)]
    outer += smooth_path([(R, H), (R - 0.004, H + 0.022), (R - 0.022, H + 0.048), (NR + 0.012, NZ - 0.012), (NR, NZ)])[1:]
    outer += [(NR, LZ0 - 0.006)]
    outer += arc((LR - 0.008, LZ0 + 0.008), 0.008, -90, 0, 6)   # lip underside
    outer += arc((LR - 0.008, LZ1 - 0.008), 0.008, 0, 90, 6)    # lip top edge
    inner = [(BORE + 0.004, LZ1), (BORE, LZ1 - 0.006), (BORE, NZ + 0.002)]
    inner += smooth_path([(BORE, NZ + 0.002), (BORE + 0.012, NZ - 0.016), (R - T - 0.022, H + 0.044), (R - T - 0.003, H + 0.016), (R - T, H - 0.004)])[1:]
    inner += [(R - T, 0.034)]
    inner += arc((R - T - 0.012, 0.034), 0.012, 0, -90, 8)
    inner += [(0.05, 0.023), (0, 0.025)]
    glass = lathe(name + '_glass', outer + inner, MATS['glass'])

    fill = 0.362   # meniscus well above the label top (0.285)
    lr = R - T + 0.0025   # overlap slightly into the glass: no air gap artefact
    liq = [(0, 0.024), (0.05, 0.022)]
    liq += arc((lr - 0.012, 0.0335), 0.012, -90, 0, 8)
    liq += [(lr, fill + 0.004), (lr - 0.004, fill + 0.0015), (lr - 0.012, fill), (0, fill)]
    liquid = lathe(name + '_liquid', liq, MATS['liquid'])

    st = [(0, NZ + 0.012), (BORE + 0.0015, NZ + 0.012), (BORE + 0.0015, LZ1), (LR - 0.004, LZ1),
          (LR - 0.004, LZ1 + 0.020), (0.03, LZ1 + 0.020), (0.026, LZ1 + 0.016), (0, LZ1 + 0.016)]
    stopper = lathe(name + '_stopper', st, MATS['rubber'], sharp=30)

    ar = LR + 0.0035
    cr = [(NR + 0.004, LZ0 - 0.010), (LR - 0.012, LZ0 - 0.008)]
    cr += arc((ar - 0.007, LZ0 - 0.001), 0.007, -90, 0, 6)
    cr += [(ar, LZ1 + 0.014)]
    cr += arc((ar - 0.006, LZ1 + 0.016), 0.006, 0, 90, 6)
    cr += [(0.040, LZ1 + 0.022), (0.040, LZ1 + 0.0205), (ar - 0.008, LZ1 + 0.0205)]
    crimp = lathe(name + '_crimp', cr, MATS['alu'], sharp=30)

    cz = LZ1 + 0.022
    capr = ar + 0.004
    cp = [(0, cz), (capr - 0.002, cz), (capr, cz + 0.002), (capr, cz + 0.016)]
    cp += arc((capr - 0.006, cz + 0.017), 0.006, 0, 90, 8)
    cp += [(0.02, cz + 0.023), (0, cz + 0.0225)]
    cap = lathe(name + '_cap', cp, MATS['cap_' + variant], sharp=40)

    # label: wrap-around strip with UVs
    lh, lz = 0.19, 0.095
    lw = lh * 2244 / 600
    rr = R + 0.0009
    arcang = lw / rr
    centre_u = 970 / 2244
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new('UV')
    n = 220
    cols = []
    for i in range(n + 1):
        u = i / n
        th = -math.pi / 2 + (u - centre_u) * arcang
        x, y = rr * math.cos(th), rr * math.sin(th)
        cols.append((bm.verts.new((x, y, lz)), bm.verts.new((x, y, lz + lh)), u))
    for (a0, a1, u0), (b0, b1, u1) in zip(cols[:-1], cols[1:]):
        f = bm.faces.new((a0, b0, b1, a1))
        for loop, uv in zip(f.loops, ((u0, 0), (u1, 0), (u1, 1), (u0, 1))):
            loop[uvl].uv = uv
    me = bpy.data.meshes.new(name + '_label')
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(MATS['label_' + variant])
    label = bpy.data.objects.new(name + '_label', me)
    scene.collection.objects.link(label)
    sol = label.modifiers.new('thick', 'SOLIDIFY')
    sol.thickness = 0.0012
    sol.offset = 1

    for ob in (glass, liquid, stopper, crimp, cap, label):
        ob.parent = parent
    return parent


MATS = dict(glass=mat_glass(), liquid=mat_liquid(), rubber=mat_rubber(), alu=mat_alu())
for k, v in VARIANTS.items():
    MATS['cap_' + k] = mat_cap(k, v['cap'])
    MATS['label_' + k] = mat_label(k, v['label'])


# ---------- lighting: controlled product-glass setup ----------
def area(name, loc, target, size, power, color=(1, 1, 1), shape='RECTANGLE'):
    l = bpy.data.lights.new(name, 'AREA')
    l.shape = shape
    l.size, l.size_y = size
    l.energy = power
    l.color = color
    ob = bpy.data.objects.new(name, l)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    try:
        ob.visible_camera = False   # never seen directly, only in reflections
    except Exception:
        pass
    return ob


def setup_world(strength=0.15):
    """Plain neutral world: nothing recognisable can reflect in the glass."""
    w = bpy.data.worlds.new('W')
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.80, 0.82, 0.85, 1)
    bg.inputs['Strength'].default_value = strength


def softboxes(target=(0, 0, 0.29), k=1.0, spread=1.0):
    # two tall narrow strips, left and right, slightly in front of the vials:
    # one clean full-height vertical highlight per side of each vial
    area('StripL', (-1.05 * spread, -0.75, 0.32), target, (0.16, 1.9), 70 * k)
    area('StripR', (1.05 * spread, -0.75, 0.32), target, (0.16, 1.9), 62 * k)
    # big overhead box: caps, meniscus, soft contact shadows
    area('Top', (0.0, -0.15, 1.75), (0, -0.05, 0), (1.5, 1.1), 95 * k)
    # broad soft light washing the back of the sweep: background glows
    # gently behind the glass, giving a soft gradient
    area('Sweep', (0.0, 0.55, 1.9), (0, 2.3, 0.4), (3.0, 1.2), 160 * k)


def flags(spread=1.0, x=1.45, y=0.80, w=1.1, h=2.2):
    """Big black cards side-behind the set, hidden from camera, diffuse and
    shadows. Glass edges (grazing reflection + edge refraction) pick them up
    as thin dark outlines: classic bright-field glass definition."""
    m = bpy.data.materials.get('Flag')
    if m is None:
        m, b = principled('Flag')
        set_in(b, 'Base Color', (0.004, 0.004, 0.004, 1))
        set_in(b, 'Roughness', 0.9)
    for sx in (-1, 1):
        loc = Vector((sx * x * spread, y, 0.45))
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
        f = bpy.context.object
        f.scale = (w, h, 1)
        d = (Vector((0, 0, 0.45)) - loc).normalized()
        f.rotation_euler = (math.radians(90), 0, math.atan2(d.y, d.x) - math.pi / 2)
        f.data.materials.append(m)
        f.visible_camera = False
        f.visible_shadow = False
        f.visible_diffuse = False


def edge_cards(x, y, cam, gap=0.27, dist=0.32, w=0.14, h=0.9):
    """Two narrow black cards behind a vial, hidden from camera and lighting.
    Refraction at the glass edges picks them up as thin dark lines."""
    m = bpy.data.materials.get('Flag')
    if m is None:
        m, b = principled('Flag')
        set_in(b, 'Base Color', (0.004, 0.004, 0.004, 1))
        set_in(b, 'Roughness', 0.9)
    d = (Vector((x, y, 0)) - Vector((cam[0], cam[1], 0))).normalized()
    side = Vector((d.y, -d.x, 0))
    for sx in (-1, 1):
        c = Vector((x, y, 0.32)) + d * dist + side * sx * gap
        bpy.ops.mesh.primitive_plane_add(size=1, location=c)
        f = bpy.context.object
        f.scale = (w, h, 1)
        f.rotation_euler = (math.radians(90), 0, math.atan2(d.y, d.x) - math.pi / 2)
        f.data.materials.append(m)
        f.visible_camera = False
        f.visible_shadow = False
        f.visible_diffuse = False


def cyclorama(color=(0.70, 0.715, 0.735, 1)):
    """One seamless mesh: floor curving up into the back wall, big radius."""
    prof = [(-6.0, 0.0), (0.7, 0.0)]
    rad = 1.6
    prof += [(0.7 + rad * math.sin(math.radians(a)), rad - rad * math.cos(math.radians(a))) for a in range(4, 91, 4)]
    prof += [(0.7 + rad, 6.0)]
    bm = bmesh.new()
    xs = (-9.0, 9.0)
    rows = [[bm.verts.new((x, y, z)) for x in xs] for y, z in prof]
    for a, b in zip(rows[:-1], rows[1:]):
        bm.faces.new((a[0], a[1], b[1], b[0]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('Cyc')
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new('Cyc', me)
    scene.collection.objects.link(ob)
    # normals must face up / toward camera
    if me.polygons[0].normal.z < 0:
        me.flip_normals()
    m, b = principled('CycMatte')
    set_in(b, 'Base Color', color)
    set_in(b, 'Roughness', 0.5)
    set_in(b, ['Specular IOR Level', 'Specular'], 0.25)
    me.materials.append(m)
    return ob


def shadow_catcher():
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
    g = bpy.context.object
    g.is_shadow_catcher = True
    return g


def camera(loc, target, lens=85, fstop=None, focus_off=0.0):
    c = bpy.data.cameras.new('Cam')
    c.lens = lens
    c.sensor_fit = 'AUTO'
    ob = bpy.data.objects.new('Cam', c)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    if fstop:
        c.dof.use_dof = True
        c.dof.focus_distance = (Vector(target) - Vector(loc)).length - focus_off
        c.dof.aperture_fstop = fstop
    scene.camera = ob
    return ob


def face_cam(x, y, cam_xy):
    """Z rotation so the label's main panel (local -Y) faces the camera."""
    dx, dy = cam_xy[0] - x, cam_xy[1] - y
    return math.atan2(dx, -dy)


def render(path, w, h, transparent):
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.cycles.film_transparent_glass = transparent
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA' if transparent else 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print('WROTE', path)


os.makedirs(OUT, exist_ok=True)
CAM_HERO = (0.0, -3.35, 0.62)

if MODE in ('test', 'hero'):
    setup_world(WS)
    softboxes(k=K)
    flags()
    cyclorama()
    for name, var, x, y in (('V_blue', 'blue', 0, -0.10), ('V_red', 'red', -0.33, 0.12), ('V_amber', 'amber', 0.33, 0.12)):
        build_vial(name, var, (x, y, 0), face_cam(x, y, CAM_HERO))
    camera(CAM_HERO, (0, 0, 0.275), lens=78, fstop=8, focus_off=0.0)
    if MODE == 'test':
        render(os.path.join(OUT, 'test.png'), 900, 600, False)
    else:
        render(os.path.join(OUT, 'hero.png'), 2400, 1600, False)

elif MODE in ('lineup', 'lineuptest'):
    setup_world(WS)
    softboxes(k=K, spread=1.25)
    flags(spread=1.3)
    cyclorama()
    cam = (0.0, -3.8, 0.66)
    for i, var in enumerate(('red', 'blue', 'green', 'amber')):
        x = (i - 1.5) * 0.30
        build_vial('V_' + var, var, (x, 0, 0), face_cam(x, 0, cam))
    camera(cam, (0, 0, 0.27), lens=80, fstop=8)
    if MODE == 'lineuptest':
        render(os.path.join(OUT, 'test-lineup.png'), 900, 600, False)
    else:
        render(os.path.join(OUT, 'lineup.png'), 2400, 1600, False)

elif MODE in ('singles', 'singlestest'):
    setup_world(WS)
    softboxes(k=K)
    flags()
    shadow_catcher()
    cam = (0.0, -2.6, 0.52)
    camera(cam, (0, 0, 0.29), lens=100)
    only = argv[4:] or list(VARIANTS)
    for k in only:
        p = build_vial('V_' + k, k, (0, 0, 0), 0.0)
        if MODE == 'singlestest':
            render(os.path.join(OUT, f'test-single-{k}.png'), 600, 780, True)
        else:
            render(os.path.join(OUT, f'vial-{k}-transparent.png'), 1500, 1950, True)
        for c in list(p.children):
            bpy.data.objects.remove(c, do_unlink=True)
        bpy.data.objects.remove(p, do_unlink=True)

elif MODE in ('detail', 'detailtest'):
    setup_world(WS)
    softboxes(target=(0, 0, 0.45), k=K)
    flags()
    cyclorama()
    build_vial('V_blue', 'blue', (0, 0, 0), math.radians(-28))
    build_vial('V_red', 'red', (0.42, 0.55, 0), math.radians(10))
    camera((-0.50, -1.15, 0.78), (0.0, 0, 0.50), lens=90, fstop=2.2, focus_off=0.10)
    if MODE == 'detailtest':
        render(os.path.join(OUT, 'test-detail.png'), 900, 600, False)
    else:
        render(os.path.join(OUT, 'detail.png'), 2400, 1600, False)

elif MODE in ('turn', 'turntest'):
    setup_world(WS)
    softboxes(k=K)
    flags()
    cyclorama()
    p = build_vial('V_blue', 'blue', (0, 0, 0), 0)
    camera((0.0, -2.55, 0.52), (0, 0, 0.29), lens=100)
    N = 60
    scene.frame_start, scene.frame_end = 1, N
    p.rotation_euler[2] = 0
    p.keyframe_insert('rotation_euler', frame=1)
    p.rotation_euler[2] = 2 * math.pi
    p.keyframe_insert('rotation_euler', frame=N + 1)
    try:
        for fc in p.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'
    except Exception:
        try:
            for layer in p.animation_data.action.layers:
                for strip in layer.strips:
                    for cb in strip.channelbags:
                        for fc in cb.fcurves:
                            for kp in fc.keyframe_points:
                                kp.interpolation = 'LINEAR'
        except Exception as e:
            print('fcurves', e)
    scene.render.resolution_x, scene.render.resolution_y = 720, 900
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    if MODE == 'turntest':
        scene.frame_set(16)
        render(os.path.join(OUT, 'test-turn.png'), 720, 900, False)
    else:
        scene.render.filepath = os.path.join(OUT, 'turn', 'f_')
        bpy.ops.render.render(animation=True)

elif MODE == 'export':
    # one clean vial per variant for Cinema 4D / other DCCs
    src = os.path.join(os.path.dirname(HERE), 'source')
    for k in VARIANTS:
        # plain Principled -> output so FBX/OBJ carry the label texture
        nt = MATS['label_' + k].node_tree
        nt.links.new(nt.nodes['Principled BSDF'].outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    for i, k in enumerate(VARIANTS):
        build_vial('Vial_' + k, k, (i * 0.32, 0, 0), 0.0)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.fbx(filepath=os.path.join(src, 'corvanta-vial.fbx'), use_selection=False,
                             apply_unit_scale=True, use_mesh_modifiers=True, path_mode='COPY', embed_textures=True,
                             global_scale=10.0)
    bpy.ops.wm.obj_export(filepath=os.path.join(src, 'corvanta-vial.obj'), apply_modifiers=True,
                          export_materials=True, path_mode='COPY', global_scale=10.0)

if MODE not in ('test', 'singlestest', 'detailtest', 'turntest', 'lineuptest'):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(HERE), 'source', f'vial-{MODE}.blend'))
