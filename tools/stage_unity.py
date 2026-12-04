"""Stage the Draco's weapon and separately mountable meshes for Unity."""

import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
import UnityPy

from draco_layout import ATTACHMENTS, GOLD_ATTACHMENTS, GOLD_FINISHES, gold_attachment_material


STATIC = ('receiver', 'return_spring', 'gas_assembly')
MOVING = ('bolt', 'trigger', 'selector', 'magazine_release')
FINISH = {'return_spring': 'bolt', 'trigger': 'receiver',
          'selector': 'receiver', 'magazine_release': 'receiver'}


def read_geometry(model, part):
    data = json.loads((model / f'{part}.json').read_text(encoding='utf-8'))
    finish = FINISH.get(part, part)
    if part in ATTACHMENTS:
        vertices = np.asarray(data['vertices']).reshape(-1, 3)
        vertices -= ATTACHMENTS[part][2]
        if part == 'pistol_grip':
            # The stock AKS-74U grip bone is tilted 0.3 degrees around its X axis.
            align = Rotation.from_euler('x', -.3, degrees=True)
            vertices = align.apply(vertices)
            data['normals'] = align.apply(np.asarray(data['normals']).reshape(-1, 3)).ravel().tolist()
        data['vertices'] = vertices.ravel().tolist()
    for entry in data['surfaces']:
        # Export reflected X when converting from the Blender basis.
        # Reverse each mirrored triangle here, while keeping its transformed vertex normals.
        tris = np.asarray(entry['indices']).reshape(-1, 3)
        entry['indices'] = tris[:, [0, 2, 1]].ravel().tolist()
        entry['material'] = f"{finish}__{entry['material']}"
    return data


def merge_body(parts):
    combined = {'vertices': [], 'normals': [], 'uvs': [], 'surfaces': []}
    for mesh in parts:
        start = len(combined['vertices']) // 3
        for key in ('vertices', 'normals', 'uvs'):
            combined[key].extend(mesh[key])
        for surface in mesh['surfaces']:
            combined['surfaces'].append({'material': surface['material'],
                                         'indices': [start + index for index in surface['indices']]})
    return combined


def channel(values):
    return np.rint(255 * np.clip(values, 0, 1)).astype(np.uint8)


def stage_gold_maps(assets, atlas, color, metal, smooth, normal):
    # Luminance preserves engraving and recesses, with the light panels supplying the gold reflections.
    luminance = color @ np.array([.2126, .7152, .0722])
    detail = .49 + .95 * np.sqrt(luminance)
    gold = detail[..., None] * np.array([.43, .34, .20])
    gold_diffuse = np.dstack((gold, (209 + 38 * metal) / 255))
    Image.fromarray(channel(gold_diffuse)).save(assets / f'{atlas}_GoldBaseColor.png')
    if smooth is not None and normal is not None:
        gold_specular = .87 + .12 * smooth
        polished_normal = normal * .52 + np.array([.5, .5, 1]) * .48
        Image.fromarray(channel(gold_specular)).convert('RGB').save(assets / f'{atlas}_GoldSpecular.png')
        Image.fromarray(channel(polished_normal)).save(assets / f'{atlas}_GoldNormal.png')


