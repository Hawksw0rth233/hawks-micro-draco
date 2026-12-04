"""Separate the base asset while retaining the original UVs and normals."""

import json
import sys
from collections import defaultdict
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_islands import parts


# Island indices are tied to the original Micro_Draco_Base.fbx revision.
STATIC_PARTS = {
    'pistol_grip': {21402, 21480},
    'handguard': {28742},
    'gas_assembly': {24744, 25004, 25230, 25264, 25281, 25298, 25315, 25538, 27856, 27980},
    'dust_cover': {32298, 35576, 35812},
    'muzzle': {35940},
    'return_spring': {2690, 2830, 2970, 31898},
}
ANIMATED_PARTS = {
    'BOLT': 'bolt', 'TRIGGER': 'trigger', 'SAFETY': 'selector', 'MAG_RELEASE': 'magazine_release',
}
DISPLAY_NAMES = {
    'receiver': 'Receiver and barrel', 'bolt': 'Bolt carrier and charging handle',
    'magazine_release': 'Magazine release', 'trigger': 'Trigger', 'selector': 'Safety selector',
    'return_spring': 'Return spring', 'pistol_grip': 'Pistol grip', 'handguard': 'Wood handguard',
    'gas_assembly': 'Gas assembly and front sight', 'dust_cover': 'Dust cover and rear sight',
    'muzzle': 'Muzzle device', 'magazine': 'PMAG body', 'mag_follower': 'Magazine follower',
    'mag_rounds': 'Magazine display rounds',
}


def group_mesh(obj):
    mapping = {index: part for part, islands in STATIC_PARTS.items() for index in islands}
    assigned = defaultdict(set)
    seen = set()
    for island in parts(obj):
        bone = max(island['weights'], key=island['weights'].get)
        if bone.startswith('MAG') and bone != 'MAG_RELEASE':
            part = {'MAG': 'magazine', 'MAG_BULLETS': 'mag_rounds', 'MAG_FOLLOWER': 'mag_follower'}[bone]
        elif bone in ANIMATED_PARTS:
            part = ANIMATED_PARTS[bone]
        else:
            part = mapping.get(island['first_face'], 'receiver')
            seen.add(island['first_face'])
        assigned[part].update(island['faces'])
    assert sum(map(len, assigned.values())) == len(obj.data.polygons)
    if 'receiver' in assigned:
        assert set(mapping) <= seen
    return assigned


def source_frame(world):
    return Vector((world.x * 0.1, world.y * 0.1, world.z * 0.1))


def write_surface(obj, faces, part, pivot, materials, output):
    mesh = obj.data
    matrix = obj.matrix_world
    normal_matrix = matrix.to_3x3().inverted().transposed()
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active.data
    vertices, normals, uvs = [], [], []
    loops_by_key = {}
    blend_faces = []
    surface_indices = defaultdict(list)
    for tri in mesh.loop_triangles:
        if tri.polygon_index not in faces:
            continue
        material = obj.material_slots[tri.material_index].name
        face = []
        for loop_id in tri.loops:
            vertex = mesh.loops[loop_id].vertex_index
            point = source_frame(matrix @ mesh.vertices[vertex].co) - pivot
            norm = (normal_matrix @ mesh.corner_normals[loop_id].vector).normalized()
            texture = uv[loop_id].uv
            sig = (vertex, *norm, *texture)
            index = loops_by_key.get(sig)
            if index is None:
                index = len(vertices)
                loops_by_key[sig] = index
                vertices.append(tuple(point))
                normals.append(tuple(norm))
                uvs.append(tuple(texture))
            face.append(index)
        blend_faces.append((material, face))
        surface_indices[material].extend(face)

    name = DISPLAY_NAMES[part]
    surface = bpy.data.meshes.new(name)
    surface.from_pydata(vertices, [], [face for _, face in blend_faces])
    surface.update()
    mat_names = sorted(surface_indices)
    for material in mat_names:
        surface.materials.append(materials[material])
    new_uv = surface.uv_layers.new(name='UVMap')
    for polygon, (material, _) in zip(surface.polygons, blend_faces):
        polygon.material_index = mat_names.index(material)
        polygon.use_smooth = True
        for loop_id in polygon.loop_indices:
            new_uv.data[loop_id].uv = uvs[surface.loops[loop_id].vertex_index]
    surface.normals_split_custom_set_from_vertices(normals)
    clean = bpy.data.objects.new(name, surface)
    bpy.context.scene.collection.objects.link(clean)
    clean.location = pivot
    clean['part_id'] = part

    extent = [[min(point[i] for point in vertices), max(point[i] for point in vertices)] for i in range(3)]
    record = {
        'vertices': [coord for x, y, z in vertices for coord in (-x, y, z)],
        'normals': [coord for x, y, z in normals for coord in (-x, y, z)],
        'uvs': [coord for value in uvs for coord in value],
        'surfaces': [{'material': mat, 'indices': surface_indices[mat]} for mat in mat_names],
        'origin': [-pivot.x, pivot.y, pivot.z],
        'triangleCount': len(blend_faces),
    }
    (output / f'{part}.json').write_text(json.dumps(record, separators=(',', ':')), encoding='utf-8')
    return {'origin': record['origin'], 'triangles': len(blend_faces),
            'bounds': [[a[i] + pivot[i] for i in range(3)] for a in zip(*extent)]}


