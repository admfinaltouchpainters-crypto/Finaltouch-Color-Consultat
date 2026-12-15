"""Build and render the sample rooms with Blender (bpy) + Cycles.

Every paintable surface is its own object with a label, so the app gets exact
masks: 1 walls, 2 ceiling, 3 trim, 4 doors, 5 cabinets, 6 accent.
Paintable surfaces are rendered in a neutral white; the app repaints them.

Usage:  python build_rooms.py <out_dir> [room ...] [--samples N] [--size W]
Writes <room>.png (photo) and <room>-labels.png (label ids as gray levels).
"""
import bpy, math, sys, os, random, time
from mathutils import Vector

ASSETS = os.environ.get('FT_ASSETS', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets'))

def asset(name):
    return os.path.join(ASSETS, name)

LABEL = {'none': 0, 'walls': 1, 'ceiling': 2, 'trim': 3, 'doors': 4, 'cabinets': 5, 'accent': 6}

# ----------------------------------------------------------------- scene setup

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module='cycles')
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.view_settings.view_transform = 'AgX'
    s.view_settings.look = 'AgX - Medium High Contrast'
    s.view_settings.exposure = 0.6
    s.cycles.use_denoising = True
    s.cycles.denoiser = 'OPENIMAGEDENOISE'
    s.cycles.max_bounces = 8
    s.cycles.diffuse_bounces = 5
    s.cycles.glossy_bounces = 3
    s.cycles.transmission_bounces = 6
    s.cycles.caustics_reflective = False
    s.cycles.caustics_refractive = False
    s.cycles.blur_glossy = 1.0
    return s

_mats = {}
def mat(name, color, rough=0.6, spec=0.5, metal=0.0, transmission=0.0, emit=None, bump=None, tex=None):
    key = name
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*color, 1)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metal
    if 'Specular IOR Level' in p.inputs:
        p.inputs['Specular IOR Level'].default_value = spec
    if transmission:
        p.inputs['Transmission Weight'].default_value = transmission
        p.inputs['IOR'].default_value = 1.45
    if emit:
        p.inputs['Emission Color'].default_value = (*emit[0], 1)
        p.inputs['Emission Strength'].default_value = emit[1]
    if tex:
        tex(nt, p)
    if bump:
        bump(nt, p)
    _mats[key] = m
    return m

def tex_wood(scale=6.0, c1=(0.36, 0.22, 0.12), c2=(0.55, 0.36, 0.2), planks=True):
    def f(nt, p):
        tc = nt.nodes.new('ShaderNodeTexCoord')
        mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1, 14, 1)
        nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
        wave = nt.nodes.new('ShaderNodeTexWave'); wave.inputs['Scale'].default_value = scale
        wave.inputs['Distortion'].default_value = 6; wave.inputs['Detail'].default_value = 3
        noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 3
        nt.links.new(mp.outputs['Vector'], wave.inputs['Vector'])
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
        ramp = nt.nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = (*c1, 1); ramp.color_ramp.elements[1].color = (*c2, 1)
        nt.links.new(wave.outputs['Fac'], ramp.inputs['Fac'])
        if planks:
            brick = nt.nodes.new('ShaderNodeTexBrick')
            brick.inputs['Scale'].default_value = 1.0
            brick.inputs['Mortar Size'].default_value = 0.004
            brick.inputs['Brick Width'].default_value = 1.6
            brick.inputs['Row Height'].default_value = 0.12
            brick.inputs['Color1'].default_value = (1, 1, 1, 1); brick.inputs['Color2'].default_value = (0.82, 0.82, 0.82, 1)
            brick.inputs['Mortar'].default_value = (0.25, 0.25, 0.25, 1)
            nt.links.new(tc.outputs['Object'], brick.inputs['Vector'])
            mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'
            mul.inputs['Factor'].default_value = 1.0
            nt.links.new(ramp.outputs['Color'], mul.inputs['A']); nt.links.new(brick.outputs['Color'], mul.inputs['B'])
            nt.links.new(mul.outputs['Result'], p.inputs['Base Color'])
        else:
            nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
    return f

def tex_noise_color(c1, c2, scale=8.0, detail=6.0):
    def f(nt, p):
        noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = scale
        noise.inputs['Detail'].default_value = detail
        ramp = nt.nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = (*c1, 1); ramp.color_ramp.elements[1].color = (*c2, 1)
        nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
    return f

def tex_rug(c1, c2, c3, scale=6.0):
    def f(nt, p):
        tc = nt.nodes.new('ShaderNodeTexCoord')
        v = nt.nodes.new('ShaderNodeTexVoronoi'); v.inputs['Scale'].default_value = scale
        nt.links.new(tc.outputs['Object'], v.inputs['Vector'])
        noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 40
        ramp = nt.nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = (*c1, 1); ramp.color_ramp.elements[1].color = (*c2, 1)
        e = ramp.color_ramp.elements.new(0.5); e.color = (*c3, 1)
        nt.links.new(v.outputs['Distance'], ramp.inputs['Fac'])
        nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
        bmp = nt.nodes.new('ShaderNodeBump'); bmp.inputs['Strength'].default_value = 0.4
        nt.links.new(noise.outputs['Fac'], bmp.inputs['Height']); nt.links.new(bmp.outputs['Normal'], p.inputs['Normal'])
    return f

def bump_noise(strength=0.15, scale=60.0):
    def f(nt, p):
        noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = scale
        bmp = nt.nodes.new('ShaderNodeBump'); bmp.inputs['Strength'].default_value = strength
        nt.links.new(noise.outputs['Fac'], bmp.inputs['Height']); nt.links.new(bmp.outputs['Normal'], p.inputs['Normal'])
    return f

def bump_tiles(scale=1.0, w=0.3, hgt=0.15):
    def f(nt, p):
        tc = nt.nodes.new('ShaderNodeTexCoord')
        brick = nt.nodes.new('ShaderNodeTexBrick')
        brick.inputs['Scale'].default_value = scale; brick.inputs['Mortar Size'].default_value = 0.006
        brick.inputs['Brick Width'].default_value = w; brick.inputs['Row Height'].default_value = hgt
        brick.inputs['Mortar'].default_value = (0.55, 0.55, 0.53, 1)
        brick.inputs['Color1'].default_value = (*p.inputs['Base Color'].default_value[:3], 1)
        brick.inputs['Color2'].default_value = (*p.inputs['Base Color'].default_value[:3], 1)
        nt.links.new(tc.outputs['Object'], brick.inputs['Vector'])
        nt.links.new(brick.outputs['Color'], p.inputs['Base Color'])
        bmp = nt.nodes.new('ShaderNodeBump'); bmp.inputs['Strength'].default_value = 0.5; bmp.invert = True
        nt.links.new(brick.outputs['Fac'], bmp.inputs['Height']); nt.links.new(bmp.outputs['Normal'], p.inputs['Normal'])
    return f

def img_node(nt, file, scale, noncolor=False, rot=0.0):
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = scale
    mp.inputs['Rotation'].default_value = (0, 0, rot)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    im = nt.nodes.new('ShaderNodeTexImage'); im.image = bpy.data.images.load(asset(file), check_existing=True)
    if noncolor:
        im.image.colorspace_settings.name = 'Non-Color'
    nt.links.new(mp.outputs['Vector'], im.inputs['Vector'])
    return im

def M_HARDWOOD(scale=0.9, tint=None):
    key = 'hardwood_' + str(tint)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(key); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes['Principled BSDF']
    sc = (scale, scale, scale)
    d = img_node(nt, 'hardwood2_diffuse.jpg', sc, rot=math.pi / 2)
    if tint:
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
        mix.inputs[0].default_value = 1.0; mix.inputs[7].default_value = (*tint, 1)
        hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.62
        nt.links.new(d.outputs['Color'], hs.inputs['Color'])
        nt.links.new(hs.outputs['Color'], mix.inputs[6]); nt.links.new(mix.outputs[2], p.inputs['Base Color'])
    else:
        nt.links.new(d.outputs['Color'], p.inputs['Base Color'])
    r = img_node(nt, 'hardwood2_roughness.jpg', sc, True, rot=math.pi / 2)
    rr = nt.nodes.new('ShaderNodeMapRange'); rr.inputs['To Min'].default_value = 0.25; rr.inputs['To Max'].default_value = 0.55
    nt.links.new(r.outputs['Color'], rr.inputs['Value']); nt.links.new(rr.outputs['Result'], p.inputs['Roughness'])
    b = img_node(nt, 'hardwood2_bump.jpg', sc, True, rot=math.pi / 2)
    bm = nt.nodes.new('ShaderNodeBump'); bm.inputs['Strength'].default_value = 0.25
    nt.links.new(b.outputs['Color'], bm.inputs['Height']); nt.links.new(bm.outputs['Normal'], p.inputs['Normal'])
    _mats[key] = m
    return m

def M_IMAGE(name, file, scale, rough=0.8, normal=None, bump_file=None, bump=0.3):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes['Principled BSDF']
    d = img_node(nt, file, scale)
    nt.links.new(d.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = rough
    if normal:
        n = img_node(nt, normal, scale, True)
        nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(n.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], p.inputs['Normal'])
    elif bump_file:
        b = img_node(nt, bump_file, scale, True)
        bm = nt.nodes.new('ShaderNodeBump'); bm.inputs['Strength'].default_value = bump
        nt.links.new(b.outputs['Color'], bm.inputs['Height']); nt.links.new(bm.outputs['Normal'], p.inputs['Normal'])
    _mats[name] = m
    return m

