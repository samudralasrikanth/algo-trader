"""Blender scenes with physical object actions timed to individual spoken sentences."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
root = Path(args[0])
plan = json.loads((root / "action-plan.json").read_text())
sentences = plan["sentences"]
mode = plan["scene"]
FPS = 20
end_time = plan["duration"]
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = 540
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.eevee.taa_render_samples = 12
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(root / "frames" / "frame_")
scene.frame_end = math.ceil(end_time * FPS)
scene.world.color = (.35, .35, .35)
scene.view_settings.view_transform = "AgX"
scene.render.film_transparent = False


def mat(name, color, rough=.5, metal=0):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    return material


wood = mat("Natural oak", (.43, .24, .10))
cream = mat("Warm ivory", (.82, .77, .65))
wall = mat("Sage walls", (.29, .39, .32))
dark = mat("Graphite", (.035, .045, .048), .35)
skin = mat("Warm skin", (.53, .29, .16), .6)
mint = mat("Ceramic green", (.20, .37, .28))
terracotta = mat("Terracotta", (.55, .23, .12))
blue = mat("Ceramic blue", (.17, .29, .36))
gold = mat("Brass", (.55, .36, .12), .28, .7)
paper = mat("Paper", (.91, .87, .75))
for material in (wood,):
    nodes, links = material.node_tree.nodes, material.node_tree.links
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .15
    bump.inputs["Distance"].default_value = .025
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], nodes.get("Principled BSDF").inputs["Normal"])


def cube(name, loc, size, material, bevel=.04, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    if bevel:
        modifier = obj.modifiers.new("Soft edges", "BEVEL")
        modifier.width = bevel
        modifier.segments = 3
        obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    if parent:
        obj.parent = parent
    return obj


def sphere(name, loc, size, material, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    obj.data.materials.append(material)
    for face in obj.data.polygons:
        face.use_smooth = True
    if parent:
        obj.parent = parent
    return obj


def empty(name, loc):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    return obj


def key(obj, second, location=None, rotation=None, scale=None):
    frame = max(1, round(second * FPS))
    if location is not None:
        obj.location = location
        obj.keyframe_insert("location", frame=frame)
    if rotation is not None:
        obj.rotation_euler = rotation
        obj.keyframe_insert("rotation_euler", frame=frame)
    if scale is not None:
        obj.scale = scale
        obj.keyframe_insert("scale", frame=frame)


def interval(index):
    line = sentences[min(index, len(sentences) - 1)]
    return line["start"] + .08, line["end"] - .04


def move(obj, index, target, portion=(0, 1), hand=True):
    begin, end = interval(index)
    duration = max(.3, end - begin)
    begin, end = begin + duration * portion[0], begin + duration * portion[1]
    current = tuple(obj.location)
    key(obj, begin, current)
    mid = tuple((a + b) / 2 for a, b in zip(current, target))
    key(obj, (begin + end) / 2, (mid[0], mid[1], max(current[2], target[2]) + .22))
    key(obj, end, target)
    if hand:
        # The hand grips the object's right side, travels with it, then withdraws.
        offset = (.19, -.03, .12)
        shifted = lambda point: tuple(a + b for a, b in zip(point, offset))
        key(right_hand, max(0, begin - .12), (current[0] + 1.5, current[1] - .2, current[2] + .3))
        key(right_hand, begin, shifted(current))
        key(right_hand, (begin + end) / 2, shifted((mid[0], mid[1], max(current[2], target[2]) + .22)))
        key(right_hand, end, shifted(target))
        key(right_hand, end + .12, (target[0] + 1.6, target[1] - .3, target[2] + .3))


cube("Floor", (0, 0, -.09), (14, 14, .16), wood)
cube("Back wall", (0, 2.1, 2.4), (12, .15, 5), wall)
for x in range(-4, 5):
    cube("Wall panel", (x * .6, 2, 1.8), (.015, .015, 3.4), cream, 0)

# Anatomical palm, finger segments, nails, thumb and cropped forearm.
right_hand = empty("Animated right hand", (4, -2, 2))
cube("Palm", (.06, -.01, .04), (.18, .17, .09), skin, .045, right_hand)
sphere("Wrist", (.19, -.01, .06), (.08, .085, .065), skin, right_hand)
cube("Forearm", (.45, -.01, .065), (.5, .14, .12), skin, .055, right_hand)
cube("Sleeve extending out of shot", (1.9, -.01, .075), (2.5, .22, .20), blue, .06, right_hand)
for index in range(4):
    y = (index - 1.5) * .041
    length = [.12, .16, .15, .115][index]
    for segment in range(3):
        sphere("Finger segment", (-.055 - segment * length / 3, y, .025 - segment * .018),
               (length / 4, .021, .027), skin, right_hand)
    sphere("Fingernail", (-.055 - 2 * length / 3, y, .01), (.023, .014, .005), cream, right_hand)
thumb = sphere("Thumb", (.01, -.12, 0), (.07, .032, .035), skin, right_hand)
thumb.rotation_euler.z = .65
key(right_hand, 0, (4, -2, 2))


def jar(name, loc, material, height=.35):
    root_obj = empty(name, loc)
    cube("Container", (0, 0, height / 2), (.30, .27, height), material, .035, root_obj)
    cube("Oak lid", (0, 0, height + .025), (.32, .29, .05), wood, .02, root_obj)
    cube("Label", (0, -.139, height * .55), (.14, .009, .08), paper, .008, root_obj)
    return root_obj


def measure(index, z=1):
    tape = cube("Measuring tape", (-1.1, -.55, z), (.01, .055, .025), gold, .005)
    begin, end = interval(index)
    key(tape, 0, scale=(.001, 1, 1))
    key(tape, begin, scale=(.001, 1, 1))
    key(tape, end - .2, location=(0, -.55, z), scale=(200, 1, 1))
    for tick in range(21):
        mark = cube("Tape marking", (-1 + tick * .1, -.552, z + .018), (.008, .035, .006), dark, 0)
        key(mark, 0, scale=(0, 0, 0))
        key(mark, begin + tick / 21 * (end - begin), scale=(0, 0, 0))
        key(mark, begin + tick / 21 * (end - begin) + .05, scale=(1, 1, 1))
    case = cube("Tape measure housing", (1.1, -.55, z + .06), (.19, .12, .14), terracotta)
    key(case, 0, scale=(0, 0, 0))
    key(case, begin, scale=(1, 1, 1))


if mode == "cabinet":
    cube("Kitchen counter", (0, -.15, .87), (3.7, 1.6, .16), cream)
    cube("Base cabinet", (0, .22, .4), (3.5, 1, .8), mint)
    cube("Cabinet back", (0, .85, 1.95), (2.5, .10, 1.85), wood)
    for x in (-1.25, 1.25):
        cube("Cabinet side", (x, .5, 1.95), (.10, .8, 1.85), cream)
    for z in (1.08, 1.82, 2.85):
        cube("Cabinet shelf", (0, .5, z), (2.5, .8, .08), cream)
    containers = [jar(f"Container {i + 1}", (x, y, z), material, h) for i, (x, y, z, material, h) in enumerate([
        (-.8, .3, 1.12, cream, .38), (-.35, .23, 1.12, blue, .5), (.14, .21, 1.12, mint, .42),
        (.67, .37, 1.12, terracotta, .5), (-.65, .42, 1.86, mint, .55), (.26, .4, 1.86, cream, .44)])]
    # Empty the lower shelf during sentence two, then group on the counter.
    for index, obj in enumerate(containers[:4]):
        move(obj, 1, (-1.05 + index * .62, -.65, .95), (index / 4, (index + 1) / 4))
    for index, obj in enumerate(containers[:4]):
        move(obj, 2, (-1 + (index % 2) * .4 + (index // 2) * 1.25, -.5, .95), (index / 4, (index + 1) / 4))
    riser = empty("Shelf riser", (-.9, .2, 1.12))
    cube("Riser platform", (0, 0, .18), (.45, .45, .035), wood, .01, riser)
    for x in (-.18, .18):
        cube("Riser support", (x, 0, .08), (.035, .4, .18), dark, .008, riser)
    key(riser, 0, scale=(0, 0, 0))
    start, end = interval(3)
    key(riser, start, scale=(0, 0, 0))
    key(riser, start + .35, scale=(1, 1, 1))
    for index, obj in enumerate(containers[:4]):
        move(obj, 3, (-.9 + index * .57, .19, 1.32 if index == 0 else 1.12), (index / 4, (index + 1) / 4))
    measure(4, 1.15)
    target = (0, .15, 1.65)
elif mode in ("desk", "cables"):
    cube("Desk top", (0, 0, 1.05), (3.1, 1.65, .12), wood)
    for x in (-1.3, 1.3):
        cube("Desk leg", (x, .15, .5), (.11, 1.2, 1), dark)
    laptop = empty("Laptop", (-.35, -.12, 1.12))
    cube("Laptop base", (0, 0, 0), (.95, .65, .04), dark, .02, laptop)
    cube("Laptop screen", (0, .28, .33), (.95, .045, .65), dark, .03, laptop)
    cube("Screen glow", (0, .251, .33), (.86, .008, .53), blue, .008, laptop)
    for i in range(5):
        cube("Keyboard row", (0, -.15 + i * .06, .024), (.68, .018, .005), cream, .002, laptop)
    mug = jar("Pencil cup", (.15, -.52, 1.12), terracotta, .27)
    notes = cube("Notes", (.78, -.4, 1.13), (.42, .34, .05), paper)
    book = cube("Book", (-1, -.35, 1.15), (.4, .5, .08), mint)
    charger = cube("Charger", (.45, .05, 1.16), (.2, .18, .1), cream)
    stand = empty("Monitor stand", (0, .1, .8))
    cube("Stand top", (0, 0, .1), (1.3, .75, .07), cream, .02, stand)
    for x in (-.5, .5):
        cube("Stand leg", (x, 0, -.01), (.06, .6, .23), cream, .015, stand)
    key(stand, 0, scale=(0, 0, 0))
    if mode == "desk":
        for i, obj in enumerate((book, notes, mug, charger)):
            move(obj, 1, (2.4 + i * .2, -.3, 1.13), (i / 4, (i + 1) / 4))
        move(laptop, 2, (-.15, .12, 1.12), (0, .5))
        move(mug, 2, (.99, .35, 1.12), (.5, 1))
        begin, end = interval(3)
        key(stand, begin, location=(0, .1, .80), scale=(.001, .001, .001))
        key(stand, end, location=(0, .1, 1.23), scale=(1, 1, 1))
        key(laptop, begin, location=(-.15, .12, 1.12))
        key(laptop, end, location=(-.15, .12, 1.39))
        cable_index, measure_index = 4, 5
    else:
        cable_index, measure_index = 2, 3
        move(charger, 1, (.6, -.25, 1.16))
    for j in range(3):
        # A deforming 3D cable is routed from the desktop to its back edge.
        points = [(i / 15 * 2.3 - 1.1, -.55 + .12 * math.sin(i * .7 + j), 1.125 + j * .014) for i in range(16)]
        curve = bpy.data.curves.new("Flexible charging cable", "CURVE")
        curve.dimensions = "3D"; curve.bevel_depth = .012; curve.bevel_resolution = 2
        spline = curve.splines.new("POLY"); spline.points.add(len(points) - 1)
        obj = bpy.data.objects.new("Cable", curve); bpy.context.collection.objects.link(obj); obj.data.materials.append(dark)
        begin, end = interval(cable_index)
        for i, point in enumerate(spline.points):
            point.co = (*points[i], 1); point.keyframe_insert("co", frame=max(1, round(begin * FPS)))
            point.co = (points[i][0], .62 + .02 * j, 1.125 + j * .014, 1)
            point.keyframe_insert("co", frame=round(end * FPS))
    measure(measure_index, 1.16)
    target = (0, 0, 1.12)
elif mode == "lighting":
    cube("Bed frame", (0, .25, .38), (1.9, 2.6, .45), wood)
    cube("Mattress", (0, .1, .67), (1.85, 2.5, .24), cream, .12)
    cube("Blanket", (0, -.35, .83), (1.87, 1.6, .1), mint, .08)
    cube("Pillow", (0, 1, .88), (1.25, .5, .17), paper, .12)
    for x, index in ((-1.35, 1), (1.45, 2)):
        cube("Nightstand", (x, .85, .5), (.55, .55, .8), wood)
        cube("Lamp stem", (x, .85, 1.12), (.035, .035, .45), gold)
        shade = cube("Lampshade", (x, .85, 1.4), (.4, .4, .32), cream, .1)
        light = bpy.data.lights.new("Animated bedside lamp", "POINT")
        obj = bpy.data.objects.new("Animated bedside lamp", light); bpy.context.collection.objects.link(obj)
        obj.location = (x, .75, 1.4); light.color = (1, .64, .29)
        begin, end = interval(index)
        light.energy = 0; light.keyframe_insert("energy", frame=1); light.keyframe_insert("energy", frame=round(begin * FPS))
        light.energy = 70; light.keyframe_insert("energy", frame=round(end * FPS))
    target = (0, .3, 1)
elif mode == "bedside":
    cube("Bed", (-.6, .3, .5), (1.6, 2.3, .65), cream, .13)
    cube("Blanket", (-.6, -.05, .86), (1.62, 1.6, .1), mint)
    measure(1, .9)
    table = cube("Narrow side table", (2.6, .5, .6), (.45, .7, .9), wood)
    move(table, 2, (.65, .5, .6))
    phone = cube("Charging phone", (2.6, .5, 1.13), (.2, .35, .035), dark)
    move(phone, 3, (.65, .5, 1.07))
    target = (0, .25, 1)
elif mode in ("bathroom", "reset"):
    cube("Counter", (0, .1, 1), (3, 1.2, .12), cream)
    cube("Base", (0, .3, .5), (2.9, .8, 1), mint)
    basket = cube("Storage basket", (2.8, .15, 1.24), (.8, .6, .4), wood)
    for j in range(6):
        obj = jar("Toiletry" if mode == "bathroom" else "Cleaning supply", (-1 + j * .38, -.15, 1.07), [cream, mint, blue][j % 3], .3 + (j % 2) * .1)
        move(obj, 1 if mode == "bathroom" else 2, (-.9 + (j % 3) * .38, .1 + (j // 3) * .32, 1.07), (j / 6, (j + 1) / 6))
    move(basket, 2 if mode == "bathroom" else 3, (.8, .08, 1.27))
    if mode == "reset":
        cloth = cube("Cleaning cloth", (-1.1, -.23, 1.09), (.4, .3, .025), blue, .015)
        begin, end = interval(2)
        for k in range(7):
            key(cloth, begin + k / 6 * (end - begin), ((-.9 if k % 2 == 0 else .8), -.25 + .08 * k, 1.09))
    target = (0, .15, 1.25)
else:
    raise ValueError("Choose a supported action scene or upload matching footage")

# Original room dressing and warm, soft studio lighting.
plant_position = (-1.65, .6, .95) if mode == "cabinet" else (-1.25, .55, 1.12) if mode in ("desk", "cables") else (-1.2, .45, 1.07) if mode in ("bathroom", "reset") else (-1.8, .8, 0)
pot = jar("Plant pot", plant_position, terracotta, .26)
for index in range(7):
    leaf = sphere("Plant leaf", (plant_position[0] + .15 * math.sin(index), plant_position[1] + .12 * math.cos(index), plant_position[2] + .4 + .09 * (index % 3)),
                  (.16, .05, .06), mint)
    leaf.rotation_euler = (.4 * index, .3 * index, index)
for loc, energy, size in (((-3, -4, 6), 650, 5), ((4, -1, 4), 350, 4), ((0, 3, 5), 500, 3)):
    data = bpy.data.lights.new("Softbox", "AREA"); data.energy = energy; data.shape = "DISK"; data.size = size
    obj = bpy.data.objects.new("Softbox", data); bpy.context.collection.objects.link(obj); obj.location = loc
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
camera_data = bpy.data.cameras.new("Camera")
camera = bpy.data.objects.new("Camera", camera_data); bpy.context.collection.objects.link(camera)
camera.location = (3.5, -6.8, 4.4)
camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera_data.type = "ORTHO"; camera_data.ortho_scale = 5.8 if mode == "cabinet" else 5.3
scene.camera = camera
key(camera, 0, tuple(camera.location))
key(camera, end_time, tuple(camera.location + Vector((-.18, .15, -.05))))
(root / "frames").mkdir(exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(root / "scene.blend"))
if "--preview" in args:
    scene.frame_set(round(end_time * FPS * .5))
    scene.render.filepath = str(root / "action-preview.png")
    bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
