"""Runs *inside* Blender (headless):

    blender -b -P blender_scene.py -- scene.json out_dir [--still] [--frames N] [--start A --end B]
                                      [--resolution R] [--samples S] [--gpu]

Builds a ball-and-stick scene from the JSON written by `render/scene.py`, frames it, and renders a
still and/or a range of turntable frames with Cycles. Frame ranges let the worker render in batches
and checkpoint between them (a Spot reclaim loses one batch, not the whole turntable)."""

import argparse
import json
import math
import sys

import bpy  # noqa: E402  (available only inside Blender)
from mathutils import Vector  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("scene")
    p.add_argument("out_dir")
    p.add_argument("--still", action="store_true")
    p.add_argument("--frames", type=int, default=120)
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int, default=0)
    p.add_argument("--resolution", type=int, default=1080)
    p.add_argument("--samples", type=int, default=128)
    p.add_argument("--gpu", action="store_true")
    return p.parse_args(argv)


def material(name, rgb, rough=0.35, metallic=0.0, alpha=1.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
    return m


def cylinder_between(a, b, radius, mat, parent):
    va, vb = Vector(a), Vector(b)
    d = vb - va
    length = d.length
    if length < 1e-6:
        return
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=radius, depth=length, location=(va + vb) / 2)
    o = bpy.context.active_object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = d.to_track_quat("Z", "Y")
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    o.parent = parent


def build(scene):
    root = bpy.data.objects.new("molecule", None)
    bpy.context.collection.objects.link(root)
    atoms, ball = scene["atoms"], 0.32
    for i, a in enumerate(atoms):
        r = ball * a["radius"] if a["group"] == "ligand" else a["radius"]
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=r, location=a["xyz"])
        o = bpy.context.active_object
        o.data.materials.append(material(f"{a['element']}_{a['group']}", a["color"], alpha=1.0))
        bpy.ops.object.shade_smooth()
        o.parent = root
    stick = material("bond", (0.55, 0.55, 0.58), rough=0.5)
    for i, j, order in scene["bonds"]:
        if atoms[i]["group"] != "ligand":
            continue
        n = 1 if order in (1, 3) else order
        offs = [0.0] if n == 1 else ([-0.12, 0.12] if n == 2 else [-0.2, 0.0, 0.2])
        for off in offs:
            a = [atoms[i]["xyz"][k] + (off if k == 0 else 0) for k in range(3)]
            b = [atoms[j]["xyz"][k] + (off if k == 0 else 0) for k in range(3)]
            cylinder_between(a, b, 0.09 if n > 1 else 0.12, stick, root)
    return root


def setup_world_and_light(radius):
    w = bpy.data.worlds.new("w")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.04, 0.045, 0.06, 1)
    bg.inputs["Strength"].default_value = 0.6
    for name, loc, energy in (("key", (1.0, -1.2, 1.4), 900), ("fill", (-1.4, -0.6, 0.6), 350), ("rim", (0.2, 1.6, 0.9), 600)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy * (radius / 4.0) ** 2
        ld.size = radius
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc) * radius * 2
        bpy.context.collection.objects.link(lo)
        c = lo.constraints.new("TRACK_TO")
        c.target = bpy.data.objects["molecule_center"]
        c.track_axis, c.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"


def configure_render(args):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    # Blender is used both on GPU-backed AWS Batch hosts and CPU-only Docker laptops.
    # Discover devices even in CPU mode; otherwise Cycles can have no active device.
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.get_devices()
    sc.cycles.device = "CPU"
    for device in prefs.devices:
        device.use = device.type == "CPU"
    sc.cycles.samples = args.samples
    denoisers = {item.identifier for item in sc.cycles.bl_rna.properties["denoiser"].enum_items}
    sc.cycles.use_denoising = bool(denoisers)
    sc.render.resolution_x = sc.render.resolution_y = args.resolution
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    if args.gpu:
        for kind in ("OPTIX", "CUDA", "HIP", "METAL"):
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
                gpu_devices = [d for d in prefs.devices if d.type != "CPU"]
                if gpu_devices:
                    for d in prefs.devices:
                        d.use = d.type != "CPU"
                    sc.cycles.device = "GPU"
                    break
            except Exception:  # noqa: BLE001
                continue


def main():
    args = parse_args()
    scene = json.load(open(args.scene))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cx, cy, cz = scene["center"]
    center = bpy.data.objects.new("molecule_center", None)
    bpy.context.collection.objects.link(center)
    center.location = (cx, cy, cz)
    root = build(scene)
    root.parent = center
    for o in root.children:
        o.location = Vector(o.location) - Vector((cx, cy, cz))
    center.location = (0, 0, 0)
    radius = scene["radius"]
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 70
    cam = bpy.data.objects.new("cam", cam_d)
    bpy.context.collection.objects.link(cam)
    cam.location = (0, -radius * 3.1, radius * 0.5)
    t = cam.constraints.new("TRACK_TO")
    t.target, t.track_axis, t.up_axis = center, "TRACK_NEGATIVE_Z", "UP_Y"
    bpy.context.scene.camera = cam
    setup_world_and_light(radius)
    configure_render(args)
    out = args.out_dir.rstrip("/")
    if args.still:
        center.rotation_euler = (math.radians(12), 0, math.radians(25))
        bpy.context.scene.render.filepath = f"{out}/still.png"
        bpy.ops.render.render(write_still=True)
    end = args.end or args.frames
    if not args.still:
        for f in range(args.start, end + 1):
            center.rotation_euler = (math.radians(12), 0, 2 * math.pi * (f - 1) / args.frames)  # a full revolution over `frames`
            bpy.context.scene.render.filepath = f"{out}/frame_{f:04d}.png"
            bpy.ops.render.render(write_still=True)
            print(f"RENDERED {f}", flush=True)


main()