def load_material(name, files):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.diffuse_color = (0.1, 0.10, 0.10, 1)
    tree = material.node_tree
    bsdf = tree.nodes.get('Principled BSDF')
    for index, (kind, socket) in enumerate((('BaseColor', 'Base Color'), ('Metallic', 'Metallic'),
                                            ('Roughness', 'Roughness'), ('Normal_OpenGL', 'Normal'))):
        choices = [path for path in files if path.stem in (f'{name}_{kind}', f'{name}_{kind}_black')]
        path, = choices
        image = bpy.data.images.load(str(path), check_existing=True)
        if kind != 'BaseColor':
            image.colorspace_settings.name = 'Non-Color'
        texture = tree.nodes.new('ShaderNodeTexImage')
        texture.location = (-550, 320 - 285 * index)
        texture.image = image
        node = texture
        pin = 'Color'
        if kind == 'Normal_OpenGL':
            node = tree.nodes.new('ShaderNodeNormalMap')
            tree.links.new(texture.outputs['Color'], node.inputs['Color'])
            node.location = (-230, -405)
            pin = 'Normal'
        tree.links.new(node.outputs[pin], bsdf.inputs[socket])
    return material


def setup_view():
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.scene.unit_settings.length_unit = 'METERS'
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.region_3d.view_rotation = Quaternion((0.54, 0.47, -0.46, -0.52)).normalized()
                space.region_3d.view_location = Vector((0, -0.13, 0.014))
                space.region_3d.view_distance = 0.53
                space.clip_start = 0.001
                space.shading.type = 'MATERIAL'
                space.overlay.show_overlays = False


def main():
    fbx, texture_dir, output = map(Path, sys.argv[sys.argv.index('--') + 1:])
    output.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(fbx))
    source_objects = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    bones = next(obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE')
    files = list(texture_dir.rglob('*.png'))
    materials = {name: load_material(name, files) for name in ('micro_draco_lower', 'micro_draco_upper', 'ak_pmag_gen3')}
    rig = {part: source_frame(bones.matrix_world @ bones.data.bones[bone].head_local)
           for bone, part in (ANIMATED_PARTS | {'MAG': 'magazine', 'MAG_FOLLOWER': 'mag_follower',
                                                'MAG_BULLETS': 'mag_rounds'}).items()}
    sources = {obj.name for obj in bpy.context.scene.objects}
    manifest = {}
    for obj in source_objects:
        for part, faces in group_mesh(obj).items():
            assert part not in manifest
            manifest[part] = write_surface(obj, faces, part, rig.get(part, Vector()), materials, output)
    assert set(manifest) == set(DISPLAY_NAMES)
    for name in sources:
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    bpy.data.objects['Magazine display rounds'].hide_set(True)
    bpy.data.objects['Magazine display rounds'].hide_render = True
    bpy.ops.file.pack_all()
    setup_view()
    bpy.ops.wm.save_as_mainfile(filepath=str(output / 'Micro Draco - base model.blend'))
    (output / 'parts.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