def stage_textures(source, assets):
    def read(path, kind):
        image = cv2.imdecode(np.fromfile(path / kind, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if image is None or image.dtype != np.uint16:
            raise ValueError(f'Expected a 16-bit Draco source map: {kind}')
        return cv2.resize(image, (2048, 2048), interpolation=cv2.INTER_AREA) / 65535.0

    for atlas in ('micro_draco_lower', 'micro_draco_upper'):
        parent, = [p.parent for p in source.rglob(f'{atlas}_BaseColor.png')]
        color = read(parent, f'{atlas}_BaseColor.png')[:, :, ::-1]
        metal = read(parent, f'{atlas}_Metallic.png')
        smooth = 1 - read(parent, f'{atlas}_Roughness.png')
        normal = read(parent, f'{atlas}_Normal_OpenGL.png')[:, :, ::-1]
        # EFT's diffuse alpha is a reflection mask. Its separate specular map is sRGB.
        diffuse = np.dstack((color, (32 + 44 * metal) / 255))
        Image.fromarray(channel(diffuse)).save(assets / f'{atlas}_BaseColor.png')
        Image.fromarray(channel(smooth)).convert('RGB').save(assets / f'{atlas}_Specular.png')
        Image.fromarray(channel(normal)).save(assets / f'{atlas}_Normal.png')

        stage_gold_maps(assets, atlas, color, metal, smooth, normal)


def stage_gold_attachments(stock_root, assets):
    materials = []
    for part, relative in GOLD_ATTACHMENTS.items():
        environment = UnityPy.load(str(stock_root / 'assets/content' / relative))
        for obj in environment.objects:
            if obj.type.name != 'Material':
                continue
            data = obj.read_typetree()
            lod = data['m_Name'].rsplit('_', 1)[-1].lower()
            assert lod in ('lod0', 'lod1'), data['m_Name']
            textures = {name: entry['m_Texture'] for name, entry in data['m_SavedProperties']['m_TexEnvs']
                        if entry['m_Texture']['m_PathID']}

            def read(name, mode):
                ref = textures[name]
                assert ref['m_FileID'] == 0
                return np.asarray(obj.assets_file.objects[ref['m_PathID']].read().image.convert(mode)) / 255

            color = read('_MainTex', 'RGB')
            metal = np.ones(color.shape[:2])
            normal = smooth = None
            if lod == 'lod0':
                smooth = read('_SpecMap', 'RGB').mean(axis=2)
                packed = read('_BumpMap', 'RGBA')
                x, y = packed[..., 3], packed[..., 1]
                z = np.sqrt(np.maximum(0, 1 - (2*x - 1)**2 - (2*y - 1)**2))
                normal = np.dstack((x, y, .5 + .5*z))
            stage_gold_maps(assets, f'{part}_{lod}', color, metal, smooth, normal)
            materials.append(gold_attachment_material(part, lod))
    (assets / 'gold-attachment-materials.txt').write_text('\n'.join(materials), encoding='utf-8')


def stage_gold_reflection(assets):
    # Equirectangular environment with discrete light panels and dark gaps between them.
    u = np.arange(1024) / 1024
    elevation = .5 - np.arange(512)[:, None] / 512
    ceiling = np.clip((elevation - .04) / .42, 0, 1)
    frame = np.broadcast_to(.11 + .16 * ceiling, (512, 1024)).copy()

    for azimuth, height, width, half_height, strength in (
        (.02, -.19, .16, .06, .54),
        (.13, .13, .105, .034, .91),
        (.41, .02, .033, .215, .86),
        (.50, -.20, .13, .061, .47),
        (.62, .22, .088, .026, .99),
        (.85, -.06, .024, .202, .79),
        (.96, .32, .048, .027, .69),
    ):
        distance = np.abs((u - azimuth + .5) % 1 - .5)
        horizontal = np.clip((width - distance) / .008, 0, 1)
        vertical = np.clip((half_height - np.abs(elevation - height)) / .01, 0, 1)
        frame = np.maximum(frame, strength * horizontal * vertical)
    Image.fromarray(np.rint(255 * frame).astype(np.uint8)).convert('RGB').save(assets / 'DracoGoldReflection.png')


def stage(main, input_folder, stock_root):
    project = main / 'work/Unity'
    assets = project / 'Assets/Input'
    assets.mkdir(parents=True, exist_ok=True)
    model = main / 'work/model'
    payload = {part: read_geometry(model, part) for part in (*MOVING, *ATTACHMENTS)}
    payload['body'] = merge_body(read_geometry(model, part) for part in STATIC)
    for part, data in payload.items():
        (assets / f'{part}.json').write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
    (assets / 'gold-finishes.txt').write_text('\n'.join(sorted(GOLD_FINISHES)), encoding='utf-8')
    stage_textures(main / 'work/materials/micro_draco', assets)
    stage_gold_attachments(stock_root, assets)
    stage_gold_reflection(assets)
    shutil.copyfile(main / 'tools/DracoGoldIcon.shader', assets / 'DracoGoldIcon.shader')
    (project / 'ProjectSettings').mkdir(exist_ok=True)
    shutil.copyfile(input_folder / 'ProjectSettings/ProjectVersion.txt', project / 'ProjectSettings/ProjectVersion.txt')
    (project / 'Packages').mkdir(exist_ok=True)
    (project / 'Packages/manifest.json').write_text('{"dependencies":{"com.unity.modules.assetbundle":"1.0.0"}}\n', encoding='utf-8')
    editor = project / 'Assets/Editor'
    editor.mkdir(exist_ok=True)
    shutil.copyfile(main / 'tools/DracoMeshBuild.cs', editor / 'DracoMeshBuild.cs')


if __name__ == '__main__':
    stage(Path(__file__).resolve().parents[1], Path(sys.argv[1]), Path(sys.argv[2]))
