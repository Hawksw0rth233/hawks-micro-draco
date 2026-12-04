"""Report Draco object separation and bounds from an FBX or Blender source."""

import json
import sys
from pathlib import Path

import bpy


def summarize(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    vertices = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
    bounds = [[round(op(point[axis] for point in vertices), 6) for axis in range(3)]
              for op in (min, max)]
    return {
        'name': obj.name,
        'parent': obj.parent.name if obj.parent else None,
        'hidden': obj.hide_render or obj.hide_viewport,
        'origin': [round(value, 6) for value in obj.matrix_world.translation],
        'materials': [slot.name for slot in obj.material_slots],
        'triangles': len(mesh.loop_triangles),
        'uv_layers': [uv.name for uv in mesh.uv_layers],
        'material_faces': {slot.name: sum(p.material_index == i for p in mesh.polygons)
                           for i, slot in enumerate(obj.material_slots)},
        'vertex_groups': [group.name for group in obj.vertex_groups],
        'bounds': bounds,
    }


def main():
    source, output = map(Path, sys.argv[sys.argv.index('--') + 1:])
    if source.suffix.lower() == '.blend':
        bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=str(source))
    result = {
        'mesh_objects': [summarize(o) for o in bpy.data.objects if o.type == 'MESH' and o.data.vertices],
        'other_objects': [{'name': o.name, 'type': o.type} for o in bpy.data.objects if o.type != 'MESH'],
        'armatures': {obj.name: [{'name': bone.name,
                                  'parent': bone.parent.name if bone.parent else None,
                                  'head': [round(coord, 5) for coord in obj.matrix_world @ bone.head_local],
                                  'tail': [round(coord, 5) for coord in obj.matrix_world @ bone.tail_local]}
                                 for bone in obj.data.bones]
                      for obj in bpy.data.objects if obj.type == 'ARMATURE'},
        'images': [{'name': image.name, 'packed': bool(image.packed_file), 'size': list(image.size)}
                   for image in bpy.data.images],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
