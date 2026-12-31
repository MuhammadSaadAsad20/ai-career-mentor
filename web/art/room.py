"""Renders the interview room, one image per light, so that the browser can mix the lights itself.

    blender --background --python web/art/room.py -- OUTPUT_FOLDER [view] [width] [samples]

Views: room (wide), hall (tall, for phones), seat (from behind the candidate's chair).
Then web/art/pack.py turns the result into the files that the web app loads.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1 :]
OUT = Path(args[0])
VIEW = args[1] if len(args) > 1 else "room"
WIDTH = int(args[2]) if len(args) > 2 else 640
SAMPLES = int(args[3]) if len(args) > 3 else 64

RINGS = 5
CENTRE_HEIGHT = 2.62

# name: camera position, point it looks at, focal length, height / width, sideways shift
VIEWS = {
    "room": ((0.0, -8.6, 1.12), (0.0, 4.0, 1.98), 27, 9 / 16, -0.17),
    "hall": ((0.0, -10.4, 1.2), (0.0, 4.0, 2.25), 27, 16 / 10, 0.0),
    "seat": ((-2.75, -5.9, 1.5), (0.1, 4.0, 1.72), 30, 5 / 4, 0.0),
}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def material(name, colour, roughness, metallic=0.0, **inputs):
    made = bpy.data.materials.new(name)
    made.use_nodes = True
    shader = made.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*[colour] * 3, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    for key, value in inputs.items():
        shader.inputs[key.replace("_", " ")].default_value = value
    return made


PLASTER = material("plaster", 0.72, 0.95)
WALL = material("wall", 0.16, 0.9)
LACQUER = material("lacquer", 0.035, 0.32, Coat_Weight=0.6, Coat_Roughness=0.12)
STEEL = material("steel", 0.55, 0.2, metallic=1.0)
GLASS = material("glass", 1.0, 0.0, Transmission_Weight=1.0, IOR=1.45)


def floor_material():
    """Polished concrete: mostly a mirror, broken up by faint wear."""
    made = material("floor", 0.045, 0.16)
    nodes, links = made.node_tree.nodes, made.node_tree.links
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.9
    noise.inputs["Detail"].default_value = 9
    spread = nodes.new("ShaderNodeMapRange")
    spread.inputs["From Min"].default_value = 0.3
    spread.inputs["From Max"].default_value = 0.75
    spread.inputs["To Min"].default_value = 0.09
    spread.inputs["To Max"].default_value = 0.27
    position = nodes.new("ShaderNodeNewGeometry")
    links.new(position.outputs["Position"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], spread.inputs["Value"])
    links.new(spread.outputs["Result"], nodes["Principled BSDF"].inputs["Roughness"])
    return made


def mesh(name, points, faces, used, smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.materials.append(used)
    if smooth:
        data.shade_smooth()
    made = bpy.data.objects.new(name, data)
    scene.collection.objects.link(made)
    return made


def ellipse(rx, rz, y, count=256):
    return [
        (rx * math.cos(a), y, CENTRE_HEIGHT + rz * math.sin(a))
        for a in (2 * math.pi * i / count for i in range(count))
    ]


def band(name, first, second, used):
    """The surface between two closed outlines with the same number of points."""
    n = len(first)
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return mesh(name, first + second, faces, used)


lights = []


def emitter(name, points, faces, strength):
    glow = bpy.data.materials.new(name)
    glow.use_nodes = True
    nodes = glow.node_tree.nodes
    nodes.clear()
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Strength"].default_value = strength
    output = nodes.new("ShaderNodeOutputMaterial")
    glow.node_tree.links.new(emission.outputs[0], output.inputs["Surface"])
    made = mesh(name, points, faces, glow)
    lights.append(made)
    return made


# --- The chamber: each ring is a deep recess, lit by a strip hidden behind the lip in front of it.
SIZES = [(4.55, 2.5), (3.62, 1.99), (2.78, 1.53), (2.02, 1.11), (1.34, 0.74), (0.72, 0.4)]
STEP = 0.62
front = 4.0
outline = ellipse(*SIZES[0], front)
# The wall around the first opening: the same points, pushed far out.
far = [
    (p[0] * 6, front, CENTRE_HEIGHT + (p[2] - CENTRE_HEIGHT) * 6)
    for p in outline
]
band("chamber wall", outline, far, WALL)

for index in range(RINGS):
    y = front + index * STEP
    rx, rz = SIZES[index]
    lip = 0.05
    band(f"lip {index}", ellipse(rx, rz, y), ellipse(rx, rz, y + lip), PLASTER)
    # Behind the lip the recess widens, which hides the strip.
    wide = (rx + 0.34, rz + 0.34)
    band(f"back of lip {index}", ellipse(rx, rz, y + lip), ellipse(*wide, y + lip), PLASTER)
    band(f"side {index}", ellipse(*wide, y + lip), ellipse(*wide, y + STEP), PLASTER)
    inner = SIZES[index + 1]
    band(f"panel {index}", ellipse(*wide, y + STEP), ellipse(*inner, y + STEP), PLASTER)
    strip_a = ellipse(wide[0] - 0.05, wide[1] - 0.05, y + lip + 0.07)
    strip_b = ellipse(wide[0] - 0.05, wide[1] - 0.05, y + lip + 0.25)
    n = len(strip_a)
    # Facing inwards and back, towards the panel.
    faces = [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    emitter(f"ring {index + 1}", strip_a + strip_b, faces, 2.6 + index * 0.55)

# The innermost opening ends in a softly lit disc, which belongs to the fifth light.
end = front + RINGS * STEP
disc = ellipse(SIZES[5][0] + 0.02, SIZES[5][1] + 0.02, end + 0.01)
emitter("heart", disc, [tuple(range(len(disc)))], 0.75)

# --- The hall
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
bpy.context.object.data.materials.append(floor_material())
for name, location, rotation in (
    ("left", (-7.4, 0, 0), (0, math.pi / 2, 0)),
    ("right", (7.4, 0, 0), (0, math.pi / 2, 0)),
    ("ceiling", (0, 0, 6.6), (0, 0, 0)),
):
    bpy.ops.mesh.primitive_plane_add(size=60, location=location, rotation=rotation)
    bpy.context.object.name = name
    bpy.context.object.data.materials.append(WALL)


# --- The chairs: a cantilever of one bent steel tube, with a moulded seat and back.
def tube(name, points, radius, used, parent):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 6
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for target, point in zip(spline.points, points):
        target.co = (*point, 1)
    made = bpy.data.objects.new(name, curve)
    curve.materials.append(used)
    made.parent = parent
    scene.collection.objects.link(made)


def rounded(corners, radius, steps=10):
    """A path through the corners with every inner corner rounded off."""
    path = [Vector(corners[0])]
    for before, here, after in zip(corners, corners[1:], corners[2:]):
        before, here, after = Vector(before), Vector(here), Vector(after)
        size = min(radius, (before - here).length / 2, (after - here).length / 2)
        a = here + (before - here).normalized() * size
        b = here + (after - here).normalized() * size
        for i in range(steps + 1):
            t = i / steps
            path.append(a.lerp(here, t).lerp(here.lerp(b, t), t))
    path.append(Vector(corners[-1]))
    return path


def pad(name, profile, half_width, thickness, dish, parent):
    """A thin moulded sheet that follows a profile and is slightly hollow across."""
    across = 16
    points, faces = [], []
    for y, z in profile:
        for j in range(across + 1):
            u = 2 * j / across - 1
            narrowing = 1 - 0.05 * abs(u) ** 6
            points.append((u * half_width * narrowing, y, z + dish * (u * u - 0.4)))
    row = across + 1
    for i in range(len(profile) - 1):
        for j in range(across):
            a = i * row + j
            faces.append((a, a + 1, a + row + 1, a + row))
    made = mesh(name, points, faces, LACQUER)
    made.parent = parent
    solid = made.modifiers.new("solid", "SOLIDIFY")
    solid.thickness = thickness
    solid.offset = 0
    bevel = made.modifiers.new("bevel", "BEVEL")
    bevel.width = thickness * 0.45
    bevel.segments = 4


def chair(name, location, turn):
    parent = bpy.data.objects.new(name, None)
    scene.collection.objects.link(parent)
    half = 0.25
    # Faces -y. One continuous tube: up the back, along the seat, down the front, along the floor.
    side = [(0.30, 0.95), (0.23, 0.47), (-0.24, 0.50), (-0.25, 0.02), (0.30, 0.02)]
    left = [(-half, y, z) for y, z in side]
    right = [(half, y, z) for y, z in reversed(side)]
    tube(f"{name} frame", rounded(left + right, 0.11), 0.0125, STEEL, parent)
    seat = [(0.21 - 0.46 * t, 0.485 + 0.03 * t + 0.045 * (2 * t - 1) ** 2 * (1 if t < 0.5 else -0.5)) for t in (i / 14 for i in range(15))]
    pad(f"{name} seat", seat, half + 0.005, 0.03, 0.015, parent)
    back = [(0.247 + 0.055 * t + 0.02 * math.sin(math.pi * t), 0.62 + 0.36 * t) for t in (i / 14 for i in range(15))]
    pad(f"{name} back", back, half + 0.005, 0.026, 0.0, parent)
    parent.location = location
    parent.rotation_euler = (0, 0, turn)


CHAIR_Y = -1.6
chair("candidate", (-1.12, CHAIR_Y, 0), math.radians(90 - 14))
chair("interviewer", (1.12, CHAIR_Y, 0), math.radians(-90 + 14))

# A small table with a glass of water, because somebody expects you.
bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.23, depth=0.018, location=(0, CHAIR_Y + 0.25, 0.46))
bpy.context.object.data.materials.append(LACQUER)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.011, depth=0.45, location=(0, CHAIR_Y + 0.25, 0.23))
bpy.context.object.data.materials.append(STEEL)
bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.15, depth=0.012, location=(0, CHAIR_Y + 0.25, 0.006))
bpy.context.object.data.materials.append(STEEL)
bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.034, depth=0.115, location=(0.06, CHAIR_Y + 0.2, 0.527))
bpy.context.object.data.materials.append(GLASS)
bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))

# A faint light from above and in front, so that the chairs keep some shape. The sixth light.
key = bpy.data.lights.new("key", "AREA")
key.shape = "DISK"
key.size = 2.6
key.energy = 130
key_object = bpy.data.objects.new("key", key)
key_object.location = (-1.5, -5.8, 5.6)
key_object.rotation_euler = (Vector((0, -1.4, 0.4)) - key_object.location).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(key_object)

# --- Camera and renderer
position, target, lens, ratio, shift = VIEWS[VIEW]
camera = bpy.data.cameras.new("camera")
camera.lens = lens
camera.shift_x = shift
camera.sensor_fit = "HORIZONTAL" if ratio < 1 else "VERTICAL"
camera_object = bpy.data.objects.new("camera", camera)
camera_object.location = position
camera_object.rotation_euler = (Vector(target) - Vector(position)).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(camera_object)
scene.camera = camera_object

scene.render.engine = "CYCLES"
preferences = bpy.context.preferences.addons["cycles"].preferences
preferences.compute_device_type = "OPTIX"
preferences.get_devices()
for device in preferences.devices:
    device.use = device.type == "OPTIX"
scene.cycles.device = "GPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.max_bounces = 14
scene.cycles.diffuse_bounces = 8
scene.cycles.sample_clamp_indirect = 8
scene.render.resolution_x = WIDTH
scene.render.resolution_y = round(WIDTH * ratio)
scene.world = bpy.data.worlds.new("world")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0
scene.render.image_settings.file_format = "OPEN_EXR"
scene.render.image_settings.color_depth = "16"
OUT.mkdir(parents=True, exist_ok=True)


def render(name):
    """Render, and save the brightness of every pixel as an array, top row first."""
    path = OUT / f"{name}.exr"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path))
    pixels = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(pixels)
    np.save(OUT / f"{name}.npy", pixels.reshape(image.size[1], image.size[0], -1)[::-1, :, 0])
    path.unlink()


# One light at a time. The materials are grey, so one number per pixel is the whole picture.
groups = [[light for light in lights if light.name == f"ring {i + 1}"] for i in range(RINGS)]
groups[-1] += [light for light in lights if light.name == "heart"]
strengths = {
    light: light.data.materials[0].node_tree.nodes["Emission"].inputs["Strength"] for light in lights
}
full = {light: strength.default_value for light, strength in strengths.items()}
for number, group in enumerate([*groups, [key_object]], start=1):
    key_object.hide_render = key_object not in group
    for light, strength in strengths.items():
        strength.default_value = full[light] if light in group else 0.0
    render(f"{VIEW}-{number}")

# The distance of every pixel, for a slight change of perspective as the pointer moves: 0 at 5 metres
# from the camera, 1 at 16. Everything gets a material that glows as brightly as it is far away.
far_away = bpy.data.materials.new("distance")
far_away.use_nodes = True
nodes, links = far_away.node_tree.nodes, far_away.node_tree.links
nodes.clear()
camera_data = nodes.new("ShaderNodeCameraData")
scale = nodes.new("ShaderNodeMapRange")
scale.inputs["From Min"].default_value = 5
scale.inputs["From Max"].default_value = 16
glow = nodes.new("ShaderNodeEmission")
links.new(camera_data.outputs["View Z Depth"], scale.inputs["Value"])
links.new(scale.outputs["Result"], glow.inputs["Strength"])
links.new(glow.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
scene.view_layers[0].material_override = far_away
key_object.hide_render = True
scene.cycles.samples = 16
render(f"{VIEW}-depth")