def world_hdri(file, strength=1.0, rot_deg=0.0):
    w = bpy.data.worlds.new('hdri'); bpy.context.scene.world = w
    w.use_nodes = True; nt = w.node_tree
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Rotation'].default_value = (0, 0, math.radians(rot_deg))
    env = nt.nodes.new('ShaderNodeTexEnvironment'); env.image = bpy.data.images.load(asset(file), check_existing=True)
    nt.links.new(tc.outputs['Generated'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
    bg = nt.nodes['Background']; bg.inputs['Strength'].default_value = strength
    nt.links.new(env.outputs['Color'], bg.inputs['Color'])

def glb(file, loc, rotz=0.0, scale=1.0):
    """Import a glTF model, move/rotate it as a whole (label 0: furniture)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=asset(file))
    new = [o for o in bpy.data.objects if o not in before]
    bpy.ops.object.empty_add(location=(0, 0, 0)); root = bpy.context.object; root.name = file
    for o in new:
        if o.parent is None:
            o.parent = root
    root.scale = (scale, scale, scale); root.rotation_euler = (0, 0, rotz); root.location = loc
    return root

# paint: neutral whites the app repaints
def M_WALL(): return mat('wall', (0.78, 0.775, 0.76), rough=0.92, spec=0.3, bump=bump_noise(0.04, 140))
def M_CEIL(): return mat('ceiling', (0.8, 0.8, 0.79), rough=0.97, spec=0.2)
def M_TRIM(): return mat('trim', (0.8, 0.8, 0.79), rough=0.32, spec=0.5)

def obj_set(o, m, label, bevel=0.0, smooth=False):
    o.data.materials.clear(); o.data.materials.append(m)
    o['label'] = LABEL[label]
    if bevel:
        bm = o.modifiers.new('bevel', 'BEVEL'); bm.width = bevel; bm.segments = 2
        bm.limit_method = 'ANGLE'
    if smooth:
        for poly in o.data.polygons:
            poly.use_smooth = True
    return o

def box(name, size, center, m, label='none', bevel=0.0, rot=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    o = bpy.context.object; o.name = name
    o.scale = size
    if rot:
        o.rotation_euler = rot
    bpy.ops.object.transform_apply(scale=True, rotation=False, location=False)
    return obj_set(o, m, label, bevel)

def cyl(name, r, h, center, m, label='none', verts=48, rot=None, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, location=center, vertices=verts)
    o = bpy.context.object; o.name = name
    if rot:
        o.rotation_euler = rot
    obj_set(o, m, label, bevel, smooth=True)
    return o

def sphere(name, r, center, m, label='none', scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=center, segments=48, ring_count=24)
    o = bpy.context.object; o.name = name; o.scale = scale
    return obj_set(o, m, label, smooth=True)

def cut(target, size, center):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    c = bpy.context.object; c.scale = size
    bpy.ops.object.transform_apply(scale=True)
    mod = target.modifiers.new('cut', 'BOOLEAN'); mod.operation = 'DIFFERENCE'; mod.object = c
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(c, do_unlink=True)

# ------------------------------------------------------------------ room kit

T = 0.12   # wall thickness

def shell(W, D, H, walls_label=None):
    """Floor, ceiling and 4 walls of a W x D x H room (inside x 0..W, y 0..D)."""
    walls_label = walls_label or {}
    parts = {}
    parts['back'] = box('wall_back', (W + 2 * T, T, H), (W / 2, D + T / 2, H / 2), M_WALL(), walls_label.get('back', 'walls'))
    parts['left'] = box('wall_left', (T, D + 2 * T, H), (-T / 2, D / 2, H / 2), M_WALL(), walls_label.get('left', 'walls'))
    parts['right'] = box('wall_right', (T, D + 2 * T, H), (W + T / 2, D / 2, H / 2), M_WALL(), walls_label.get('right', 'walls'))
    parts['front'] = box('wall_front', (W + 2 * T, T, H), (W / 2, -T / 2, H / 2), M_WALL(), walls_label.get('front', 'walls'))
    box('ceiling', (W + 2 * T, D + 2 * T, 0.1), (W / 2, D / 2, H + 0.05), M_CEIL(), 'ceiling')
    return parts

def floor_wood(W, D, c1=None, c2=None, tint=None):
    m = M_HARDWOOD(tint=tint or (0.62, 0.5, 0.4))
    box('floor', (W + 2 * T, D + 2 * T, 0.1), (W / 2, D / 2, -0.05), m)

def baseboards(W, D, skip=()):
    h, t = 0.13, 0.018
    m = M_TRIM()
    if 'back' not in skip: box('bb_back', (W, t, h), (W / 2, D - t / 2, h / 2), m, 'trim', 0.004)
    if 'left' not in skip: box('bb_left', (t, D, h), (t / 2, D / 2, h / 2), m, 'trim', 0.004)
    if 'right' not in skip: box('bb_right', (t, D, h), (W - t / 2, D / 2, h / 2), m, 'trim', 0.004)

def crown(W, D, H):
    s = 0.075
    m = M_TRIM()
    for name, size, c in (('cr_back', (W, s, s), (W / 2, D - s / 2, H - s / 2)),
                          ('cr_left', (s, D, s), (s / 2, D / 2, H - s / 2)),
                          ('cr_right', (s, D, s), (W - s / 2, D / 2, H - s / 2))):
        o = box(name, size, c, m, 'trim', 0.012)
    # stepped profile: a thinner band below
    box('cr2_back', (W, 0.03, 0.035), (W / 2, D - 0.075 - 0.015, H - 0.075 - 0.0), m, 'trim', 0.006)
    box('cr2_left', (0.03, D, 0.035), (0.075 + 0.015, D / 2, H - 0.075), m, 'trim', 0.006)
    box('cr2_right', (0.03, D, 0.035), (W - 0.075 - 0.015, D / 2, H - 0.075), m, 'trim', 0.006)

def glass():
    return mat('glass', (0.95, 0.97, 0.98), rough=0.0, spec=0.5, transmission=1.0)

def window(wall, wall_obj, W, D, cx, sill, ww, wh, shutters=False):
    """Window with casing, sash and muntins on a given wall. cx = center along the wall."""
    m = M_TRIM()
    if wall == 'back':
        y = D
        cut(wall_obj, (ww, 0.6, wh), (cx, y, sill + wh / 2))
        cw = 0.075; dp = 0.02
        box('win_cas_l', (cw, dp, wh + cw), (cx - ww / 2 - cw / 2, y - dp / 2, sill + (wh + cw) / 2), m, 'trim', 0.004)
        box('win_cas_r', (cw, dp, wh + cw), (cx + ww / 2 + cw / 2, y - dp / 2, sill + (wh + cw) / 2), m, 'trim', 0.004)
        box('win_cas_t', (ww + 2 * cw + 0.04, dp + 0.01, cw + 0.02), (cx, y - dp / 2, sill + wh + cw / 2 + 0.01), m, 'trim', 0.004)
        box('win_sill', (ww + 2 * cw + 0.08, 0.07, 0.03), (cx, y - 0.035, sill - 0.015), m, 'trim', 0.006)
        box('win_apron', (ww + 2 * cw, dp, 0.08), (cx, y - dp / 2, sill - 0.07), m, 'trim', 0.004)
        # jambs (reveal inside the wall thickness)
        box('win_jamb_l', (0.02, T, wh), (cx - ww / 2 + 0.01, y + T / 2, sill + wh / 2), m, 'trim')
        box('win_jamb_r', (0.02, T, wh), (cx + ww / 2 - 0.01, y + T / 2, sill + wh / 2), m, 'trim')
        box('win_jamb_t', (ww - 0.04, T, 0.02), (cx, y + T / 2, sill + wh - 0.01), m, 'trim')
        box('win_stool', (ww - 0.04, T, 0.02), (cx, y + T / 2, sill + 0.01), m, 'trim')
        # sash frame + muntins (double hung look)
        sy = y + T * 0.55
        f = 0.045
        box('sash_mid', (ww - 2 * f, 0.05, 0.05), (cx, sy, sill + wh / 2), m, 'trim')
        box('sash_l', (f, 0.04, wh), (cx - ww / 2 + f / 2, sy, sill + wh / 2), m, 'trim')
        box('sash_r', (f, 0.04, wh), (cx + ww / 2 - f / 2, sy, sill + wh / 2), m, 'trim')
        box('sash_t', (ww - 2 * f, 0.04, f), (cx, sy, sill + wh - f / 2), m, 'trim')
        box('sash_b', (ww - 2 * f, 0.04, f), (cx, sy, sill + f / 2), m, 'trim')
        n = 2 if ww < 1.3 else 3
        for i in range(1, n):
            xx = cx - ww / 2 + ww * i / n
            box('munt_v%d' % i, (0.018, 0.03, wh), (xx, sy, sill + wh / 2), m, 'trim')
        for j in (1, 3):
            box('munt_h%d' % j, (ww - 2 * f, 0.026, 0.018), (cx, sy, sill + wh * j / 4), m, 'trim')
        box('glass', (ww, 0.006, wh), (cx, sy + 0.01, sill + wh / 2), glass())
    elif wall in ('left', 'right'):
        x = 0 if wall == 'left' else W
        sgn = 1 if wall == 'left' else -1
        cut(wall_obj, (0.6, ww, wh), (x, cx, sill + wh / 2))
        cw = 0.075; dp = 0.02
        xi = x + sgn * dp / 2
        box('win_cas_l', (dp, cw, wh + cw), (xi, cx - ww / 2 - cw / 2, sill + (wh + cw) / 2), m, 'trim', 0.004)
        box('win_cas_r', (dp, cw, wh + cw), (xi, cx + ww / 2 + cw / 2, sill + (wh + cw) / 2), m, 'trim', 0.004)
        box('win_cas_t', (dp + 0.01, ww + 2 * cw + 0.04, cw + 0.02), (xi, cx, sill + wh + cw / 2 + 0.01), m, 'trim', 0.004)
        box('win_sill', (0.07, ww + 2 * cw + 0.08, 0.03), (x + sgn * 0.035, cx, sill - 0.015), m, 'trim', 0.006)
        box('win_apron', (dp, ww + 2 * cw, 0.08), (xi, cx, sill - 0.07), m, 'trim', 0.004)
        xo = x - sgn * T / 2
        box('win_jamb_l', (T, 0.02, wh), (xo, cx - ww / 2 + 0.01, sill + wh / 2), m, 'trim')
        box('win_jamb_r', (T, 0.02, wh), (xo, cx + ww / 2 - 0.01, sill + wh / 2), m, 'trim')
        box('win_jamb_t', (T, ww - 0.04, 0.02), (xo, cx, sill + wh - 0.01), m, 'trim')
        box('win_stool', (T, ww - 0.04, 0.02), (xo, cx, sill + 0.01), m, 'trim')
        sx = x - sgn * T * 0.55
        f = 0.045
        box('sash_mid', (0.05, ww - 2 * f, 0.05), (sx, cx, sill + wh / 2), m, 'trim')
        box('sash_l', (0.04, f, wh), (sx, cx - ww / 2 + f / 2, sill + wh / 2), m, 'trim')
        box('sash_r', (0.04, f, wh), (sx, cx + ww / 2 - f / 2, sill + wh / 2), m, 'trim')
        box('sash_t', (0.04, ww - 2 * f, f), (sx, cx, sill + wh - f / 2), m, 'trim')
        box('sash_b', (0.04, ww - 2 * f, f), (sx, cx, sill + f / 2), m, 'trim')
        box('munt_v', (0.03, 0.018, wh), (sx, cx, sill + wh / 2), m, 'trim')
        for j in (1, 3):
            box('munt_h%d' % j, (0.026, ww - 2 * f, 0.018), (sx, cx, sill + wh * j / 4), m, 'trim')
        box('glass', (0.006, ww, wh), (sx - sgn * 0.01, cx, sill + wh / 2), glass())

def door(wall, wall_obj, W, D, cx, dw=0.86, dh=2.05, open_frac=0.0):
    """Interior 6-panel style door with casing. Door slab label 'doors', casing 'trim'."""
    mt = M_TRIM()
    md = mat('door', (0.8, 0.8, 0.79), rough=0.3, spec=0.5)
    knob = mat('brass', (0.75, 0.6, 0.35), rough=0.25, metal=1.0)
    if wall == 'right':
        x = W
        cut(wall_obj, (0.6, dw, dh), (x, cx, dh / 2))
        cw, dp = 0.085, 0.02
        box('door_cas_l', (dp, cw, dh + cw), (x - dp / 2, cx - dw / 2 - cw / 2, (dh + cw) / 2), mt, 'trim', 0.004)
        box('door_cas_r', (dp, cw, dh + cw), (x - dp / 2, cx + dw / 2 + cw / 2, (dh + cw) / 2), mt, 'trim', 0.004)
        box('door_cas_t', (dp + 0.01, dw + 2 * cw + 0.03, cw + 0.015), (x - dp / 2, cx, dh + cw / 2 + 0.008), mt, 'trim', 0.004)
        box('door_jamb_l', (T, 0.02, dh), (x + T / 2, cx - dw / 2 + 0.01, dh / 2), mt, 'trim')
        box('door_jamb_r', (T, 0.02, dh), (x + T / 2, cx + dw / 2 - 0.01, dh / 2), mt, 'trim')
        box('door_jamb_t', (T, dw, 0.02), (x + T / 2, cx, dh - 0.01), mt, 'trim')
        slab = box('door_slab', (0.04, dw - 0.04, dh - 0.02), (x + 0.03, cx, (dh - 0.02) / 2), md, 'doors', 0.003)
        # raised panels (3 rows x 2)
        pw = (dw - 0.04 - 0.3) / 2
        for i, (z0, ph) in enumerate(((0.12, 0.62), (0.86, 0.62), (1.6, 0.32))):
            for j in (-1, 1):
                box('door_panel_%d%d' % (i, j), (0.012, pw, ph), (x + 0.004, cx + j * (pw / 2 + 0.05), z0 + ph / 2), md, 'doors', 0.01)
        cyl('door_knob', 0.028, 0.06, (x - 0.02, cx - dw / 2 + 0.09, 0.95), knob, rot=(0, math.pi / 2, 0))
        # dark hallway behind the door gap is not visible (door closed)
    elif wall == 'left':
        x = 0
        cut(wall_obj, (0.6, dw, dh), (x, cx, dh / 2))
        cw, dp = 0.085, 0.02
        box('door_cas_l', (dp, cw, dh + cw), (x + dp / 2, cx - dw / 2 - cw / 2, (dh + cw) / 2), mt, 'trim', 0.004)
        box('door_cas_r', (dp, cw, dh + cw), (x + dp / 2, cx + dw / 2 + cw / 2, (dh + cw) / 2), mt, 'trim', 0.004)
        box('door_cas_t', (dp + 0.01, dw + 2 * cw + 0.03, cw + 0.015), (x + dp / 2, cx, dh + cw / 2 + 0.008), mt, 'trim', 0.004)
        box('door_jamb_l', (T, 0.02, dh), (x - T / 2, cx - dw / 2 + 0.01, dh / 2), mt, 'trim')
        box('door_jamb_r', (T, 0.02, dh), (x - T / 2, cx + dw / 2 - 0.01, dh / 2), mt, 'trim')
        box('door_jamb_t', (T, dw, 0.02), (x - T / 2, cx, dh - 0.01), mt, 'trim')
        box('door_slab', (0.04, dw - 0.04, dh - 0.02), (x - 0.03, cx, (dh - 0.02) / 2), md, 'doors', 0.003)
        pw = (dw - 0.04 - 0.3) / 2
        for i, (z0, ph) in enumerate(((0.12, 0.62), (0.86, 0.62), (1.6, 0.32))):
            for j in (-1, 1):
                box('door_panel_%d%d' % (i, j), (0.012, pw, ph), (x - 0.004, cx + j * (pw / 2 + 0.05), z0 + ph / 2), md, 'doors', 0.01)
        cyl('door_knob', 0.028, 0.06, (x + 0.02, cx + dw / 2 - 0.09, 0.95), knob, rot=(0, math.pi / 2, 0))

def outside_ground():
    g = M_IMAGE('lawn_img', 'grasslight-big.jpg', (0.12, 0.12, 0.12), rough=0.95)
    box('outside_ground', (80, 80, 0.1), (0, 0, -0.6), g)
    trees = mat('trees', (0.08, 0.2, 0.05), rough=0.9, tex=tex_noise_color((0.04, 0.12, 0.03), (0.16, 0.3, 0.08), 2.5))
    random.seed(4)
    for i in range(0):
        a = random.uniform(0, 2 * math.pi); r = random.uniform(25, 40)
        sphere('tree%d' % i, random.uniform(4.0, 6.0), (5 + r * math.cos(a), 5 + r * math.sin(a), random.uniform(1.0, 3.0)), trees, scale=(1, 1, 1.2))

def world_sky(strength=1.0, sun_elev=35, sun_rot=120):
    w = bpy.data.worlds.new('sky'); bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    sky = nt.nodes.new('ShaderNodeTexSky')
    try:
        sky.sky_type = 'NISHITA'
    except Exception:
        pass
    try:
        sky.sun_elevation = math.radians(sun_elev); sky.sun_rotation = math.radians(sun_rot)
        sky.sun_disc = False
    except Exception:
        pass
    bg = nt.nodes['Background']; bg.inputs['Strength'].default_value = strength
    nt.links.new(sky.outputs['Color'], bg.inputs['Color'])

def sun(rot, energy=3.5, angle=1.5):
    bpy.ops.object.light_add(type='SUN', rotation=rot)
    l = bpy.context.object; l.data.energy = energy; l.data.angle = math.radians(angle)
    return l

def area(loc, size, energy, rot=(0, 0, 0), color=(1, 0.96, 0.9), hidden=True):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    l = bpy.context.object; l.data.energy = energy; l.data.size = size; l.data.color = color
    if hidden:
        l.visible_camera = False
        l.visible_glossy = False
    return l

def point(loc, energy, radius=0.05, color=(1, 0.85, 0.65)):
    bpy.ops.object.light_add(type='POINT', location=loc)
    l = bpy.context.object; l.data.energy = energy; l.data.shadow_soft_size = radius; l.data.color = color
    return l

def camera(loc, look_at, lens=20):
    bpy.ops.object.camera_add(location=loc)
    c = bpy.context.object
    d = Vector(look_at) - Vector(loc)
    c.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    c.data.lens = lens
    c.data.sensor_width = 36
    bpy.context.scene.camera = c
    return c

# --------------------------------------------------------------- furniture

def sofa(x, y, w=2.3, d=0.95, color=(0.45, 0.38, 0.3), facing='+y', name='sofa'):
    fab = mat('fabric_%s' % name, color, rough=0.95, spec=0.2, bump=bump_noise(0.25, 220))
    leg = mat('leg_dark', (0.08, 0.06, 0.05), rough=0.4)
    sgn = 1 if facing == '+y' else -1
    box(name + '_base', (w, d, 0.28), (x, y, 0.28), fab, bevel=0.04)
    box(name + '_back', (w, 0.22, 0.48), (x, y - sgn * (d / 2 - 0.11), 0.62), fab, bevel=0.06)
    box(name + '_armL', (0.2, d, 0.32), (x - w / 2 + 0.1, y, 0.56), fab, bevel=0.06)
    box(name + '_armR', (0.2, d, 0.32), (x + w / 2 - 0.1, y, 0.56), fab, bevel=0.06)
    for i in range(2):
        box(name + '_cush%d' % i, ((w - 0.44) / 2 - 0.01, d - 0.26, 0.16), (x - (w - 0.44) / 4 + i * (w - 0.44) / 2, y + sgn * 0.08, 0.5), fab, bevel=0.06)
    pil = mat('pillow_%s' % name, (0.82, 0.78, 0.7), rough=0.95, bump=bump_noise(0.3, 160))
    pil2 = mat('pillow2_%s' % name, (0.36, 0.42, 0.4), rough=0.95, bump=bump_noise(0.3, 160))
    for i, (px, pm) in enumerate(((-w / 2 + 0.42, pil), (-w / 2 + 0.8, pil2), (w / 2 - 0.42, pil))):
        o = box(name + '_pillow%d' % i, (0.42, 0.14, 0.4), (x + px, y - sgn * (d / 2 - 0.3), 0.72), pm, bevel=0.06)
        o.rotation_euler = (math.radians(-12 * sgn), 0, math.radians(random.uniform(-8, 8)))
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(name + '_leg%d%d' % (sx, sy), (0.05, 0.05, 0.14), (x + sx * (w / 2 - 0.08), y + sy * (d / 2 - 0.08), 0.07), leg)

def armchair(x, y, rotz, color=(0.75, 0.72, 0.66)):
    fab = mat('fabric_chair', color, rough=0.95, bump=bump_noise(0.25, 220))
    bpy.ops.object.empty_add(location=(x, y, 0)); e = bpy.context.object; e.rotation_euler = (0, 0, rotz)
    parts = []
    parts.append(box('ac_base', (0.8, 0.8, 0.3), (0, 0, 0.3), fab, bevel=0.05))
    parts.append(box('ac_back', (0.8, 0.18, 0.5), (0, -0.31, 0.68), fab, bevel=0.06))
    parts.append(box('ac_armL', (0.16, 0.8, 0.28), (-0.32, 0, 0.58), fab, bevel=0.06))
    parts.append(box('ac_armR', (0.16, 0.8, 0.28), (0.32, 0, 0.58), fab, bevel=0.06))
    parts.append(box('ac_cush', (0.48, 0.6, 0.14), (0, 0.05, 0.5), fab, bevel=0.05))
    leg = mat('leg_wood', (0.35, 0.22, 0.12), rough=0.4)
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(box('ac_leg', (0.04, 0.04, 0.16), (sx * 0.34, sy * 0.34, 0.08), leg))
    for p in parts:
        p.parent = e

def rug(x, y, w, d, colors):
    m = mat('rug_%d' % int(colors[0][0] * 100), colors[0], rough=1.0, bump=bump_noise(0.5, 400))
    border = mat('rugb_%d' % int(colors[1][0] * 100), colors[1], rough=1.0, bump=bump_noise(0.5, 400))
    box('rug_border', (w, d, 0.012), (x, y, 0.006), border, bevel=0.004)
    box('rug', (w - 0.24, d - 0.24, 0.014), (x, y, 0.007), m)
    box('rug_line', (w - 0.36, d - 0.36, 0.0155), (x, y, 0.0078), border)
    box('rug_in', (w - 0.42, d - 0.42, 0.016), (x, y, 0.008), m)

def coffee_table(x, y, r=0.5):
    wood = mat('table_wood', (0.45, 0.32, 0.2), rough=0.45, tex=tex_noise_color((0.38, 0.26, 0.15), (0.52, 0.38, 0.24), 6, 8))
    cyl('ct_top', r, 0.05, (x, y, 0.42), wood, bevel=0.01)
    for a in range(4):
        ang = a * math.pi / 2 + math.pi / 4
        box('ct_leg%d' % a, (0.05, 0.05, 0.4), (x + 0.3 * r * 1.4 * math.cos(ang), y + 0.3 * r * 1.4 * math.sin(ang), 0.2), wood)
    tray = mat('tray', (0.5, 0.38, 0.22), rough=0.8)
    box('ct_tray', (0.42, 0.3, 0.06), (x + 0.05, y, 0.475), tray, bevel=0.01)
    plant_pot(x + 0.05, y, 0.5, 0.1, 0.12)

def plant_pot(x, y, z, r, h, leaf_r=None):
    """Small decor: a ceramic bowl and two stacked books."""
    pot = mat('pot', (0.85, 0.83, 0.78), rough=0.5)
    cyl('bowl', r * 1.2, h * 0.5, (x, y, z + h * 0.25), pot, bevel=0.01)
    b1 = mat('book1', (0.55, 0.45, 0.35), rough=0.8); b2 = mat('book2', (0.25, 0.3, 0.33), rough=0.8)
    box('book1', (0.22, 0.16, 0.03), (x - r * 2.4, y, z + 0.015), b1, bevel=0.003)
    box('book2', (0.2, 0.15, 0.025), (x - r * 2.4, y, z + 0.043), b2, bevel=0.003)

def floor_plant(x, y):
    """Tall ceramic vase with dry branches."""
    vase = mat('vase', (0.62, 0.55, 0.47), rough=0.6, bump=bump_noise(0.2, 40))
    stem = mat('stem', (0.35, 0.25, 0.15), rough=0.8)
    sphere('vase', 0.2, (x, y, 0.32), vase, scale=(1, 1, 1.7))
    cyl('vase_neck', 0.07, 0.18, (x, y, 0.66), vase)
    random.seed(int(x * 31 + y * 17))
    for i in range(9):
        ax, ay = random.uniform(-0.35, 0.35), random.uniform(-0.35, 0.35)
        L = random.uniform(0.7, 1.1)
        o = cyl('branch', 0.007, L, (x + ax * L / 2, y + ay * L / 2, 0.7 + L / 2), stem, verts=6)
        o.rotation_euler = (ay, -ax, 0)

def floor_lamp(x, y, h=1.6):
    metal = mat('black_metal', (0.03, 0.03, 0.03), rough=0.35, metal=0.8)
    shade = mat('shade', (0.92, 0.9, 0.84), rough=0.9, transmission=0.3)
    cyl('fl_base', 0.16, 0.03, (x, y, 0.015), metal)
    cyl('fl_pole', 0.012, h, (x, y, h / 2), metal)
    bpy.ops.mesh.primitive_cone_add(radius1=0.24, radius2=0.17, depth=0.3, location=(x, y, h + 0.05), vertices=48)
    o = bpy.context.object; obj_set(o, shade, 'none', smooth=True)
    point((x, y, h), 25, 0.08)

def table_lamp(x, y, z):
    base = mat('lamp_base', (0.7, 0.62, 0.5), rough=0.6)
    shade = mat('shade', (0.92, 0.9, 0.84), rough=0.9, transmission=0.3)
    sphere('tl_base', 0.11, (x, y, z + 0.13), base, scale=(1, 1, 1.2))
    bpy.ops.mesh.primitive_cone_add(radius1=0.18, radius2=0.13, depth=0.22, location=(x, y, z + 0.42), vertices=48)
    obj_set(bpy.context.object, shade, 'none', smooth=True)
    point((x, y, z + 0.38), 12, 0.06)

def art(wall, W, D, c, z, w, h, colors=((0.75, 0.62, 0.45), (0.35, 0.42, 0.45))):
    frame = mat('frame', (0.12, 0.1, 0.08), rough=0.5)
    canvas = mat('canvas_%d' % int(colors[0][0] * 100), colors[0], rough=0.9, tex=tex_noise_color(colors[0], colors[1], 2.2, 3))
    mat_white = mat('passepartout', (0.9, 0.89, 0.86), rough=0.9)
    if wall == 'back':
        box('art_frame', (w, 0.03, h), (c, D - 0.02, z), frame, bevel=0.005)
        box('art_mat', (w - 0.06, 0.03, h - 0.06), (c, D - 0.025, z), mat_white)
        box('art_canvas', (w - 0.22, 0.03, h - 0.22), (c, D - 0.03, z), canvas)
    elif wall == 'left':
        box('art_frame', (0.03, w, h), (0.02, c, z), frame, bevel=0.005)
        box('art_mat', (0.03, w - 0.06, h - 0.06), (0.025, c, z), mat_white)
        box('art_canvas', (0.03, w - 0.22, h - 0.22), (0.03, c, z), canvas)
    elif wall == 'right':
        box('art_frame', (0.03, w, h), (W - 0.02, c, z), frame, bevel=0.005)
        box('art_mat', (0.03, w - 0.06, h - 0.06), (W - 0.025, c, z), mat_white)
        box('art_canvas', (0.03, w - 0.22, h - 0.22), (W - 0.03, c, z), canvas)

def curtains(W, D, cx, ww, top, color=(0.88, 0.86, 0.8)):
    fab = mat('curtain', color, rough=0.95, transmission=0.15)
    rod = mat('black_metal', (0.03, 0.03, 0.03), rough=0.35, metal=0.8)
    cyl('rod', 0.012, ww + 0.9, (cx, D - 0.1, top), rod, rot=(0, math.pi / 2, 0))
    for side in (-1, 1):
        for k in range(5):
            cyl('curt', 0.05, top - 0.05, (cx + side * (ww / 2 + 0.12 + k * 0.07), D - 0.1, (top - 0.05) / 2 + 0.02), fab, verts=16)

# ------------------------------------------------------------------- rooms

def room_living():
    W, D, H = 5.6, 5.2, 2.65
    world_hdri('forest_slope.hdr', 1.0, 200)
    p = shell(W, D, H)
    floor_wood(W, D)
    window('back', p['back'], W, D, 3.7, 0.75, 1.5, 1.55)
    curtains(W, D, 3.7, 1.5, 2.45, (0.86, 0.84, 0.79))
    door('right', p['right'], W, D, 4.3)
    baseboards(W, D); crown(W, D, H)
    glb('GlamVelvetSofa.glb', (1.6, D - 0.55, 0), math.pi)
    art('back', W, D, 1.6, 1.62, 1.1, 0.72, ((0.72, 0.6, 0.46), (0.38, 0.43, 0.44)))
    rug(1.9, D - 2.0, 3.0, 2.2, ((0.8, 0.77, 0.71), (0.45, 0.42, 0.38), (0.8, 0.77, 0.71)))
    coffee_table(1.75, D - 1.75)
    glb('GlassVaseFlowers.glb', (1.75, D - 1.75, 0.445), 0, 1.3)
    glb('SheenChair.glb', (0.65, D - 2.55, 0), -math.pi / 2 + 0.35)
    glb('DiffuseTransmissionPlant.glb', (5.0, D - 0.45, 0), 0.4, 1.5)
    floor_lamp(0.35, D - 0.4)
    sun((math.radians(52), 0, math.radians(205)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.5, 40, color=(1, 0.97, 0.92))
    camera((5.05, 0.5, 1.4), (2.0, D, 1.0), lens=20)

def room_bedroom():
    W, D, H = 4.8, 4.6, 2.6
    world_hdri('forest_slope.hdr', 1.0, 100)
    p = shell(W, D, H, {'back': 'accent'})
    floor_wood(W, D, tint=(0.85, 0.74, 0.62))
    window('left', p['left'], W, D, 2.0, 0.8, 1.2, 1.45)
    door('right', p['right'], W, D, 1.4)
    baseboards(W, D); crown(W, D, H)
    # bed
    wood = mat('bed_fabric', (0.5, 0.47, 0.43), rough=0.95, bump=bump_noise(0.25, 200))
    linen = mat('linen', (0.9, 0.88, 0.84), rough=0.95, bump=bump_noise(0.35, 90))
    throw = mat('throw', (0.42, 0.48, 0.5), rough=0.95, bump=bump_noise(0.35, 160))
    bx, by = W / 2 + 0.2, D - 1.1
    box('headboard', (1.75, 0.08, 1.15), (bx, D - 0.06, 0.58), wood, bevel=0.02)
    box('bed_frame', (1.7, 2.1, 0.32), (bx, by, 0.18), wood, bevel=0.02)
    box('mattress', (1.6, 2.0, 0.26), (bx, by, 0.47), linen, bevel=0.06)
    box('throw', (1.66, 0.7, 0.05), (bx, by - 0.55, 0.62), throw, bevel=0.02)
    for i, xx in enumerate((-0.42, 0.42)):
        o = box('pillow%d' % i, (0.68, 0.18, 0.42), (bx + xx, D - 0.3, 0.75), linen, bevel=0.07)
        o.rotation_euler = (math.radians(-15), 0, 0)
    nt = mat('nightstand', (0.85, 0.84, 0.8), rough=0.4)
    for s in (-1, 1):
        nx = bx + s * 1.2
        box('nightstand', (0.5, 0.42, 0.55), (nx, D - 0.25, 0.275), nt, bevel=0.01)
        table_lamp(nx, D - 0.25, 0.55)
    rug(bx, by - 0.4, 2.6, 2.2, ((0.7, 0.68, 0.64), (0.55, 0.52, 0.5), (0.8, 0.78, 0.74)))
    art('back', W, D, bx, 1.75, 0.9, 0.55, ((0.55, 0.6, 0.6), (0.85, 0.8, 0.72)))
    glb('SpecularSilkPouf.glb', (bx, by - 1.35, 0), 0, 1.0)
    glb('ChairDamaskPurplegold.glb', (0.65, 0.95, 0), -math.pi / 2 - 0.5)
    glb('DiffuseTransmissionPlant.glb', (4.35, 0.55, 0), 1.2, 1.4)
    sun((math.radians(50), 0, math.radians(-80)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.2, 35)
    camera((4.3, 0.4, 1.45), (1.9, D, 0.95), lens=19)

def room_kitchen():
    W, D, H = 4.6, 4.2, 2.6
    world_hdri('forest_slope.hdr', 1.0, 160)
    p = shell(W, D, H)
    tile = M_HARDWOOD(tint=(0.8, 0.7, 0.6))
    box('floor', (W + 2 * T, D + 2 * T, 0.1), (W / 2, D / 2, -0.05), tile)
    window('back', p['back'], W, D, 2.0, 1.15, 1.1, 1.0)
    baseboards(W, D, skip=('back',)); crown(W, D, H)
    cab = mat('cabinet', (0.8, 0.8, 0.79), rough=0.35, spec=0.5)
    counter = mat('counter', (0.15, 0.15, 0.16), rough=0.25, tex=tex_noise_color((0.08, 0.08, 0.09), (0.3, 0.3, 0.32), 80, 2))
    splash = mat('backsplash', (0.92, 0.92, 0.9), rough=0.15, bump=bump_tiles(1.0, 0.15, 0.075))
    steel = mat('steel', (0.7, 0.7, 0.72), rough=0.25, metal=1.0)
    brass = mat('brass', (0.75, 0.6, 0.35), rough=0.25, metal=1.0)
    # lower run along back wall
    x0, x1 = 0.0, 2.9
    box('lower_cab', (x1 - x0, 0.6, 0.82), ((x0 + x1) / 2, D - 0.3, 0.41 + 0.08), cab, 'cabinets', 0.004)
    box('toe_kick', (x1 - x0, 0.55, 0.08), ((x0 + x1) / 2, D - 0.33, 0.04), mat('toe', (0.1, 0.1, 0.1), rough=0.8))
    box('countertop', (x1 - x0 + 0.02, 0.64, 0.04), ((x0 + x1) / 2, D - 0.32, 0.92), counter, bevel=0.005)
    box('backsplash', (x1 - x0, 0.01, 0.52), ((x0 + x1) / 2, D - 0.005, 0.94 + 0.26), splash)
    # door/drawer fronts (shaker look)
    n = 5; cw = (x1 - x0) / n
    for i in range(n):
        cx = x0 + cw * (i + 0.5)
        box('cab_door%d' % i, (cw - 0.02, 0.02, 0.6), (cx, D - 0.61, 0.42), cab, 'cabinets', 0.004)
        box('cab_draw%d' % i, (cw - 0.02, 0.02, 0.16), (cx, D - 0.61, 0.82), cab, 'cabinets', 0.004)
        box('cab_pull%d' % i, (0.12, 0.02, 0.012), (cx, D - 0.63, 0.82), brass)
        box('cab_knob%d' % i, (0.012, 0.02, 0.1), (cx + cw / 2 - 0.06, D - 0.63, 0.6), brass)
    # uppers, interrupted by the window
    for (ua, ub) in ((x0, 2.0 - 0.8),):
        box('upper_cab', (ub - ua, 0.35, 0.78), ((ua + ub) / 2, D - 0.175, 1.85), cab, 'cabinets', 0.004)
        k = max(1, int(round((ub - ua) / 0.45)))
        for i in range(k):
            ux = ua + (ub - ua) * (i + 0.5) / k
            box('upper_door', ((ub - ua) / k - 0.02, 0.02, 0.74), (ux, D - 0.36, 1.85), cab, 'cabinets', 0.004)
            box('upper_knob', (0.012, 0.02, 0.1), (ux + ((ub - ua) / k) / 2 - 0.06, D - 0.38, 1.55), brass)
        box('upper_crown', (ub - ua + 0.04, 0.39, 0.05), ((ua + ub) / 2, D - 0.19, 2.265), cab, 'cabinets', 0.006)
    box('filler_cab', (0.26, 0.6, 0.82), (3.82, D - 0.3, 0.49), cab, 'cabinets', 0.004)
    box('filler_top', (0.27, 0.64, 0.04), (3.82, D - 0.32, 0.92), counter, bevel=0.005)
    box('filler_door', (0.22, 0.02, 0.76), (3.82, D - 0.61, 0.5), cab, 'cabinets', 0.004)
    box('backsplash2', (1.05, 0.01, 0.52), (3.42, D - 0.005, 1.2), splash)
    # tall pantry on the right
    box('pantry', (0.65, 0.6, 2.25), (W - 0.33, D - 0.3, 1.125), cab, 'cabinets', 0.004)
    box('pantry_door1', (0.6, 0.02, 1.3), (W - 0.33, D - 0.61, 0.72), cab, 'cabinets', 0.004)
    box('pantry_door2', (0.6, 0.02, 0.82), (W - 0.33, D - 0.61, 1.8), cab, 'cabinets', 0.004)
    # sink, faucet, range
    box('sink', (0.6, 0.42, 0.02), (2.0, D - 0.34, 0.935), steel)
    cyl('faucet', 0.015, 0.32, (2.0, D - 0.12, 1.1), steel)
    box('faucet_spout', (0.02, 0.2, 0.02), (2.0, D - 0.2, 1.25), steel)
    box('range', (0.76, 0.62, 0.9), (3.3, D - 0.31, 0.45), steel, bevel=0.005)
    box('cooktop', (0.74, 0.58, 0.012), (3.3, D - 0.31, 0.906), mat('glass_black', (0.02, 0.02, 0.02), rough=0.05))
    box('hood', (0.76, 0.48, 0.25), (3.3, D - 0.24, 1.6), steel, bevel=0.01)
    box('hood_chimney', (0.3, 0.25, 0.75), (3.3, D - 0.13, 2.1), steel, bevel=0.005)
    glb('GlassVaseFlowers.glb', (0.7, D - 0.3, 0.94), 0, 1.2)
    glb('DiffuseTransmissionPlant.glb', (4.0, 0.9, 0), 0.8, 1.3)
    sun((math.radians(55), 0, math.radians(160)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.0, 45)
    camera((0.6, 0.35, 1.5), (2.6, D, 1.15), lens=20)

def room_dining():
    W, D, H = 4.8, 5.0, 2.7
    world_hdri('forest_slope.hdr', 1.0, 230)
    p = shell(W, D, H)
    floor_wood(W, D, tint=(0.55, 0.42, 0.33))
    window('back', p['back'], W, D, 2.4, 0.7, 1.4, 1.6)
    curtains(W, D, 2.4, 1.4, 2.5, (0.75, 0.73, 0.68))
    baseboards(W, D); crown(W, D, H)
    m = M_TRIM()
    # chair rail on left and back walls
    box('chair_rail_left', (0.03, D, 0.06), (0.015, D / 2, 0.9), m, 'trim', 0.008)
    box('chair_rail_back', (W, 0.03, 0.06), (W / 2, D - 0.015, 0.9), m, 'trim', 0.008)
    box('chair_rail_right', (0.03, D, 0.06), (W - 0.015, D / 2, 0.9), m, 'trim', 0.008)
    # open doorway with casing on the right wall
    cut(p['right'], (0.6, 1.1, 2.1), (W, 1.2, 1.05))
    dark = mat('hall', (0.5, 0.48, 0.45), rough=0.9)
    box('hall_back', (0.1, 3, 3), (W + 1.5, 1.2, 1.5), dark)
    for nm, s_, c in (('dw_cas_l', (0.02, 0.085, 2.15), (W - 0.01, 1.2 - 0.55 - 0.0425, 1.075)),
                      ('dw_cas_r', (0.02, 0.085, 2.15), (W - 0.01, 1.2 + 0.55 + 0.0425, 1.075)),
                      ('dw_cas_t', (0.03, 1.3, 0.1), (W - 0.01, 1.2, 2.15)),
                      ('dw_jamb_l', (T, 0.02, 2.1), (W + T / 2, 1.2 - 0.54, 1.05)),
                      ('dw_jamb_r', (T, 0.02, 2.1), (W + T / 2, 1.2 + 0.54, 1.05)),
                      ('dw_jamb_t', (T, 1.1, 0.02), (W + T / 2, 1.2, 2.09))):
        box(nm, s_, c, m, 'trim', 0.004)
    # table and chairs
    wood = mat('dining_wood', (0.3, 0.2, 0.12), rough=0.4, tex=tex_noise_color((0.24, 0.15, 0.09), (0.36, 0.24, 0.14), 6, 8))
    tx, ty = 2.3, 2.7
    box('table_top', (2.0, 1.0, 0.05), (tx, ty, 0.75), wood, bevel=0.01)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box('table_leg', (0.07, 0.07, 0.73), (tx + sx * 0.9, ty + sy * 0.42, 0.365), wood)
    seat = mat('chair_seat', (0.82, 0.8, 0.75), rough=0.95, bump=bump_noise(0.2, 200))
    chair_wood = mat('chair_wood', (0.1, 0.08, 0.06), rough=0.4)
    for (cx, cy, rot) in ((tx - 0.5, ty - 0.75, 0), (tx + 0.5, ty - 0.75, 0), (tx - 0.5, ty + 0.75, math.pi), (tx + 0.5, ty + 0.75, math.pi), (tx - 1.3, ty, -math.pi / 2)):
        bpy.ops.object.empty_add(location=(cx, cy, 0)); e = bpy.context.object; e.rotation_euler = (0, 0, rot)
        parts = [box('ch_seat', (0.46, 0.44, 0.08), (0, 0, 0.47), seat, bevel=0.02),
                 box('ch_back', (0.46, 0.04, 0.5), (0, -0.21, 0.76), chair_wood, bevel=0.01)]
        for sx in (-1, 1):
            for sy in (-1, 1):
                parts.append(box('ch_leg', (0.035, 0.035, 0.45), (sx * 0.2, sy * 0.19, 0.225), chair_wood))
        for pp in parts:
            pp.parent = e
    # pendant
    shade = mat('pendant', (0.05, 0.05, 0.05), rough=0.4, metal=0.6)
    cyl('pend_cord', 0.005, 0.9, (tx, ty, H - 0.45), shade)
    bpy.ops.mesh.primitive_cone_add(radius1=0.28, radius2=0.06, depth=0.25, location=(tx, ty, H - 1.0), vertices=48)
    obj_set(bpy.context.object, shade, 'none', smooth=True)
    point((tx, ty, H - 1.08), 30, 0.08)
    # centerpiece + sideboard + art
    glb('GlassVaseFlowers.glb', (tx, ty, 0.775), 0, 1.4)
    sb = mat('sideboard', (0.2, 0.15, 0.11), rough=0.4)
    box('sideboard', (1.6, 0.45, 0.8), (0.24, 2.5, 0.4), sb, bevel=0.01, rot=None)
    bpy.context.object.scale = (1, 1, 1)
    art('left', W, D, 2.5, 1.65, 1.2, 0.8, ((0.3, 0.38, 0.42), (0.8, 0.72, 0.58)))
    rug(tx, ty, 2.9, 2.2, ((0.55, 0.2, 0.15), (0.2, 0.22, 0.3), (0.75, 0.68, 0.55)))
    glb('DiffuseTransmissionPlant.glb', (4.3, D - 0.45, 0), 2.0, 1.5)
    sun((math.radians(58), 0, math.radians(230)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.2, 40)
    camera((4.25, 0.35, 1.45), (1.6, D, 0.95), lens=19)

def room_exterior():
    """Two-story colonial facade: siding = walls (body), trim, front door + shutters = accent."""
    world_hdri('rooitou_park.hdr', 0.9, 0)
    grass = M_IMAGE('lawn_ext', 'grasslight-big.jpg', (0.15, 0.15, 0.15), rough=0.95)
    box('lawn', (80, 80, 0.1), (0, 0, -0.05), grass)
    HW, HD, H1 = 11.0, 8.0, 5.8
    siding = mat('siding', (0.8, 0.8, 0.79), rough=0.8, spec=0.3)
    trim = M_TRIM()
    accent = mat('front_door', (0.8, 0.8, 0.79), rough=0.3)
    found = M_IMAGE('foundation', 'brick_diffuse.jpg', (0.8, 0.8, 0.8), rough=0.9, bump_file='brick_bump.jpg', bump=0.4)
    roofm = mat('roof', (0.045, 0.045, 0.05), rough=0.9, spec=0.2, bump=bump_tiles(3.0, 0.33, 0.2))
    box('foundation', (HW + 0.1, HD + 0.1, 0.5), (0, 0, 0.25), found)
    # body made of clapboards on the front face, a plain box behind
    core = box('house_core', (HW, HD, H1), (0, 0, 0.5 + H1 / 2), siding, 'walls')
    rows = int(H1 / 0.16)
    for i in range(rows):
        z = 0.5 + i * 0.16 + 0.08
        o = box('clap%d' % i, (HW, 0.03, 0.17), (0, -HD / 2 - 0.012, z), siding, 'walls')
        o.rotation_euler = (math.radians(-6), 0, 0)
    # roof (gable along x)
    bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=1, depth=1, location=(0, 0, 0))
    roof = bpy.context.object; bpy.data.objects.remove(roof, do_unlink=True)
    verts = [(-HW / 2 - 0.4, -HD / 2 - 0.6, 0.5 + H1), (HW / 2 + 0.4, -HD / 2 - 0.6, 0.5 + H1),
             (HW / 2 + 0.4, HD / 2 + 0.6, 0.5 + H1), (-HW / 2 - 0.4, HD / 2 + 0.6, 0.5 + H1),
             (-HW / 2 - 0.4, 0, 0.5 + H1 + 2.8), (HW / 2 + 0.4, 0, 0.5 + H1 + 2.8)]
    faces = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5)]
    me = bpy.data.meshes.new('roof'); me.from_pydata(verts, [], faces); me.update()
    ro = bpy.data.objects.new('roof', me); bpy.context.collection.objects.link(ro)
    sol = ro.modifiers.new('solid', 'SOLIDIFY'); sol.thickness = 0.15
    obj_set(ro, roofm, 'none')
    box('soffit', (HW + 0.8, HD + 1.2, 0.06), (0, 0, 0.5 + H1 + 0.02), trim, 'trim')
    bpy.context.scene.view_settings.exposure = 0.0
    # fascia + corner boards + frieze
    fy = -HD / 2 - 0.05
    box('fascia', (HW + 0.8, 0.06, 0.22), (0, -HD / 2 - 0.62, 0.5 + H1 - 0.05), trim, 'trim', 0.01)
    box('frieze', (HW, 0.05, 0.25), (0, fy, 0.5 + H1 - 0.15), trim, 'trim', 0.005)
    box('corner_l', (0.16, 0.06, H1), (-HW / 2 + 0.08, fy, 0.5 + H1 / 2), trim, 'trim', 0.005)
    box('corner_r', (0.16, 0.06, H1), (HW / 2 - 0.08, fy, 0.5 + H1 / 2), trim, 'trim', 0.005)
    gl = mat('ext_glass', (0.12, 0.14, 0.16), rough=0.05, spec=0.8)
    shut = mat('shutter', (0.8, 0.8, 0.79), rough=0.45)
    def ewin(cx, z0, w=0.95, h=1.45):
        box('ew_glass', (w, 0.02, h), (cx, fy - 0.01, z0 + h / 2), gl)
        for nm, s_, c in (('ew_l', (0.11, 0.05, h + 0.22), (cx - w / 2 - 0.055, fy - 0.03, z0 + h / 2)),
                          ('ew_r', (0.11, 0.05, h + 0.22), (cx + w / 2 + 0.055, fy - 0.03, z0 + h / 2)),
                          ('ew_t', (w + 0.36, 0.07, 0.16), (cx, fy - 0.04, z0 + h + 0.1)),
                          ('ew_b', (w + 0.3, 0.08, 0.07), (cx, fy - 0.04, z0 - 0.04)),
                          ('ew_mid', (w, 0.05, 0.05), (cx, fy - 0.025, z0 + h / 2)),
                          ('ew_mv', (0.03, 0.04, h), (cx, fy - 0.02, z0 + h / 2)),
                          ('ew_mh1', (w, 0.04, 0.025), (cx, fy - 0.02, z0 + h / 4)),
                          ('ew_mh2', (w, 0.04, 0.025), (cx, fy - 0.02, z0 + 3 * h / 4))):
            box(nm, s_, c, trim, 'trim', 0.004)
        for sd in (-1, 1):
            sx = cx + sd * (w / 2 + 0.11 + 0.24)
            box('shutter', (0.45, 0.04, h + 0.1), (sx, fy - 0.03, z0 + h / 2), shut, 'accent', 0.005)
            for k in range(9):
                box('louver', (0.38, 0.02, 0.03), (sx, fy - 0.055, z0 + 0.12 + k * (h - 0.15) / 9), shut, 'accent')
    for cx in (-3.9, -1.75, 1.75, 3.9):
        ewin(cx, 3.7, 0.9, 1.4)
    for cx in (-3.9, -1.75, 1.75, 3.9):
        ewin(cx, 1.15, 0.9, 1.4)
    # front door with surround (pilasters + pediment)
    dw, dh = 1.0, 2.15
    box('fdoor', (dw, 0.06, dh), (0, fy - 0.02, 0.5 + dh / 2), accent, 'accent', 0.005)
    for i, (z0, ph) in enumerate(((0.2, 0.75), (1.05, 0.95))):
        for j in (-1, 1):
            box('fdoor_panel', (0.36, 0.015, ph), (j * 0.22, fy - 0.055, 0.5 + z0 + ph / 2), accent, 'accent', 0.01)
    brass = mat('brass', (0.75, 0.6, 0.35), rough=0.25, metal=1.0)
    sphere('fknob', 0.035, (0.38, fy - 0.08, 0.5 + 1.0), brass)
    for sd in (-1, 1):
        box('pilaster', (0.2, 0.1, dh + 0.1), (sd * (dw / 2 + 0.12), fy - 0.05, 0.5 + (dh + 0.1) / 2), trim, 'trim', 0.008)
    box('entablature', (dw + 0.7, 0.16, 0.25), (0, fy - 0.08, 0.5 + dh + 0.22), trim, 'trim', 0.01)
    box('cornice', (dw + 0.85, 0.24, 0.07), (0, fy - 0.12, 0.5 + dh + 0.38), trim, 'trim', 0.01)
    # steps + path
    stone = mat('stone', (0.58, 0.56, 0.52), rough=0.85, bump=bump_noise(0.3, 20))
    box('step1', (2.0, 0.8, 0.17), (0, fy - 0.5, 0.085), stone, bevel=0.01)
    box('step2', (1.8, 0.45, 0.34), (0, fy - 0.3, 0.17), stone, bevel=0.01)
    path = mat('path', (0.55, 0.52, 0.47), rough=0.9, bump=bump_tiles(1.2, 0.5, 0.5))
    box('path', (1.3, 7, 0.02), (0, fy - 4.4, 0.01), path)
    # shrubs
    shrub = mat('shrub', (0.07, 0.2, 0.05), rough=0.9, tex=tex_noise_color((0.03, 0.09, 0.02), (0.1, 0.22, 0.05), 18), bump=bump_noise(0.6, 25))
    random.seed(7)
    for sxn in list(range(-5, -1)) + list(range(2, 6)):
        pass
    hedge = M_IMAGE('hedge', 'grasslight-big.jpg', (0.9, 0.9, 0.9), rough=0.95, bump_file='grasslight-big.jpg', bump=1.0)
    for sd in (-1, 1):
        box('hedge', (3.6, 0.7, 0.85), (sd * 3.1, fy - 0.55, 0.42), hedge, bevel=0.18)
    # trees in the back / sides
    trees = mat('trees', (0.08, 0.2, 0.05), rough=0.9, tex=tex_noise_color((0.04, 0.12, 0.03), (0.16, 0.3, 0.08), 2.5))
    for (tx, ty, r) in ():
        sphere('tree', r, (tx, ty + 6, r + 1.5), trees, scale=(1, 1, 1.25))
        cyl('trunk', 0.18, 2.5, (tx, ty, 1.25), mat('bark', (0.2, 0.14, 0.09), rough=0.9))
    sun((math.radians(50), 0, math.radians(-35)), 3.5, 1.0)
    camera((-3.2, -16.5, 2.0), (0.2, 0, 3.6), lens=28)

# ------------------------------------------------------------ more room kit

def M_CAB(): return mat('cabinet', (0.8, 0.8, 0.79), rough=0.35, spec=0.5)
def M_BRASS(): return mat('brass', (0.75, 0.6, 0.35), rough=0.25, metal=1.0)
def M_STEEL(): return mat('steel', (0.7, 0.7, 0.72), rough=0.25, metal=1.0)
def M_BLACK(): return mat('black_metal', (0.03, 0.03, 0.03), rough=0.35, metal=0.8)

def floor_tile(W, D, color=(0.62, 0.6, 0.57), size=0.6, rough=0.35):
    m = mat('floor_tile', color, rough=rough, bump=bump_tiles(1.0, size, size))
    box('floor', (W + 2 * T, D + 2 * T, 0.1), (W / 2, D / 2, -0.05), m)

def door_back(wall_obj, W, D, cx, dw=0.86, dh=2.05):
    """6-panel door with casing on the back wall."""
    mt = M_TRIM(); md = mat('door', (0.8, 0.8, 0.79), rough=0.3, spec=0.5); knob = M_BRASS()
    y = D
    cut(wall_obj, (dw, 0.6, dh), (cx, y, dh / 2))
    cw, dp = 0.085, 0.02
    box('door_cas_l', (cw, dp, dh + cw), (cx - dw / 2 - cw / 2, y - dp / 2, (dh + cw) / 2), mt, 'trim', 0.004)
    box('door_cas_r', (cw, dp, dh + cw), (cx + dw / 2 + cw / 2, y - dp / 2, (dh + cw) / 2), mt, 'trim', 0.004)
    box('door_cas_t', (dw + 2 * cw + 0.03, dp + 0.01, cw + 0.015), (cx, y - dp / 2, dh + cw / 2 + 0.008), mt, 'trim', 0.004)
    box('door_jamb_l', (0.02, T, dh), (cx - dw / 2 + 0.01, y + T / 2, dh / 2), mt, 'trim')
    box('door_jamb_r', (0.02, T, dh), (cx + dw / 2 - 0.01, y + T / 2, dh / 2), mt, 'trim')
    box('door_jamb_t', (dw, T, 0.02), (cx, y + T / 2, dh - 0.01), mt, 'trim')
    box('door_slab', (dw - 0.04, 0.04, dh - 0.02), (cx, y + 0.03, (dh - 0.02) / 2), md, 'doors', 0.003)
    pw = (dw - 0.04 - 0.3) / 2
    for i, (z0, ph) in enumerate(((0.12, 0.62), (0.86, 0.62), (1.6, 0.32))):
        for j in (-1, 1):
            box('door_panel_%d%d' % (i, j), (pw, 0.012, ph), (cx + j * (pw / 2 + 0.05), y + 0.004, z0 + ph / 2), md, 'doors', 0.01)
    cyl('door_knob', 0.028, 0.06, (cx + dw / 2 - 0.09, y - 0.02, 0.95), knob, rot=(math.pi / 2, 0, 0))

def _spans(total, gaps):
    """Intervals of 0..total not covered by gaps [(a, b)]."""
    out = []; a = 0.0
    for g0, g1 in sorted(gaps):
        if g0 > a: out.append((a, g0))
        a = max(a, g1)
    if a < total: out.append((a, total))
    return out

def wainscot(W, D, h=0.95, walls=('back', 'left', 'right'), gaps=None, step=0.55):
    """Board-and-batten wainscoting (trim): flat panel, battens and a cap rail."""
    m = M_TRIM(); gaps = gaps or {}
    for wall in walls:
        L = W if wall == 'back' else D
        for a, b in _spans(L, gaps.get(wall, [])):
            ln = b - a; c = (a + b) / 2
            n = max(1, int(round(ln / step)))
            if wall == 'back':
                box('wn_panel', (ln, 0.012, h), (c, D - 0.006, h / 2), m, 'trim')
                box('wn_cap', (ln, 0.045, 0.05), (c, D - 0.0225, h + 0.025), m, 'trim', 0.006)
                box('wn_rail', (ln, 0.022, 0.09), (c, D - 0.011, h - 0.045), m, 'trim', 0.003)
                for i in range(n + 1):
                    box('wn_bat', (0.07, 0.015, h - 0.09), (a + ln * i / n, D - 0.0075, (h - 0.09) / 2), m, 'trim', 0.003)
            else:
                x = 0 if wall == 'left' else W; s = 1 if wall == 'left' else -1
                box('wn_panel', (0.012, ln, h), (x + s * 0.006, c, h / 2), m, 'trim')
                box('wn_cap', (0.045, ln, 0.05), (x + s * 0.0225, c, h + 0.025), m, 'trim', 0.006)
                box('wn_rail', (0.022, ln, 0.09), (x + s * 0.011, c, h - 0.045), m, 'trim', 0.003)
                for i in range(n + 1):
                    box('wn_bat', (0.015, 0.07, h - 0.09), (x + s * 0.0075, a + ln * i / n, (h - 0.09) / 2), m, 'trim', 0.003)

def bed(bx, D, w=1.6, L=2.05, head_h=1.2, frame=(0.5, 0.47, 0.43), linen=(0.9, 0.88, 0.84), throw=(0.42, 0.48, 0.5), pillows=2, name='bed'):
    """Upholstered bed with the headboard on the back wall."""
    fr = mat(name + '_frame', frame, rough=0.95, bump=bump_noise(0.25, 200))
    ln = mat(name + '_linen', linen, rough=0.95, bump=bump_noise(0.35, 90))
    th = mat(name + '_throw', throw, rough=0.95, bump=bump_noise(0.35, 160))
    by = D - 0.1 - L / 2
    box(name + '_head', (w + 0.15, 0.09, head_h), (bx, D - 0.055, head_h / 2), fr, bevel=0.03)
    box(name + '_frame', (w + 0.1, L + 0.05, 0.3), (bx, by, 0.2), fr, bevel=0.02)
    box(name + '_mattress', (w, L - 0.05, 0.26), (bx, by, 0.47), ln, bevel=0.06)
    box(name + '_duvet', (w + 0.06, L * 0.62, 0.07), (bx, by - L * 0.16, 0.61), ln, bevel=0.03)
    box(name + '_throw', (w + 0.08, 0.6, 0.05), (bx, by - L * 0.3, 0.66), th, bevel=0.02)
    for i in range(pillows):
        px = bx + (i - (pillows - 1) / 2) * (w / pillows)
        o = box(name + '_pillow%d' % i, (w / pillows - 0.12, 0.18, 0.42), (px, D - 0.3, 0.76), ln, bevel=0.07)
        o.rotation_euler = (math.radians(-15), 0, 0)
    if pillows > 1:
        o = box(name + '_accent_pillow', (0.5, 0.14, 0.32), (bx, D - 0.5, 0.72), th, bevel=0.06)
        o.rotation_euler = (math.radians(-18), 0, 0)
    return by

def nightstand(nx, D, color=(0.85, 0.84, 0.8), lamp=True, name='ns'):
    m = mat(name + '_mat', color, rough=0.4)
    box(name, (0.5, 0.42, 0.5), (nx, D - 0.25, 0.3), m, bevel=0.01)
    box(name + '_drawer', (0.44, 0.02, 0.18), (nx, D - 0.47, 0.42), m, bevel=0.004)
    box(name + '_pull', (0.1, 0.02, 0.012), (nx, D - 0.485, 0.42), M_BRASS())
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(name + '_leg', (0.03, 0.03, 0.06), (nx + sx * 0.2, D - 0.25 + sy * 0.16, 0.03), M_BLACK())
    if lamp:
        table_lamp(nx, D - 0.25, 0.55)

def base_run(x0, x1, D, n, name='b', counter=None, pulls=True, splash=None, splash_h=0.52):
    """Lower cabinets along the back wall with shaker fronts and a countertop."""
    cab = M_CAB(); brass = M_BRASS()
    counter = counter or mat('counter', (0.15, 0.15, 0.16), rough=0.25, tex=tex_noise_color((0.08, 0.08, 0.09), (0.3, 0.3, 0.32), 80, 2))
    c = (x0 + x1) / 2; ln = x1 - x0
    box(name + '_lower', (ln, 0.6, 0.82), (c, D - 0.3, 0.49), cab, 'cabinets', 0.004)
    box(name + '_toe', (ln, 0.55, 0.08), (c, D - 0.33, 0.04), mat('toe', (0.1, 0.1, 0.1), rough=0.8))
    box(name + '_top', (ln + 0.02, 0.64, 0.04), (c, D - 0.32, 0.92), counter, bevel=0.005)
    if splash:
        box(name + '_splash', (ln, 0.01, splash_h), (c, D - 0.005, 0.94 + splash_h / 2), splash)
    cw = ln / n
    for i in range(n):
        cx = x0 + cw * (i + 0.5)
        box(name + '_door%d' % i, (cw - 0.02, 0.02, 0.6), (cx, D - 0.61, 0.42), cab, 'cabinets', 0.004)
        box(name + '_dfr%d' % i, (cw - 0.16, 0.008, 0.46), (cx, D - 0.612, 0.42), cab, 'cabinets')
        box(name + '_draw%d' % i, (cw - 0.02, 0.02, 0.16), (cx, D - 0.61, 0.82), cab, 'cabinets', 0.004)
        if pulls:
            box(name + '_pull%d' % i, (0.12, 0.02, 0.012), (cx, D - 0.63, 0.82), brass)
            box(name + '_knob%d' % i, (0.012, 0.02, 0.1), (cx + cw / 2 - 0.06, D - 0.63, 0.62), brass)

def upper_run(x0, x1, D, n, z=1.85, h=0.78, name='u', top=2.265):
    cab = M_CAB(); brass = M_BRASS()
    c = (x0 + x1) / 2; ln = x1 - x0
    box(name + '_upper', (ln, 0.35, h), (c, D - 0.175, z), cab, 'cabinets', 0.004)
    for i in range(n):
        ux = x0 + ln * (i + 0.5) / n
        box(name + '_udoor', (ln / n - 0.02, 0.02, h - 0.04), (ux, D - 0.36, z), cab, 'cabinets', 0.004)
        box(name + '_ufr', (ln / n - 0.16, 0.008, h - 0.2), (ux, D - 0.362, z), cab, 'cabinets')
        box(name + '_uknob', (0.012, 0.02, 0.1), (ux + (ln / n) / 2 - 0.06, D - 0.38, z - h / 2 + 0.12), brass)
    box(name + '_ucrown', (ln + 0.04, 0.39, 0.05), (c, D - 0.19, z + h / 2 + 0.025), cab, 'cabinets', 0.006)

def stool(x, y, h=0.66, seat=(0.55, 0.4, 0.28)):
    wood = mat('stool_seat', seat, rough=0.5, tex=tex_noise_color(tuple(v * 0.8 for v in seat), seat, 6, 8))
    cyl('stool_seat', 0.17, 0.04, (x, y, h), wood, bevel=0.008)
    for a in range(4):
        ang = a * math.pi / 2 + math.pi / 4
        o = cyl('stool_leg', 0.011, h, (x + 0.14 * math.cos(ang), y + 0.14 * math.sin(ang), h / 2), M_BLACK(), verts=12)
        o.rotation_euler = (math.radians(6) * math.sin(ang), -math.radians(6) * math.cos(ang), 0)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.17, minor_radius=0.008, location=(x, y, 0.22))
    obj_set(bpy.context.object, M_BLACK(), 'none', smooth=True)

def pendant(x, y, H, drop=0.9, r=0.16, color=(0.05, 0.05, 0.05), energy=20):
    sh = mat('pendant_%d' % int(color[0] * 100), color, rough=0.4, metal=0.6)
    cyl('pend_cord', 0.004, drop, (x, y, H - drop / 2), M_BLACK(), verts=8)
    bpy.ops.mesh.primitive_cone_add(radius1=r, radius2=0.04, depth=r * 1.1, location=(x, y, H - drop - r * 0.5), vertices=48)
    obj_set(bpy.context.object, sh, 'none', smooth=True)
    point((x, y, H - drop - r * 0.9), energy, 0.05)

def books(x0, x1, y, z, depth=0.2, seed=1):
    random.seed(seed)
    cols = ((0.55, 0.45, 0.35), (0.25, 0.3, 0.33), (0.8, 0.78, 0.72), (0.45, 0.2, 0.16), (0.2, 0.28, 0.22), (0.7, 0.6, 0.4), (0.12, 0.13, 0.16))
    x = x0
    while x < x1 - 0.03:
        w = random.uniform(0.022, 0.05); h = random.uniform(0.2, 0.28)
        ci = random.randrange(len(cols))
        box('book', (w, depth * random.uniform(0.75, 0.95), h), (x + w / 2, y, z + h / 2), mat('bk%d' % ci, cols[ci], rough=0.8), bevel=0.002)
        x += w + 0.002

def builtin(x0, x1, D, H, name='bi', seed=3, top=None):
    """Built-in bookcase on the back wall (cabinets): closed base + open shelves with books."""
    cab = M_CAB(); top = top or H - 0.08
    c = (x0 + x1) / 2; ln = x1 - x0
    box(name + '_base', (ln, 0.45, 0.8), (c, D - 0.225, 0.4), cab, 'cabinets', 0.004)
    n = max(1, int(round(ln / 0.5)))
    for i in range(n):
        dx = x0 + ln * (i + 0.5) / n
        box(name + '_bdoor', (ln / n - 0.02, 0.02, 0.7), (dx, D - 0.46, 0.42), cab, 'cabinets', 0.004)
        box(name + '_bfr', (ln / n - 0.16, 0.008, 0.54), (dx, D - 0.462, 0.42), cab, 'cabinets')
        box(name + '_bknob', (0.012, 0.02, 0.08), (dx + (ln / n) / 2 - 0.05, D - 0.48, 0.66), M_BRASS())
    box(name + '_ctop', (ln + 0.02, 0.48, 0.035), (c, D - 0.24, 0.8175), cab, 'cabinets', 0.005)
    box(name + '_backp', (ln, 0.012, top - 0.83), (c, D - 0.006, (top + 0.83) / 2), cab, 'cabinets')
    for sx in (x0 + 0.02, x1 - 0.02):
        box(name + '_side', (0.04, 0.3, top - 0.83), (sx, D - 0.15, (top + 0.83) / 2), cab, 'cabinets', 0.003)
    if ln > 1.3:
        box(name + '_mid', (0.03, 0.29, top - 0.83), (c, D - 0.15, (top + 0.83) / 2), cab, 'cabinets')
    box(name + '_head', (ln + 0.06, 0.34, 0.09), (c, D - 0.17, top + 0.045), cab, 'cabinets', 0.006)
    k = 3; zs = [0.835 + (top - 0.835) * j / (k + 1) for j in range(1, k + 1)]
    for z in zs:
        box(name + '_shelf', (ln - 0.06, 0.28, 0.03), (c, D - 0.15, z), cab, 'cabinets', 0.002)
    bays = [(x0 + 0.05, c - 0.02), (c + 0.02, x1 - 0.05)] if ln > 1.3 else [(x0 + 0.05, x1 - 0.05)]
    random.seed(seed)
    pot = mat('pot', (0.85, 0.83, 0.78), rough=0.5); dk = mat('decor_dark', (0.18, 0.2, 0.2), rough=0.5)
    for bi_, (a, b) in enumerate(bays):
        for zi, z in enumerate([0.835] + zs):
            zz = z + (0.0175 if zi == 0 else 0.015)
            r = (bi_ * 3 + zi + seed) % 4
            if r == 0:
                books(a, a + (b - a) * 0.55, D - 0.15, zz, seed=seed * 7 + zi + bi_)
                sphere('decor', 0.07, (b - 0.14, D - 0.15, zz + 0.07), pot)
            elif r == 1:
                books(a + (b - a) * 0.35, b, D - 0.15, zz, seed=seed * 5 + zi + bi_)
                cyl('decor', 0.05, 0.2, (a + 0.1, D - 0.15, zz + 0.1), dk)
            elif r == 2:
                books(a, b, D - 0.15, zz, seed=seed * 3 + zi + bi_)
            else:
                box('decor_box', (0.26, 0.2, 0.12), (a + 0.16, D - 0.15, zz + 0.06), mat('decor_box', (0.6, 0.5, 0.38), rough=0.8), bevel=0.01)
                cyl('decor_v', 0.06, 0.24, (b - 0.14, D - 0.15, zz + 0.12), pot, bevel=0.01)

def fireplace(wall_obj, cx, D, w=1.35):
    """Fireplace on the back wall: stone surround, firebox, painted mantel (trim)."""
    m = M_TRIM()
    stone = mat('fp_stone', (0.72, 0.71, 0.69), rough=0.3, tex=tex_noise_color((0.6, 0.6, 0.59), (0.82, 0.81, 0.79), 5, 10))
    black = mat('fp_black', (0.012, 0.012, 0.012), rough=0.9)
    ow, oh = 0.82, 0.72
    cut(wall_obj, (ow, 0.6, oh), (cx, D, oh / 2))
    box('fp_back', (ow + 0.1, 0.03, oh + 0.1), (cx, D + 0.4, oh / 2), black)
    for sx in (-1, 1):
        box('fp_side', (0.03, 0.42, oh + 0.1), (cx + sx * (ow / 2 + 0.015), D + 0.2, oh / 2), black)
    box('fp_roof', (ow + 0.1, 0.42, 0.03), (cx, D + 0.2, oh + 0.015), black)
    box('fp_floor', (ow + 0.1, 0.42, 0.03), (cx, D + 0.2, 0.0), black)
    sw = (w - ow) / 2
    for sx in (-1, 1):
        box('fp_stone_side', (sw, 0.035, oh + 0.26), (cx + sx * (ow / 2 + sw / 2), D - 0.0175, (oh + 0.26) / 2), stone)
    box('fp_stone_top', (ow, 0.035, 0.26), (cx, D - 0.0175, oh + 0.13), stone)
    box('fp_hearth', (w + 0.5, 0.5, 0.05), (cx, D - 0.25, 0.025), stone, bevel=0.006)
    mh = oh + 0.26
    for sx in (-1, 1):
        box('fp_pilaster', (0.17, 0.07, mh), (cx + sx * (w / 2 + 0.085), D - 0.035, mh / 2), m, 'trim', 0.006)
        box('fp_plinth', (0.2, 0.09, 0.14), (cx + sx * (w / 2 + 0.085), D - 0.045, 0.12), m, 'trim', 0.006)
    box('fp_header', (w + 0.34, 0.08, 0.24), (cx, D - 0.04, mh + 0.12), m, 'trim', 0.006)
    box('fp_bed', (w + 0.42, 0.13, 0.05), (cx, D - 0.065, mh + 0.265), m, 'trim', 0.01)
    box('fp_shelf', (w + 0.56, 0.22, 0.045), (cx, D - 0.11, mh + 0.31), m, 'trim', 0.008)
    log = mat('log', (0.22, 0.15, 0.1), rough=0.9, bump=bump_noise(0.6, 30))
    for i, dy in enumerate((0.12, 0.24)):
        cyl('fp_log', 0.05, 0.5, (cx, D + dy, 0.1 + i * 0.07), log, verts=12, rot=(0, math.pi / 2, 0.15 * (1 - 2 * i)))
    return mh + 0.33

def console(x, y, w=1.1, d=0.34, h=0.8, along='y'):
    wood = mat('console_wood', (0.3, 0.2, 0.12), rough=0.4, tex=tex_noise_color((0.24, 0.15, 0.09), (0.36, 0.24, 0.14), 6, 8))
    sx, sy = (d, w) if along == 'y' else (w, d)
    box('console_top', (sx, sy, 0.04), (x, y, h), wood, bevel=0.006)
    box('console_shelf', (sx - 0.06, sy - 0.08, 0.025), (x, y, 0.2), wood, bevel=0.004)
    for ax in (-1, 1):
        for ay in (-1, 1):
            box('console_leg', (0.04, 0.04, h), (x + ax * (sx / 2 - 0.03), y + ay * (sy / 2 - 0.03), h / 2), wood)

def mirror(wall, W, D, c, z, w, h, frame_col=(0.75, 0.6, 0.35), metal=1.0):
    fr = mat('mirror_frame_%d' % int(frame_col[0] * 100), frame_col, rough=0.3, metal=metal)
    gl = mat('mirror_glass', (0.9, 0.9, 0.9), rough=0.02, metal=1.0)
    if wall == 'back':
        box('mirror_frame', (w, 0.03, h), (c, D - 0.02, z), fr, bevel=0.006)
        box('mirror', (w - 0.06, 0.03, h - 0.06), (c, D - 0.024, z), gl)
    else:
        x = 0.02 if wall == 'left' else W - 0.02; s = 1 if wall == 'left' else -1
        box('mirror_frame', (0.03, w, h), (x, c, z), fr, bevel=0.006)
        box('mirror', (0.03, w - 0.06, h - 0.06), (x + s * 0.004, c, z), gl)

def flush_light(x, y, H, energy=60):
    cyl('fl_ring', 0.16, 0.05, (x, y, H - 0.025), M_TRIM(), 'none')
    cyl('fl_glass', 0.14, 0.03, (x, y, H - 0.06), mat('fl_glow', (1, 0.95, 0.85), rough=0.5, emit=((1, 0.93, 0.8), 6)))
    point((x, y, H - 0.2), energy, 0.12)

# -------------------------------------------------------------- more rooms

def room_primary():
    """Primary suite: tall headboard between two windows, bench, accent wall behind the bed."""
    W, D, H = 5.6, 5.0, 2.7
    world_hdri('forest_slope.hdr', 1.1, 190)
    p = shell(W, D, H, {'back': 'accent'})
    floor_wood(W, D, tint=(0.7, 0.6, 0.5))
    bx = W / 2
    for cx in (0.85, W - 0.85):
        window('back', p['back'], W, D, cx, 0.8, 0.85, 1.5)
    door('right', p['right'], W, D, 1.7)
    baseboards(W, D); crown(W, D, H)
    by = bed(bx, D, w=1.95, L=2.1, head_h=1.45, frame=(0.62, 0.58, 0.52), linen=(0.93, 0.92, 0.89), throw=(0.3, 0.36, 0.42), pillows=2, name='kbed')
    for s in (-1, 1):
        nightstand(bx + s * 1.42, D, color=(0.3, 0.21, 0.14), name='ns%d' % (s + 1))
    rug(bx, by - 0.5, 3.4, 2.6, ((0.82, 0.8, 0.75), (0.62, 0.6, 0.56), (0.82, 0.8, 0.75)))
    bench = mat('bench_fabric', (0.78, 0.74, 0.66), rough=0.95, bump=bump_noise(0.25, 200))
    box('bench', (1.5, 0.42, 0.14), (bx, by - 1.35, 0.42), bench, bevel=0.04)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box('bench_leg', (0.035, 0.035, 0.36), (bx + sx * 0.68, by - 1.35 + sy * 0.16, 0.18), M_BLACK())
    art('back', W, D, bx, 2.0, 1.3, 0.5, ((0.6, 0.62, 0.6), (0.88, 0.84, 0.76)))
    glb('SheenChair.glb', (1.25, 2.0, 0), -math.pi / 2 - 0.6)
    floor_lamp(0.45, 2.8, 1.55)
    glb('DiffuseTransmissionPlant.glb', (5.05, 0.6, 0), 1.0, 1.3)
    sun((math.radians(55), 0, math.radians(160)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.6, 45)
    camera((4.95, 0.4, 1.45), (2.1, D, 0.95), lens=19)

def room_kids():
    """Kids / guest room: twin bed, desk, board-and-batten wainscot."""
    W, D, H = 4.2, 4.2, 2.6
    world_hdri('forest_slope.hdr', 1.1, 175)
    p = shell(W, D, H)
    floor_wood(W, D, tint=(0.9, 0.8, 0.66))
    window('back', p['back'], W, D, 2.75, 1.12, 1.2, 1.2)
    door('right', p['right'], W, D, 1.2)
    crown(W, D, H)
    wainscot(W, D, 1.0, walls=('back', 'left'))
    baseboards(W, D, skip=('back', 'left'))
    by = bed(1.0, D, w=1.0, L=2.0, head_h=1.1, frame=(0.86, 0.85, 0.82), linen=(0.92, 0.91, 0.88), throw=(0.2, 0.33, 0.45), pillows=1, name='twin')
    nightstand(1.9, D, color=(0.86, 0.85, 0.82), name='nsk')
    rug(2.1, 2.0, 2.2, 1.7, ((0.3, 0.42, 0.5), (0.85, 0.82, 0.74), (0.3, 0.42, 0.5)))
    # desk under the window
    wood = mat('desk_wood', (0.62, 0.48, 0.32), rough=0.45, tex=tex_noise_color((0.52, 0.4, 0.26), (0.68, 0.54, 0.38), 5, 8))
    white = mat('desk_white', (0.9, 0.9, 0.88), rough=0.4)
    dx = 3.3
    box('desk_top', (1.3, 0.6, 0.035), (dx, D - 0.34, 0.75), wood, bevel=0.005)
    box('desk_drawers', (0.4, 0.55, 0.72), (dx + 0.44, D - 0.34, 0.36), white, bevel=0.005)
    for i in range(3):
        box('desk_draw', (0.36, 0.015, 0.2), (dx + 0.44, D - 0.622, 0.14 + i * 0.23), white, bevel=0.004)
        box('desk_pull', (0.1, 0.015, 0.012), (dx + 0.44, D - 0.635, 0.14 + i * 0.23), M_BLACK())
    for sy in (-1, 1):
        box('desk_leg', (0.04, 0.04, 0.73), (dx - 0.6, D - 0.34 + sy * 0.25, 0.365), white)
    glb('ChairDamaskPurplegold.glb', (dx - 0.15, D - 1.0, 0), 0.25)
    table_lamp(dx + 0.42, D - 0.25, 0.77)
    # wall shelves with books above the bed side
    sh = mat('shelf_wood', (0.62, 0.48, 0.32), rough=0.45)
    for k, z in enumerate((1.45, 1.85)):
        box('wshelf', (0.24, 1.1, 0.03), (0.12, 2.3, z), sh, bevel=0.004)
    random.seed(5)
    cols = ((0.75, 0.3, 0.25), (0.2, 0.4, 0.55), (0.85, 0.7, 0.3), (0.3, 0.5, 0.35), (0.85, 0.82, 0.76))
    for z in (1.465, 1.865):
        y = 1.85
        while y < 2.6:
            t = random.uniform(0.025, 0.05); h = random.uniform(0.18, 0.26); ci = random.randrange(5)
            box('kbook', (0.17, t, h), (0.11, y, z + h / 2), mat('kb%d' % ci, cols[ci], rough=0.8), bevel=0.002)
            y += t + 0.003
    art('back', W, D, 1.0, 1.75, 0.6, 0.6, ((0.3, 0.45, 0.55), (0.9, 0.82, 0.6)))
    glb('SpecularSilkPouf.glb', (2.5, 1.55, 0), 0.4, 0.9)
    sun((math.radians(52), 0, math.radians(165)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.0, 38)
    camera((3.85, 0.35, 1.45), (1.5, D, 0.95), lens=18)

def room_kitchen2():
    """Kitchen with island: full cabinet run with range and hood, island with stools, pendants."""
    W, D, H = 5.8, 5.0, 2.7
    world_hdri('forest_slope.hdr', 1.1, 250)
    p = shell(W, D, H)
    box('floor', (W + 2 * T, D + 2 * T, 0.1), (W / 2, D / 2, -0.05), M_HARDWOOD(tint=(0.92, 0.84, 0.72)))
    window('left', p['left'], W, D, 2.6, 0.95, 1.5, 1.3)
    baseboards(W, D, skip=('back',)); crown(W, D, H)
    quartz = mat('counter', (0.86, 0.85, 0.83), rough=0.2, tex=tex_noise_color((0.8, 0.79, 0.77), (0.92, 0.91, 0.9), 3, 12))
    splash = mat('backsplash', (0.9, 0.9, 0.88), rough=0.12, bump=bump_tiles(1.0, 0.15, 0.075))
    steel = M_STEEL()
    rx = 2.45                         # range center
    base_run(0.0, rx - 0.39, D, 4, 'bl', quartz, splash=splash)
    base_run(rx + 0.39, 4.75, D, 4, 'br', quartz, splash=splash)
    box('splash_range', (0.78, 0.01, 0.75), (rx, D - 0.005, 1.3), splash)
    upper_run(0.0, rx - 0.5, D, 4, name='ul')
    upper_run(rx + 0.5, 4.75, D, 4, name='ur')
    box('range', (0.76, 0.62, 0.9), (rx, D - 0.31, 0.45), steel, bevel=0.005)
    box('range_door', (0.7, 0.02, 0.5), (rx, D - 0.625, 0.4), mat('glass_black', (0.02, 0.02, 0.02), rough=0.05))
    box('range_handle', (0.6, 0.03, 0.025), (rx, D - 0.65, 0.72), steel)
    box('cooktop', (0.74, 0.58, 0.012), (rx, D - 0.31, 0.906), mat('glass_black', (0.02, 0.02, 0.02), rough=0.05))
    for kx in (-0.24, -0.08, 0.08, 0.24):
        cyl('range_knob', 0.02, 0.03, (rx + kx, D - 0.635, 0.84), steel, rot=(math.pi / 2, 0, 0), verts=16)
    # wood hood
    hoodm = M_CAB()
    box('hood_body', (0.98, 0.5, 0.5), (rx, D - 0.25, 1.75), hoodm, 'cabinets', 0.01)
    box('hood_top', (0.7, 0.4, 0.6), (rx, D - 0.2, 2.3), hoodm, 'cabinets', 0.01)
    box('hood_band', (1.0, 0.52, 0.07), (rx, D - 0.26, 1.53), mat('hood_wood', (0.45, 0.32, 0.2), rough=0.45), bevel=0.006)
    # fridge with panel surround on the right
    box('fridge_side', (0.05, 0.68, 2.25), (4.775, D - 0.34, 1.125), M_CAB(), 'cabinets', 0.003)
    box('fridge', (0.92, 0.7, 1.8), (5.28, D - 0.36, 0.9), steel, bevel=0.008)
    box('fridge_gap', (0.92, 0.012, 0.012), (5.28, D - 0.712, 0.72), mat('toe', (0.1, 0.1, 0.1), rough=0.8))
    box('fridge_split', (0.012, 0.012, 1.06), (5.28, D - 0.712, 1.26), mat('toe', (0.1, 0.1, 0.1), rough=0.8))
    for hx in (-0.05, 0.05):
        box('fridge_handle', (0.022, 0.04, 0.7), (5.28 + hx, D - 0.735, 1.25), steel, bevel=0.004)
    box('fridge_handle2', (0.6, 0.04, 0.022), (5.28, D - 0.735, 0.62), steel, bevel=0.004)
    box('fridge_top', (0.98, 0.6, 0.42), (5.28, D - 0.3, 2.04), M_CAB(), 'cabinets', 0.004)
    for fx in (-0.235, 0.235):
        box('fridge_top_door', (0.45, 0.02, 0.38), (5.28 + fx, D - 0.61, 2.04), M_CAB(), 'cabinets', 0.004)
    # sink under nothing special: place at left run
    box('sink', (0.7, 0.42, 0.02), (1.05, D - 0.34, 0.935), steel)
    cyl('faucet', 0.014, 0.34, (1.05, D - 0.1, 1.11), steel)
    box('faucet_spout', (0.02, 0.2, 0.02), (1.05, D - 0.19, 1.27), steel)
    # island
    ix, iy, iw, idp = 2.55, 2.35, 2.3, 0.95
    cab = M_CAB()
    box('island', (iw, idp - 0.3, 0.86), (ix, iy + 0.15, 0.47), cab, 'cabinets', 0.004)
    box('island_toe', (iw - 0.1, idp - 0.4, 0.06), (ix, iy + 0.15, 0.03), mat('toe', (0.1, 0.1, 0.1), rough=0.8))
    for i in range(4):
        px = ix - iw / 2 + iw * (i + 0.5) / 4
        box('island_panel', (iw / 4 - 0.1, 0.012, 0.62), (px, iy - 0.18 - 0.004, 0.47), cab, 'cabinets', 0.006)
    for sx in (-1, 1):
        box('island_end', (0.012, idp - 0.46, 0.62), (ix + sx * (iw / 2 + 0.004), iy + 0.15, 0.47), cab, 'cabinets', 0.006)
    box('island_top', (iw + 0.12, idp + 0.08, 0.05), (ix, iy, 0.925), quartz, bevel=0.008)
    for i in range(3):
        stool(ix - 0.72 + i * 0.72, iy - 0.42)
    for dxp in (-0.6, 0.6):
        pendant(ix + dxp, iy, H, 0.85, 0.17, (0.75, 0.6, 0.35), 22)
    glb('GlassVaseFlowers.glb', (ix + 0.55, iy + 0.05, 0.95), 0, 1.3)
    bowl = mat('bowl_wood', (0.45, 0.3, 0.18), rough=0.5)
    cyl('bowl', 0.16, 0.07, (ix - 0.5, iy + 0.05, 0.985), bowl, bevel=0.01)
    for k in range(5):
        sphere('fruit', 0.04, (ix - 0.5 + 0.07 * math.cos(k * 1.3), iy + 0.05 + 0.07 * math.sin(k * 1.3), 1.04), mat('lemon', (0.85, 0.7, 0.12), rough=0.5))
    glb('DiffuseTransmissionPlant.glb', (0.45, 0.6, 0), 0.4, 1.3)
    sun((math.radians(50), 0, math.radians(-75)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.8, 60)
    camera((5.3, 0.35, 1.5), (2.0, D, 1.0), lens=19)

def room_bathroom():
    """Bathroom: double vanity (cabinets), framed mirrors, freestanding tub, wainscot."""
    W, D, H = 3.6, 3.4, 2.55
    world_hdri('forest_slope.hdr', 0.9, 100)
    p = shell(W, D, H)
    floor_tile(W, D, (0.3, 0.31, 0.33), 0.3, rough=0.3)
    window('left', p['left'], W, D, 1.75, 1.2, 0.9, 1.0)
    door('right', p['right'], W, D, 1.05, dw=0.76)
    crown(W, D, H)
    baseboards(W, D, skip=('back',))
    marble = mat('counter', (0.9, 0.9, 0.89), rough=0.15, tex=tex_noise_color((0.82, 0.82, 0.82), (0.96, 0.96, 0.95), 2.5, 12))
    vx0, vx1 = 1.2, W - 0.15
    base_run(vx0, vx1, D, 4, 'van', marble)
    box('van_splash', (vx1 - vx0, 0.02, 0.1), ((vx0 + vx1) / 2, D - 0.01, 0.99), marble)
    box('van_end', (0.012, 0.56, 0.74), (vx0 - 0.004, D - 0.3, 0.49), M_CAB(), 'cabinets', 0.006)
    white = mat('porcelain', (0.93, 0.93, 0.92), rough=0.08)
    brass = M_BRASS()
    for sx in (vx0 + 0.58, vx1 - 0.58):
        box('basin', (0.5, 0.36, 0.015), (sx, D - 0.33, 0.942), white, bevel=0.006)
        sphere('basin_bowl', 0.2, (sx, D - 0.33, 0.955), mat('basin_in', (0.8, 0.8, 0.8), rough=0.1), scale=(1.1, 0.8, 0.12))
        cyl('bfaucet', 0.013, 0.2, (sx, D - 0.1, 1.04), brass)
        box('bfaucet_sp', (0.02, 0.13, 0.02), (sx, D - 0.16, 1.14), brass)
        for hx in (-0.09, 0.09):
            cyl('bhandle', 0.012, 0.06, (sx + hx, D - 0.1, 0.97), brass, verts=12)
        mirror('back', W, D, sx, 1.62, 0.66, 0.95, (0.75, 0.6, 0.35))
        cyl('sconce_arm', 0.008, 0.08, (sx, D - 0.04, 2.25), brass, rot=(math.pi / 2, 0, 0), verts=8)
        cyl('sconce', 0.035, 0.34, (sx, D - 0.1, 2.25), mat('sconce_glass', (1, 0.96, 0.9), rough=0.4, emit=((1, 0.92, 0.8), 2.5)), rot=(0, math.pi / 2, 0), verts=24)
        point((sx, D - 0.25, 2.2), 6, 0.08)
    # tub along the left wall
    tubm = mat('tub', (0.94, 0.94, 0.93), rough=0.12)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(0.52, D - 0.95, 0.42), segments=64, ring_count=32)
    tub = bpy.context.object; tub.scale = (0.4, 0.86, 0.56); bpy.ops.object.transform_apply(scale=True)
    cut(tub, (2, 3, 1), (0.52, D - 0.95, 0.62 + 0.5))
    cut(tub, (2, 3, 1), (0.52, D - 0.95, -0.5 + 0.02))
    sol = tub.modifiers.new('solid', 'SOLIDIFY'); sol.thickness = 0.045; sol.offset = -1
    obj_set(tub, tubm, 'none', smooth=True)
    box('tub_base', (0.5, 1.2, 0.04), (0.52, D - 0.95, 0.04), tubm, bevel=0.015)
    cyl('tub_filler', 0.016, 0.95, (0.16, D - 0.3, 0.475), brass)
    box('tub_spout', (0.18, 0.025, 0.025), (0.25, D - 0.3, 0.94), brass)
    # towels, stool, mat, plant
    towel = mat('towel', (0.86, 0.84, 0.8), rough=1.0, bump=bump_noise(0.5, 300))
    cyl('towel_bar', 0.01, 0.6, (W - 0.07, 2.25, 1.15), brass, rot=(math.pi / 2, 0, 0), verts=12)
    box('towel1', (0.05, 0.36, 0.55), (W - 0.07, 2.25, 0.9), towel, bevel=0.015)
    st = mat('teak', (0.5, 0.36, 0.22), rough=0.5, tex=tex_noise_color((0.42, 0.3, 0.18), (0.56, 0.42, 0.26), 6, 8))
    box('stool_top', (0.36, 0.36, 0.035), (1.25, 1.6, 0.44), st, bevel=0.006)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box('stool_leg', (0.03, 0.03, 0.43), (1.25 + sx * 0.15, 1.6 + sy * 0.15, 0.215), st)
    box('stool_towel', (0.28, 0.2, 0.07), (1.25, 1.6, 0.495), towel, bevel=0.02)
    box('bath_mat', (0.6, 0.9, 0.014), (1.3, D - 1.0, 0.007), mat('bath_mat', (0.82, 0.8, 0.76), rough=1.0, bump=bump_noise(0.6, 400)), bevel=0.005)
    glb('GlassVaseFlowers.glb', ((vx0 + vx1) / 2, D - 0.2, 0.94), 0, 1.0)
    wainscot(W, D, 1.0, walls=('left',), gaps={'left': []})
    sun((math.radians(50), 0, math.radians(-80)), 4.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 1.8, 20)
    camera((3.3, 0.3, 1.5), (1.3, D, 0.95), lens=17)

def room_family():
    """Family room: fireplace with painted mantel, built-ins on both sides, sectional."""
    W, D, H = 6.4, 5.6, 2.75
    world_hdri('forest_slope.hdr', 1.1, 120)
    p = shell(W, D, H)
    floor_wood(W, D, tint=(0.5, 0.38, 0.3))
    for cy in (2.0, 4.0):
        window('left', p['left'], W, D, cy, 0.7, 1.1, 1.6)
    baseboards(W, D, skip=('back',)); crown(W, D, H)
    fx = W / 2
    top = fireplace(p['back'], fx, D, 1.4)
    builtin(0.25, fx - 1.2, D, H, 'biL', seed=3)
    builtin(fx + 1.2, W - 0.25, D, H, 'biR', seed=8)
    box('bb_fp_l', (0.2, 0.018, 0.13), (fx - 1.1, D - 0.009, 0.065), M_TRIM(), 'trim', 0.004)
    box('bb_fp_r', (0.2, 0.018, 0.13), (fx + 1.1, D - 0.009, 0.065), M_TRIM(), 'trim', 0.004)
    art('back', W, D, fx, top + 0.6, 1.15, 0.85, ((0.35, 0.42, 0.42), (0.82, 0.76, 0.64)))
    for i, dx in enumerate((-0.6, 0.62)):
        cyl('mantel_candle%d' % i, 0.035, 0.22 + i * 0.08, (fx + dx, D - 0.11, top + 0.12 + i * 0.04), mat('pot', (0.85, 0.83, 0.78), rough=0.5), bevel=0.005)
    rug(fx, D - 2.75, 3.8, 2.8, ((0.78, 0.74, 0.66), (0.36, 0.4, 0.46), (0.78, 0.74, 0.66)))
    sofa(fx, D - 4.05, w=2.6, d=1.0, color=(0.62, 0.6, 0.56), facing='+y', name='sofaA')
    glb('GlamVelvetSofa.glb', (fx - 2.25, D - 2.6, 0), math.pi / 2)
    coffee_table(fx, D - 2.7, 0.55)
    glb('SheenChair.glb', (fx + 2.2, D - 2.3, 0), math.pi + 0.55)
    floor_lamp(0.4, 3.0, 1.55)
    glb('DiffuseTransmissionPlant.glb', (0.5, 0.6, 0), 0.4, 1.5)
    sun((math.radians(48), 0, math.radians(-70)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 3.0, 60)
    camera((5.85, 0.4, 1.5), (2.5, D, 1.0), lens=19)

def room_office():
    """Home office: built-in bookcase wall (cabinets), desk, window."""
    W, D, H = 4.2, 4.2, 2.65
    world_hdri('forest_slope.hdr', 1.1, 100)
    p = shell(W, D, H)
    floor_wood(W, D, tint=(0.6, 0.47, 0.37))
    window('left', p['left'], W, D, 2.3, 0.8, 1.3, 1.5)
    door('right', p['right'], W, D, 1.25)
    baseboards(W, D, skip=('back',)); crown(W, D, H)
    builtin(0.15, W / 2 - 0.01, D, H, 'offL', seed=4)
    builtin(W / 2 + 0.01, W - 0.15, D, H, 'offR', seed=9)
    wood = mat('desk_walnut', (0.32, 0.21, 0.13), rough=0.4, tex=tex_noise_color((0.25, 0.16, 0.09), (0.38, 0.26, 0.16), 5, 8))
    dx, dy = 2.0, 2.35
    box('desk_top', (1.7, 0.78, 0.045), (dx, dy, 0.75), wood, bevel=0.006)
    for sx in (-1, 1):
        box('desk_side', (0.045, 0.7, 0.73), (dx + sx * 0.8, dy, 0.365), wood, bevel=0.004)
    box('desk_modesty', (1.56, 0.03, 0.42), (dx, dy - 0.3, 0.5), wood)
    glb('ChairDamaskPurplegold.glb', (dx, dy + 0.85, 0), math.pi)
    # laptop + lamp + books
    alu = mat('alu', (0.6, 0.6, 0.62), rough=0.3, metal=1.0)
    box('laptop_base', (0.34, 0.24, 0.014), (dx - 0.1, dy + 0.05, 0.78), alu, bevel=0.003)
    o = box('laptop_lid', (0.34, 0.012, 0.23), (dx - 0.1, dy - 0.09, 0.89), alu, bevel=0.003); o.rotation_euler = (math.radians(15), 0, 0)
    table_lamp(dx + 0.6, dy - 0.1, 0.773)
    b1 = mat('book1', (0.55, 0.45, 0.35), rough=0.8); b2 = mat('book2', (0.25, 0.3, 0.33), rough=0.8)
    box('dbook1', (0.24, 0.17, 0.03), (dx - 0.58, dy, 0.788), b1, bevel=0.003)
    box('dbook2', (0.21, 0.15, 0.025), (dx - 0.58, dy, 0.816), b2, bevel=0.003)
    rug(dx, dy + 0.1, 2.8, 2.1, ((0.6, 0.3, 0.22), (0.22, 0.24, 0.3), (0.78, 0.7, 0.56)))
    glb('SheenChair.glb', (1.0, 1.4, 0), -math.pi / 2 - 0.7)
    glb('DiffuseTransmissionPlant.glb', (3.75, 0.5, 0), 1.4, 1.3)
    sun((math.radians(50), 0, math.radians(-80)), 5.0, 1.0)
    area((W / 2, D / 2, H - 0.05), 2.0, 40)
    camera((3.85, 0.35, 1.5), (1.6, D, 1.0), lens=18)

def room_hallway():
    """Hallway: four doors, board-and-batten wainscot, runner."""
    W, D, H = 2.3, 6.6, 2.6
    world_hdri('forest_slope.hdr', 0.6, 0)
    p = shell(W, D, H)
    floor_wood(W, D, tint=(0.62, 0.5, 0.4))
    dw, cas = 0.86, 0.1
    left_doors, right_doors = (2.4, 5.0), (3.7,)
    for cy in left_doors:
        door('left', p['left'], W, D, cy)
    for cy in right_doors:
        door('right', p['right'], W, D, cy)
    door_back(p['back'], W, D, W / 2)
    crown(W, D, H)
    g = lambda ys: [(cy - dw / 2 - cas, cy + dw / 2 + cas) for cy in ys]
    wainscot(W, D, 0.95, walls=('left', 'right', 'back'),
             gaps={'left': g(left_doors), 'right': g(right_doors), 'back': g((W / 2,))}, step=0.5)
    # baseboard pieces are part of the wainscot; add the base shoe
    m = M_TRIM()
    for a, b in _spans(D, g(left_doors)):
        box('bb_l', (0.022, b - a, 0.14), (0.017, (a + b) / 2, 0.07), m, 'trim', 0.004)
    for a, b in _spans(D, g(right_doors)):
        box('bb_r', (0.022, b - a, 0.14), (W - 0.017, (a + b) / 2, 0.07), m, 'trim', 0.004)
    for a, b in _spans(W, g((W / 2,))):
        box('bb_b', (b - a, 0.022, 0.14), ((a + b) / 2, D - 0.017, 0.07), m, 'trim', 0.004)
    runner = mat('runner', (0.3, 0.36, 0.42), rough=1.0, bump=bump_noise(0.5, 400))
    runb = mat('runner_b', (0.8, 0.76, 0.68), rough=1.0, bump=bump_noise(0.5, 400))
    box('runner_border', (1.0, 5.2, 0.012), (W / 2, 3.4, 0.006), runb, bevel=0.004)
    box('runner', (0.8, 5.0, 0.014), (W / 2, 3.4, 0.007), runner)
    console(W - 0.2, 1.75, 1.0, 0.3, 0.8, along='y')
    mirror('right', W, D, 1.75, 1.6, 0.7, 0.9, (0.1, 0.09, 0.08), metal=0.2)
    table_lamp(W - 0.2, 1.45, 0.82)
    glb('GlassVaseFlowers.glb', (W - 0.2, 2.05, 0.82), 0, 1.1)
    art('left', W, D, 3.7, 1.6, 0.6, 0.8, ((0.6, 0.62, 0.58), (0.88, 0.84, 0.76)))
    for y in (1.6, 3.7, 5.6):
        flush_light(W / 2, y, H, 22)
    area((W / 2, 1.0, H - 0.05), 1.2, 9)
    camera((0.95, 0.25, 1.5), (1.3, D, 1.1), lens=17)

def room_exterior2():
    """One-story ranch with front porch and garage: siding = walls, trim, front door + shutters = accent."""
    world_hdri('rooitou_park.hdr', 0.9, 60)
    grass = M_IMAGE('lawn_ext', 'grasslight-big.jpg', (0.15, 0.15, 0.15), rough=0.95)
    box('lawn', (90, 90, 0.1), (0, 0, -0.05), grass)
    HW, HD, H1 = 16.0, 8.0, 2.9
    siding = mat('siding', (0.8, 0.8, 0.79), rough=0.8, spec=0.3)
    trim = M_TRIM()
    accent = mat('front_door', (0.8, 0.8, 0.79), rough=0.3)
    found = M_IMAGE('foundation', 'brick_diffuse.jpg', (0.8, 0.8, 0.8), rough=0.9, bump_file='brick_bump.jpg', bump=0.4)
    roofm = mat('roof', (0.045, 0.045, 0.05), rough=0.9, spec=0.2, bump=bump_tiles(3.0, 0.33, 0.2))
    z0 = 0.4
    box('foundation', (HW + 0.1, HD + 0.1, z0), (0, 0, z0 / 2), found)
    box('house_core', (HW, HD, H1), (0, 0, z0 + H1 / 2), siding, 'walls')
    fy = -HD / 2 - 0.05
    for i in range(int(H1 / 0.16)):
        o = box('clap%d' % i, (HW, 0.03, 0.17), (0, -HD / 2 - 0.012, z0 + i * 0.16 + 0.08), siding, 'walls')
        o.rotation_euler = (math.radians(-6), 0, 0)
    def gable_roof(x0, x1, y0, y1, zb, rise, name, axis='x', over=0.5):
        if axis == 'x':
            v = [(x0 - over, y0 - over, zb), (x1 + over, y0 - over, zb), (x1 + over, y1 + over, zb), (x0 - over, y1 + over, zb),
                 (x0 - over, (y0 + y1) / 2, zb + rise), (x1 + over, (y0 + y1) / 2, zb + rise)]
            f = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5)]
        else:
            v = [(x0 - over, y0 - over, zb), (x1 + over, y0 - over, zb), (x1 + over, y1, zb), (x0 - over, y1, zb),
                 ((x0 + x1) / 2, y0 - over, zb + rise), ((x0 + x1) / 2, y1, zb + rise)]
            f = [(0, 4, 5, 3), (1, 2, 5, 4)]
        me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.update()
        ro = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ro)
        sol = ro.modifiers.new('solid', 'SOLIDIFY'); sol.thickness = 0.14
        obj_set(ro, roofm, 'none')
    zt = z0 + H1
    gable_roof(-HW / 2, HW / 2, -HD / 2, HD / 2, zt, 2.3, 'roof_main')
    box('soffit', (HW + 1.0, HD + 1.0, 0.06), (0, 0, zt + 0.02), trim, 'trim')
    box('fascia', (HW + 1.0, 0.06, 0.2), (0, -HD / 2 - 0.52, zt - 0.04), trim, 'trim', 0.01)
    box('frieze', (HW, 0.05, 0.2), (0, fy, zt - 0.12), trim, 'trim', 0.005)
    for sx in (-1, 1):
        box('corner', (0.16, 0.06, H1), (sx * (HW / 2 - 0.08), fy, z0 + H1 / 2), trim, 'trim', 0.005)
    gl = mat('ext_glass', (0.12, 0.14, 0.16), rough=0.05, spec=0.8)
    shut = mat('shutter', (0.8, 0.8, 0.79), rough=0.45)
    def ewin(cx, zb, w=0.95, h=1.45, shutters=True, y=fy):
        box('ew_glass', (w, 0.02, h), (cx, y - 0.01, zb + h / 2), gl)
        for nm, s_, c in (('ew_l', (0.11, 0.05, h + 0.22), (cx - w / 2 - 0.055, y - 0.03, zb + h / 2)),
                          ('ew_r', (0.11, 0.05, h + 0.22), (cx + w / 2 + 0.055, y - 0.03, zb + h / 2)),
                          ('ew_t', (w + 0.36, 0.07, 0.16), (cx, y - 0.04, zb + h + 0.1)),
                          ('ew_b', (w + 0.3, 0.08, 0.07), (cx, y - 0.04, zb - 0.04)),
                          ('ew_mid', (w, 0.05, 0.05), (cx, y - 0.025, zb + h / 2)),
                          ('ew_mh1', (w, 0.04, 0.025), (cx, y - 0.02, zb + h / 4)),
                          ('ew_mh2', (w, 0.04, 0.025), (cx, y - 0.02, zb + 3 * h / 4))):
            box(nm, s_, c, trim, 'trim', 0.004)
        nv = max(2, int(round(w / 0.45)))
        for i in range(1, nv):
            box('ew_mv', (0.03, 0.04, h), (cx - w / 2 + w * i / nv, y - 0.02, zb + h / 2), trim, 'trim', 0.004)
        if shutters:
            for sd in (-1, 1):
                sx = cx + sd * (w / 2 + 0.11 + 0.24)
                box('shutter', (0.45, 0.04, h + 0.1), (sx, y - 0.03, zb + h / 2), shut, 'accent', 0.005)
                for k in range(9):
                    box('louver', (0.38, 0.02, 0.03), (sx, y - 0.055, zb + 0.12 + k * (h - 0.15) / 9), shut, 'accent')
    ewin(-6.2, z0 + 0.85, 1.0, 1.4)
    ewin(-3.6, z0 + 0.85, 1.8, 1.4)
    # porch: slab, columns, front-facing gable
    px0, px1, pd = -2.3, 1.1, 1.9
    stone = mat('stone', (0.58, 0.56, 0.52), rough=0.85, bump=bump_noise(0.3, 20))
    box('porch_slab', (px1 - px0 + 0.3, pd + 0.2, z0), ((px0 + px1) / 2, -HD / 2 - pd / 2, z0 / 2), stone, bevel=0.01)
    box('porch_step', (1.8, 0.4, z0 / 2), ((px0 + px1) / 2, -HD / 2 - pd - 0.25, z0 / 4), stone, bevel=0.01)
    for cx in (px0 + 0.15, px1 - 0.15):
        box('col', (0.24, 0.24, H1 - 0.3), (cx, -HD / 2 - pd + 0.15, z0 + (H1 - 0.3) / 2), trim, 'trim', 0.01)
        box('col_base', (0.32, 0.32, 0.18), (cx, -HD / 2 - pd + 0.15, z0 + 0.09), trim, 'trim', 0.01)
        box('col_cap', (0.32, 0.32, 0.12), (cx, -HD / 2 - pd + 0.15, z0 + H1 - 0.36), trim, 'trim', 0.01)
    box('porch_beam', (px1 - px0 + 0.1, 0.26, 0.3), ((px0 + px1) / 2, -HD / 2 - pd + 0.15, zt - 0.15), trim, 'trim', 0.01)
    box('porch_ceiling', (px1 - px0, pd, 0.05), ((px0 + px1) / 2, -HD / 2 - pd / 2, zt - 0.02), trim, 'trim')
    gable_roof(px0, px1, -HD / 2 - pd, -HD / 2 + 2.5, zt, 1.35, 'roof_porch', axis='y', over=0.35)
    # gable face (siding) + rake trim
    gv = [(px0 - 0.05, -HD / 2 - pd + 0.02, zt), (px1 + 0.05, -HD / 2 - pd + 0.02, zt), ((px0 + px1) / 2, -HD / 2 - pd + 0.02, zt + 1.18)]
    me = bpy.data.meshes.new('gable'); me.from_pydata(gv, [], [(0, 1, 2)]); me.update()
    go = bpy.data.objects.new('gable_face', me); bpy.context.collection.objects.link(go)
    obj_set(go, siding, 'walls')
    half = (px1 - px0) / 2 + 0.4; ang = math.atan2(1.35, half)
    for sd in (-1, 1):
        o = box('rake', (math.hypot(half, 1.35) + 0.1, 0.05, 0.16), ((px0 + px1) / 2 + sd * half / 2, -HD / 2 - pd - 0.33, zt + 1.35 / 2 + 0.02), trim, 'trim', 0.008)
        o.rotation_euler = (0, sd * ang, 0)
    # front door
    dw, dh = 0.95, 2.1; dxc = (px0 + px1) / 2
    box('fdoor', (dw, 0.06, dh), (dxc, fy - 0.02, z0 + dh / 2), accent, 'accent', 0.005)
    for i, (zz, ph) in enumerate(((0.18, 0.7), (0.98, 0.5))):
        for j in (-1, 1):
            box('fdoor_panel', (0.34, 0.015, ph), (dxc + j * 0.21, fy - 0.055, z0 + zz + ph / 2), accent, 'accent', 0.01)
    box('fdoor_lite', (0.7, 0.012, 0.4), (dxc, fy - 0.055, z0 + 1.78), gl)
    sphere('fknob', 0.035, (dxc + 0.37, fy - 0.08, z0 + 1.0), M_BRASS())
    for sd in (-1, 1):
        box('fdoor_cas', (0.13, 0.06, dh + 0.1), (dxc + sd * (dw / 2 + 0.065), fy - 0.04, z0 + (dh + 0.1) / 2), trim, 'trim', 0.006)
    box('fdoor_head', (dw + 0.4, 0.08, 0.18), (dxc, fy - 0.05, z0 + dh + 0.17), trim, 'trim', 0.008)
    # garage on the right
    gx, gw, gh = 5.0, 4.9, 2.15
    box('garage_door', (gw, 0.05, gh), (gx, fy - 0.01, gh / 2 + 0.02), trim, 'trim', 0.004)
    for r in range(4):
        for c in range(8):
            box('gpanel', (gw / 8 - 0.09, 0.012, gh / 4 - 0.1), (gx - gw / 2 + gw * (c + 0.5) / 8, fy - 0.04, 0.02 + gh * (r + 0.5) / 4), trim, 'trim', 0.012)
    for r in range(1, 4):
        box('gseam', (gw, 0.004, 0.008), (gx, fy - 0.037, 0.02 + gh * r / 4), mat('toe', (0.1, 0.1, 0.1), rough=0.8))
    for sd in (-1, 1):
        box('g_cas', (0.14, 0.06, gh + 0.12), (gx + sd * (gw / 2 + 0.07), fy - 0.04, (gh + 0.12) / 2), trim, 'trim', 0.006)
    box('g_head', (gw + 0.4, 0.07, 0.2), (gx, fy - 0.045, gh + 0.14), trim, 'trim', 0.008)
    lamp = mat('lantern', (0.03, 0.03, 0.03), rough=0.4, metal=0.8)
    for lx in (gx - gw / 2 - 0.5, gx + gw / 2 + 0.5):
        box('lantern', (0.14, 0.12, 0.3), (lx, fy - 0.08, 2.05), lamp, bevel=0.01)
    drive = mat('driveway', (0.42, 0.42, 0.42), rough=0.9, bump=bump_noise(0.3, 40))
    box('driveway', (gw + 0.6, 14, 0.02), (gx, fy - 7.0, 0.01), drive)
    path = mat('path', (0.55, 0.52, 0.47), rough=0.9, bump=bump_tiles(1.2, 0.5, 0.5))
    box('path', (1.3, 9, 0.02), (dxc, fy - pd - 4.9, 0.01), path)
    hedge = mat('shrub', (0.08, 0.2, 0.07), rough=0.95, tex=tex_noise_color((0.004, 0.018, 0.004), (0.03, 0.085, 0.025), 30, 10), bump=bump_noise(1.0, 55))
    for i in range(7):
        r = 0.46 + 0.07 * ((i * 37) % 5) / 4
        sphere('shrub%d' % i, r, (-7.3 + i * 0.75, fy - 0.65, r * 0.75), hedge, scale=(1.0, 0.9, 0.85))
    for bx_ in (1.75, 8.1):
        sphere('shrub_r', 0.5, (bx_, fy - 0.6, 0.38), hedge, scale=(1.0, 0.9, 0.85))
    sun((math.radians(50), 0, math.radians(-30)), 3.5, 1.0)
    camera((-1.5, -19.5, 1.75), (0.3, 0, 2.3), lens=27)

ROOMS = {
    'living': room_living, 'family': room_family, 'bedroom': room_bedroom, 'primary': room_primary, 'kids': room_kids,
    'kitchen': room_kitchen, 'kitchen2': room_kitchen2, 'dining': room_dining, 'bathroom': room_bathroom,
    'office': room_office, 'hallway': room_hallway, 'exterior': room_exterior, 'exterior2': room_exterior2,
}

# ---------------------------------------------------------------- rendering

def render(out_png, samples, width, height):
    s = bpy.context.scene
    s.render.resolution_x = width; s.render.resolution_y = height; s.render.resolution_percentage = 100
    s.cycles.samples = samples
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGB'
    s.render.filepath = out_png
    bpy.ops.render.render(write_still=True)

def render_labels(out_png, width, height):
    """Flat emission per label, 1 sample, no AA: every pixel is exactly one label."""
    s = bpy.context.scene
    lm = {}
    for lv in range(7):
        m = bpy.data.materials.new('label%d' % lv); m.use_nodes = True
        nt = m.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        em = nt.nodes.new('ShaderNodeEmission'); out = nt.nodes.new('ShaderNodeOutputMaterial')
        v = lv * 40 / 255.0
        em.inputs['Color'].default_value = (v, v, v, 1); em.inputs['Strength'].default_value = 1.0
        nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
        lm[lv] = m
    for o in s.objects:
        if o.type != 'MESH':
            continue
        lv = int(o.get('label', 0))
        o.data.materials.clear(); o.data.materials.append(lm[lv])
        o.visible_shadow = False
    for o in list(s.objects):
        if o.type == 'LIGHT':
            bpy.data.objects.remove(o, do_unlink=True)
    if s.world:
        s.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    s.view_settings.view_transform = 'Raw'; s.view_settings.look = 'None'
    s.view_settings.exposure = 0.0; s.view_settings.gamma = 1.0
    s.cycles.samples = 1; s.cycles.use_denoising = False
    s.cycles.max_bounces = 0
    s.cycles.filter_width = 0.01
    s.render.dither_intensity = 0
    s.cycles.seed = 0
    s.render.image_settings.file_format = 'PNG'; s.render.image_settings.color_mode = 'BW'
    s.render.image_settings.color_depth = '8'
    s.render.filepath = out_png
    bpy.ops.render.render(write_still=True)

def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    out = args[0]; os.makedirs(out, exist_ok=True)
    samples, width = 160, 1600
    labels_only = False
    names = []
    i = 1
    while i < len(args):
        if args[i] == '--samples': samples = int(args[i + 1]); i += 2
        elif args[i] == '--size': width = int(args[i + 1]); i += 2
        elif args[i] == '--labels-only': labels_only = True; i += 1
        else: names.append(args[i]); i += 1
    names = names or list(ROOMS)
    height = int(width * 2 / 3)
    for name in names:
        t = time.time()
        reset(); _mats.clear(); random.seed(1)
        ROOMS[name]()
        if not labels_only:
            render(os.path.join(out, name + '.png'), samples, width, height)
        s = bpy.context.scene; s.render.resolution_x = width; s.render.resolution_y = height; s.render.resolution_percentage = 100
        render_labels(os.path.join(out, name + '-labels.png'), width, height)
        print('ROOM', name, 'done in', round(time.time() - t), 's', flush=True)

main()
