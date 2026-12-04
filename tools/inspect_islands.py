"""Identify the rigid mesh islands inside the artist's two skinned meshes."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import bpy


def parts(obj):
    parent = list(range(len(obj.data.vertices)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def link(a, b):
        parent[root(b)] = root(a)

    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    welded = {}
    for i, point in enumerate(points):
        key = tuple(round(value, 5) for value in point)
        link(i, welded.setdefault(key, i))
    for edge in obj.data.edges:
        link(*edge.vertices)
    groups = defaultdict(list)
    for polygon in obj.data.polygons:
        groups[root(polygon.vertices[0])].append(polygon)
    output = []
    for faces in sorted(groups.values(), key=lambda group: group[0].index):
        vertices = sorted({i for face in faces for i in face.vertices})
        xyz = [points[i] for i in vertices]
        bounds = [[round(op(point[axis] for point in xyz), 5) for axis in range(3)]
                  for op in (min, max)]
        bones = Counter()
        for index in vertices:
            weights = obj.data.vertices[index].groups
            if weights:
                bones[obj.vertex_groups[max(weights, key=lambda group: group.weight).group].name] += 1
        materials = Counter(obj.material_slots[face.material_index].name for face in faces)
        output.append({'first_face': faces[0].index, 'faces': [face.index for face in faces],
                       'bounds': bounds, 'weights': dict(bones), 'materials': dict(materials)})
    return output


if __name__ == '__main__':
    source, output = map(Path, sys.argv[sys.argv.index('--') + 1:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(source))
    result = {obj.name: parts(obj) for obj in bpy.data.objects if obj.type == 'MESH'}
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')
