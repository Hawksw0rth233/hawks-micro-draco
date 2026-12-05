"""Fit the Draco meshes to Tarkov's stock AK animation and audio references."""

import copy
import json
import sys
import uuid
from collections import defaultdict
from pathlib import Path

from scipy.spatial.transform import Rotation
import UnityPy
from UnityPy.streams import EndianBinaryReader


from draco_animation import translate_positions
from draco_layout import (ATTACHMENTS, BARE_MUZZLE, FRONT_SIGHT, GOLD_ATTACHMENTS, GOLD_FINISHES, IRON_SIGHT_CAMERA_RISE,
                          MAGAZINE_SEAT_DELTA, MATERIALS, MODEL_ORIGIN, REAR_SIGHT, gold_attachment_material, offset)


ANIMATION_DONOR = 'assets/content/weapons/aks74u/weapon_izhmash_aks74u_545x39_container.bundle'
CONTROLLER_DONOR = 'assets/content/weapons/aks74u/weapon_izhmash_aks74un_545x39_container.bundle'
CLIP_DONORS = {
    'main': 'assets/content/weapons/aks74u/client_assets.bundle',
    'support': 'assets/content/weapons/additional_hands/client_assets.bundle',
    'simple': 'assets/content/weapons/animations/simple_animations.bundle',
    'spirit': 'assets/content/weapons/animations/spirit_animations.bundle',
}
CONTROLLER_FIELDS = ('_originalAnimatorController', '_animatorSimple', '_animatorSpirit')
SOUND_DONOR = 'assets/content/weapons/ak100/weapon_izhmash_ak104_762x39_container.bundle'
KEY = 'hawks_micro_draco.bundle'
CAB = 'CAB-b17dac53942d4ca2abb746a53c9c9478'
GOLD_KEY = 'hawks_micro_draco_gold.bundle'
GEOMETRY = 'hawks_draco_geometry.bundle'
GOLD_REFLECTION = 'DracoGoldReflection'
KEEP_NATIVE = {'AnimationClip', 'AnimatorController', 'AnimatorOverrideController', 'AudioClip',
               'Avatar', 'Material', 'Mesh', 'Texture2D', 'TextAsset'}
MOVING = {'bolt': 'bolt', 'trigger': 'trigger', 'selector': 'selector', 'release': 'magazine_release'}


def pointer(path=0, file=0):
    return {'m_FileID': file, 'm_PathID': path}


def axes(values, keys='xyz'):
    return dict(zip(keys, (float(value) for value in values)))


def load(path):
    bundle = UnityPy.load(str(path)).file
    return bundle, next(f for f in bundle.files.values() if hasattr(f, 'objects'))


def save(obj, tree):
    data = obj.save_typetree(tree)
    obj.reader = EndianBinaryReader(data, endian=obj.reader.endian)
    obj.byte_start = 0
    obj.byte_size = len(data)


def walk(value, update):
    if isinstance(value, dict):
        if set(value) == {'m_FileID', 'm_PathID'}:
            return update(value)
        return {key: walk(item, update) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(walk(item, update) for item in value)
    if isinstance(value, list):
        return [walk(item, update) for item in value]
    return value


def external(file, name, template=None):
    for index, entry in enumerate(file.externals, 1):
        if entry.name.lower() == name.lower():
            return index
    entry = copy.copy(template if template is not None else file.externals[0])
    entry.path = f'archive:/{name}/{name}'
    entry.guid = bytes(16)
    file.externals.append(entry)
    return len(file.externals)


def stock_materials(root):
    materials = {}
    files = {}
    for finish, (relative, path_id) in MATERIALS.items():
        key = f'assets/content/{relative}'
        if key not in files:
            files[key] = load(root / key)[1]
        stock = files[key]
        assert stock.objects[path_id].type.name == 'Material'
        materials[finish] = (key, stock.name, path_id)
    for part, relative in GOLD_ATTACHMENTS.items():
        key = f'assets/content/{relative}'
        _, stock = load(root / key)
        for obj in stock.objects.values():
            if obj.type.name == 'Material':
                lod = obj.peek_name().rsplit('_', 1)[-1].lower()
                materials[f'{part}_{lod}'] = (key, stock.name, obj.path_id)
    return materials


def build_materials(bundle, art, root, materials):
    textures = {obj.peek_name(): obj.path_id for obj in art.objects.values() if obj.type.name == 'Texture2D'}
    material_dependencies = {}
    donors = {key: load(root / key)[1] for key in {value[0] for value in materials.values()}}
    reflection, = [obj.path_id for obj in art.objects.values()
                   if obj.type.name in ('Cubemap', 'Texture2D') and obj.peek_name() == GOLD_REFLECTION]
    for obj in art.objects.values():
        if obj.type.name != 'Material':
            continue
        name = obj.peek_name()
        if name.startswith('draco_icon_'):
            continue
        finish, atlas, *variant = name.split('__')
        gold = variant == ['gold']
        key, _, path_id = materials[finish]
        donor_file = donors[key]
        material = donor_file.objects[path_id].read_typetree()
        material['m_Name'] = name

        def link_native(ref):
            if not ref['m_PathID']:
                return ref
            entry = donor_file.externals[ref['m_FileID'] - 1] if ref['m_FileID'] else None
            return pointer(ref['m_PathID'], external(art, entry.name if entry else donor_file.name, entry))

        material['m_Shader'] = link_native(material['m_Shader'])
        bindings = {'_MainTex': 'BaseColor', '_BumpMap': 'Normal', '_SpecMap': 'Specular'}
        if gold:
            bindings.update(_MainTex='GoldBaseColor', _BumpMap='GoldNormal', _SpecMap='GoldSpecular')
            properties = material['m_SavedProperties']
            floats = {'_Glossness': 1.85, '_Specularness': 1.14}
            colors = {'_Color': (.56, .56, .56, 1), '_SpecColor': (.86, .74, .56, 1),
                      '_ReflectColor': (.93, .76, .47, .62)}
            properties['m_Floats'] = [(prop, floats.get(prop, value)) for prop, value in properties['m_Floats']]
            properties['m_Colors'] = [(prop, axes(colors[prop], 'rgba') if prop in colors else value)
                                      for prop, value in properties['m_Colors']]
        refs = [material['m_Shader']]
        for prop, tex in material['m_SavedProperties']['m_TexEnvs']:
            if prop == '_Cube' and gold:
                tex['m_Texture'] = pointer(reflection)
            elif prop in bindings:
                tex['m_Texture'] = pointer(textures[f'{atlas}_{bindings[prop]}'])
            else:
                tex['m_Texture'] = link_native(tex['m_Texture'])
            if tex['m_Texture']['m_PathID']:
                refs.append(tex['m_Texture'])
        save(obj, material)
        material_dependencies[obj.path_id] = refs

    header, = [obj for obj in art.objects.values() if obj.type.name == 'AssetBundle']
    tree = header.read_typetree()
    original = tree['m_PreloadTable']
    preload = []
    for _, entry in tree['m_Container']:
        start, size = entry['preloadIndex'], entry['preloadSize']
        refs = list(original[start:start + size])
        if entry['asset']['m_PathID'] in material_dependencies:
            refs = [entry['asset'], *material_dependencies[entry['asset']['m_PathID']]]
        entry['preloadIndex'] = len(preload)
        entry['preloadSize'] = len(refs)
        preload.extend(refs)
    tree['m_PreloadTable'] = preload
    tree['m_Dependencies'] = sorted({art.externals[ref['m_FileID'] - 1].name.lower()
                                     for ref in preload if ref['m_FileID']})
    save(header, tree)
    return bundle.save(packer='lz4')


def component(bundle, name):
    for obj in bundle.objects.values():
        if obj.type.name != 'MonoBehaviour':
            continue
        data = obj.read_typetree()
        script = data['m_Script']
        if script['m_FileID'] == 0 and bundle.objects[script['m_PathID']].peek_name() == name:
            return obj, data
    raise KeyError(name)


def move_visual(transform, parent, position):
    rotation = Rotation.from_quat([parent['m_LocalRotation'][k] for k in 'xyzw']).inv()
    pos = rotation.apply([p - parent['m_LocalPosition'][axis] for p, axis in zip(position, 'xyz')])
    transform['m_LocalPosition'] = axes(pos)
    transform['m_LocalRotation'] = axes(rotation.as_quat(), 'xyzw')
    transform['m_LocalScale'] = axes((1, 1, 1))


def material_name(name, gold):
    return name + '__gold' if gold and name.split('__', 1)[0] in GOLD_FINISHES else name


def fit_model(file, assets, assets_id, project, gold=False):
    manifest = json.loads((project / 'work/model/parts.json').read_text())
    static = json.loads((project / 'work/Unity/Assets/Input/body.json').read_text())
    material_names = {'body': [surface['material'] for surface in static['surfaces']]}
    for part in MOVING.values():
        data = json.loads((project / f'work/Unity/Assets/Input/{part}.json').read_text())
        material_names[part] = [surface['material'] for surface in data['surfaces']]
    art = {obj.peek_name(): obj.path_id for obj in assets.objects.values() if obj.type.name in ('Mesh','Material')}
    names = {o.path_id: o.peek_name() for o in file.objects.values() if o.type.name == 'GameObject'}
    transforms = {d['m_GameObject']['m_PathID']: (o, d) for o in file.objects.values()
                  if o.type.name == 'Transform' and (d := o.read_typetree())}
    visual = {}
    bounds = [MODEL_ORIGIN[i] + min(static['vertices'][i::3]) for i in range(3)], [
        MODEL_ORIGIN[i] + max(static['vertices'][i::3]) for i in range(3)]

    for obj in file.objects.values():
        if obj.type.name != 'MeshFilter':
            continue
        data = obj.read_typetree()
        go = data['m_GameObject']['m_PathID']
        name = names[go]
        if name == 'MuzzleJetCombinedMesh':
            continue
        base = name.split('_LOD')[0]
        part = 'body' if base == 'weapon_izhmash_aks74u_545x39' else MOVING.get(base)
        visual[go] = part
        data['m_Mesh'] = pointer(art[part], assets_id) if part else pointer()
        save(obj, data)
        if part:
            transform_obj, transform = transforms[go]
            parent = file.objects[transform['m_Father']['m_PathID']].read_typetree()
            origin = manifest[part]['origin'] if part != 'body' else [0, 0, 0]
            position = [original + delta for original, delta in zip(origin, MODEL_ORIGIN)]
            move_visual(transform, parent, position)
            save(transform_obj, transform)

    for obj in file.objects.values():
        if obj.type.name not in ('MeshRenderer','BoxCollider'):
            continue
        data = obj.read_typetree()
        go = data['m_GameObject']['m_PathID']
        if go not in visual:
            continue
        part = visual[go]
        if obj.type.name == 'MeshRenderer':
            data['m_Materials'] = [pointer(art[material_name(name, gold)], assets_id)
                                   for name in material_names[part]] if part else []
            if not part:
                data['m_Enabled'] = False
        elif part == 'body':
            lo, hi = bounds
            data['m_Size'] = axes((b-a for a,b in zip(lo,hi)))
            data['m_Center'] = axes(((a+b)/2 - offset for a,b,offset in zip(lo,hi,MODEL_ORIGIN)))
        save(obj, data)

    mount_positions = {slot: offset(origin) for slot, _, origin in ATTACHMENTS.values()}
    # Shift the fallback support-hand marker by the stock-to-Draco handguard mount delta.
    old_handguard = (0.00006, -.48954392, .01240349)
    handguard_delta = [new - old for new, old in zip(mount_positions['mod_handguard'], old_handguard)]
    animation_offsets = {}
    for go, (obj, _) in transforms.items():
        name = names[go]
        t = obj.read_typetree()
        original = tuple(t['m_LocalPosition'][axis] for axis in 'xyz')
        if name == 'mod_gas_block':
            game_object = file.objects[go]
            tree = game_object.read_typetree()
            tree['m_Name'] = name = 'mod_handguard'
            save(game_object, tree)
        if name in mount_positions:
            t['m_LocalPosition'] = axes(mount_positions[name])
        elif name == 'mod_magazine':
            t['m_LocalPosition'] = axes(a + b for a, b in zip(original, MAGAZINE_SEAT_DELTA))
        elif name == 'weapon_L_hand_marker':
            t['m_LocalPosition'] = axes(t['m_LocalPosition'][axis] + delta for axis, delta in zip('xyz', handguard_delta))
        elif name == 'aim_camera':
            t['m_LocalPosition'].update(x=REAR_SIGHT[0], z=offset(REAR_SIGHT)[2] + IRON_SIGHT_CAMERA_RISE)
        elif name == 'mod_align_front':
            x, y, z = offset(FRONT_SIGHT)
            # Both sight markers use the same ADS rise so the iron-sight line stays level.
            t['m_LocalPosition'] = axes((x, y, z + IRON_SIGHT_CAMERA_RISE))
        elif name == 'fireport':
            t['m_LocalPosition'] = axes(offset(BARE_MUZZLE))
        elif name == 'muzzleflash_000' and names[file.objects[t['m_Father']['m_PathID']].read_typetree()['m_GameObject']['m_PathID']] == 'weapon':
            t['m_LocalPosition'] = axes(offset(BARE_MUZZLE))
        else:
            continue
        delta = tuple(t['m_LocalPosition'][axis] - before for axis, before in zip('xyz', original))
        if name in animation_offsets:
            assert all(abs(a - b) < .00001 for a, b in zip(delta, animation_offsets[name])), name
        animation_offsets[name] = delta
        save(obj, t)

    pivot_obj, pivot = component(file, 'PreviewPivot')
    overall = [manifest[key]['bounds'] for key in ('receiver', 'pistol_grip', 'muzzle', 'gas_assembly')]
    center = offset(tuple((min(box[0][i] for box in overall) + max(box[1][i] for box in overall)) / 2 for i in range(3)))
    pivot['pivotPosition'] = axes((.1326572 + center[0], -.05780075 + center[2], -.01045347 - center[1]))
    save(pivot_obj, pivot)
    assert set(visual.values()) == {None, 'body', *MOVING.values()}
    return animation_offsets


def export_animation_assets(bundle, file, key, exports):
    header, = [obj for obj in file.objects.values() if obj.type.name == 'AssetBundle']
    data = header.read_typetree()
    preload = []
    container = []
    keep = {header.path_id}
    for path_id in sorted(exports):
        seen = set()

        def add(ref):
            ref_key = (ref['m_FileID'], ref['m_PathID'])
            if ref_key[1] and ref_key not in seen:
                seen.add(ref_key)
                preload.append(ref)
                if ref_key[0] == 0:
                    keep.add(ref_key[1])
                    walk(file.objects[ref_key[1]].read_typetree(), add)
            return ref

        start = len(preload)
        asset = pointer(path_id)
        add(asset)
        container.append((f'assets/hawks/draco/animations/{Path(key).stem}/{path_id}.asset',
                          {'preloadIndex': start, 'preloadSize': len(preload) - start, 'asset': asset}))
    data.update(m_Name=key, m_AssetBundleName=key, m_Container=container, m_PreloadTable=preload,
                m_MainAsset={'preloadIndex': 0, 'preloadSize': 0, 'asset': pointer()},
                m_Dependencies=sorted({file.externals[p['m_FileID'] - 1].name.lower()
                                       for p in preload if p['m_FileID']}))
    save(header, data)
    file.objects = {i: obj for i, obj in file.objects.items() if i in keep}
    cab = 'CAB-' + uuid.uuid5(uuid.NAMESPACE_URL, key).hex
    bundle.files = {cab: file}
    file.name = cab
    return cab, bundle.save(packer='lz4')


def build_animations(root, weapon, target, offsets):
    _, prefab = component(weapon, 'WeaponPrefab')
    controller_file_ids = {prefab[field]['m_FileID'] for field in CONTROLLER_FIELDS}
    old_file_id, = controller_file_ids
    controller_ids = {prefab[field]['m_PathID'] for field in CONTROLLER_FIELDS}
    bundle, controllers = load(root / CONTROLLER_DONOR)
    assert weapon.externals[old_file_id - 1].name == controllers.name

    refs = defaultdict(set)
    controller_trees = {}

    def collect(ref):
        if ref['m_PathID']:
            refs[ref['m_FileID']].add(ref['m_PathID'])
        return ref

    for path_id in controller_ids:
        tree = controllers.objects[path_id].read_typetree()
        controller_trees[path_id] = tree
        walk(tree, collect)

    counts = {}
    relocated = {}
    clip_keys = []
    for role, donor in CLIP_DONORS.items():
        clip_bundle, clips = load(root / donor)
        source_id, = [i for i, entry in enumerate(controllers.externals, 1) if entry.name == clips.name]
        changed = set()
        for clip_id in sorted(refs[source_id]):
            obj = clips.objects[clip_id]
            assert obj.type.name == 'AnimationClip', (role, clip_id)
            data = obj.read_typetree()
            if translate_positions(data, offsets):
                changed.add(clip_id)
                save(obj, data)
        if not changed:
            continue
        key = f'hawks_draco_{role}_animations.bundle'
        cab, contents = export_animation_assets(clip_bundle, clips, key, changed)
        header, = [obj for obj in clips.objects.values() if obj.type.name == 'AssetBundle']
        assert not header.read_typetree()['m_Dependencies'], role
        (target / key).write_bytes(contents)
        clip_keys.append(key)
        counts[role] = len(changed)
        new_file_id = external(controllers, cab)
        relocated.update(((source_id, clip_id), new_file_id) for clip_id in changed)

    for clip_id in refs[0] - controller_ids:
        obj = controllers.objects[clip_id]
        if obj.type.name == 'AnimationClip':
            data = obj.read_typetree()
            if translate_positions(data, offsets):
                save(obj, data)
                counts['local'] = counts.get('local', 0) + 1

    def update_clip(ref):
        source = ref['m_FileID'], ref['m_PathID']
        return pointer(source[1], relocated[source]) if source in relocated else ref

    for path_id, tree in controller_trees.items():
        save(controllers.objects[path_id], walk(tree, update_clip))
    key = 'hawks_draco_controllers.bundle'
    cab, contents = export_animation_assets(bundle, controllers, key, controller_ids)
    (target / key).write_bytes(contents)
    print('Baked Draco positions into', counts)
    return key, clip_keys, cab


def use_draco_controllers(weapon, cab):
    _, prefab = component(weapon, 'WeaponPrefab')
    old_file_id, = {prefab[field]['m_FileID'] for field in CONTROLLER_FIELDS}
    controller_ids = {prefab[field]['m_PathID'] for field in CONTROLLER_FIELDS}
    file_id = external(weapon, cab)

    def update_controller(ref):
        if ref['m_FileID'] == old_file_id and ref['m_PathID'] in controller_ids:
            return pointer(ref['m_PathID'], file_id)
        return ref

    for obj in weapon.objects.values():
        if obj.type.name in ('Animator', 'MonoBehaviour'):
            tree = obj.read_typetree()
            updated = walk(tree, update_controller)
            if tree != updated:
                save(obj, updated)


def use_stock_sound(file, audio):
    obj, firearm = component(file, 'WeaponSoundPlayer')
    _, donor = component(audio, 'WeaponSoundPlayer')

    def translate(ref):
        if not ref['m_PathID']:
            return ref
        file_id = ref['m_FileID']
        cab = audio.externals[file_id - 1].name if file_id else audio.name
        return pointer(ref['m_PathID'], external(file, cab))

    for key in ('Body', 'Tail', 'Doublet', 'BodySilenced', 'TailSilenced', 'DoubletSilenced'):
        firearm[key] = walk(donor[key], translate)
    save(obj, firearm)


def add_gold_icon_renderers(file, art, art_id):
    """Give the native inventory camera a bounded gold reflection."""
    icon_materials = {obj.peek_name(): obj.path_id for obj in art.objects.values()
                      if obj.type.name == 'Material' and obj.peek_name().startswith('draco_icon_')}
    overlays = {}
    next_id = 1

    def add(source, tree):
        nonlocal next_id
        while next_id in file.objects:
            next_id += 1
        obj = copy.copy(source)
        obj.path_id = next_id
        save(obj, tree)
        file.objects[next_id] = obj
        return pointer(next_id)

    for renderer in list(file.objects.values()):
        if renderer.type.name != 'MeshRenderer':
            continue
        render = renderer.read_typetree()
        atlases = []
        for ref in render['m_Materials']:
            name = art.objects[ref['m_PathID']].peek_name() if ref['m_FileID'] == art_id else ''
            atlases.append(name.split('__')[1] if name.endswith('__gold') else None)
        if not any(atlases):
            continue
        source_go = file.objects[render['m_GameObject']['m_PathID']]
        go = source_go.read_typetree()
        components = {file.objects[c['component']['m_PathID']].type.name:
                      file.objects[c['component']['m_PathID']] for c in go['m_Component']}
        parent = components['Transform']
        mesh = components['MeshFilter']
        placement = parent.read_typetree()
        visual = mesh.read_typetree()
        icon_go = add(source_go, dict(go, m_Name=go['m_Name'] + '_matte_icon', m_Component=[]))
        icon_transform = add(parent, dict(placement, m_GameObject=icon_go, m_Children=[], m_Father=pointer(parent.path_id),
                                          m_LocalPosition=axes((0, 0, 0)), m_LocalScale=axes((1, 1, 1)),
                                          m_LocalRotation=axes((0, 0, 0, 1), 'xyzw')))
        icon_mesh = add(mesh, dict(visual, m_GameObject=icon_go))
        icon_render = add(renderer, dict(render, m_GameObject=icon_go, m_CastShadows=0, m_ReceiveShadows=False,
            m_StaticShadowCaster=False, m_MotionVectors=2, m_LightProbeUsage=0, m_ReflectionProbeUsage=0,
            m_Materials=[pointer(icon_materials['draco_icon_' + (atlas or 'skip')], art_id) for atlas in atlases]))
        icon_object = file.objects[icon_go['m_PathID']]
        icon_tree = icon_object.read_typetree()
        icon_tree['m_Component'] = [{'component': ref} for ref in (icon_transform, icon_mesh, icon_render)]
        save(icon_object, icon_tree)
        placement['m_Children'].append(icon_transform)
        save(parent, placement)
        overlays[renderer.path_id] = icon_render

    assert overlays, file.name
    for obj in file.objects.values():
        if obj.type.name != 'LODGroup':
            continue
        data = obj.read_typetree()
        for lod in data['m_LODs']:
            additional = [overlays.get(row['renderer']['m_PathID']) for row in lod['renderers']]
            lod['renderers'].extend({'renderer': ref} for ref in additional if ref is not None)
        save(obj, data)


def finalize(bundle, file, stock_id, key, cab, asset_name):
    def link(ref):
        if ref['m_FileID'] == 0 and ref['m_PathID']:
            if file.objects[ref['m_PathID']].type.name in KEEP_NATIVE:
                return pointer(ref['m_PathID'], stock_id)
        return ref

    for obj in file.objects.values():
        if obj.type.name not in KEEP_NATIVE | {'AssetBundle'}:
            source = obj.read_typetree()
            result = walk(source, link)
            if result != source:
                save(obj, result)

    header = next(o for o in file.objects.values() if o.type.name == 'AssetBundle')
    data = header.read_typetree()
    source_name = Path(data['m_AssetBundleName']).stem.lower()
    entry, = [value['asset'] for name, value in data['m_Container']
              if Path(name).name.lower() == f'{source_name}.prefab']
    seen = set()
    preload = []

    def add(ref):
        key = ref['m_FileID'], ref['m_PathID']
        if key[1] and key not in seen:
            seen.add(key)
            preload.append(ref)
            if key[0] == 0:
                walk(file.objects[key[1]].read_typetree(), add)
        return ref

    add(entry)
    data.update(m_Name=key, m_AssetBundleName=key, m_PreloadTable=preload,
                m_Container=[(asset_name,
                              {'preloadIndex': 0, 'preloadSize': len(preload), 'asset': entry})],
                m_MainAsset={'preloadIndex': 0, 'preloadSize': 0, 'asset': pointer()},
                m_Dependencies=sorted({file.externals[index - 1].name.lower() for index, _ in seen if index}))
    save(header, data)
    file.objects = {i: obj for i, obj in file.objects.items() if i == header.path_id or (0, i) in seen}
    bundle.files = {cab: file}
    file.name = cab
    return bundle.save(packer='lz4')


def build_attachment(root, project, part, assets, art, gold=False):
    _, relative, origin = ATTACHMENTS[part]
    source = f'assets/content/{relative}'
    bundle, file = load(root / source)
    stock_id = external(file, file.name)
    meshes_id = external(file, art.name)
    geometry = json.loads((project / f'work/Unity/Assets/Input/{part}.json').read_text())
    materials = [pointer(assets[material_name(entry['material'], gold)], meshes_id) for entry in geometry['surfaces']]
    positions = [geometry['vertices'][i::3] for i in range(3)]
    center = [(min(axis) + max(axis)) / 2 for axis in positions]
    names = {obj.path_id: obj.peek_name() for obj in file.objects.values() if obj.type.name == 'GameObject'}
    for obj in file.objects.values():
        if obj.type.name not in ('MeshFilter', 'MeshRenderer', 'Transform'):
            continue
        data = obj.read_typetree()
        name = names[data['m_GameObject']['m_PathID']]
        if name.endswith(('_LOD0', '_LOD1', '_LOD2')):
            if obj.type.name == 'MeshFilter':
                data['m_Mesh'] = pointer(assets[part], meshes_id)
            elif obj.type.name == 'MeshRenderer':
                data['m_Materials'] = materials
            else:
                continue
        elif obj.type.name == 'Transform' and part == 'dust_cover' and name == 'mod_aim_camera':
            height = REAR_SIGHT[2] - origin[2] + IRON_SIGHT_CAMERA_RISE
            data['m_LocalPosition'] = axes((0, height, offset(origin)[1] + .007536))
        elif obj.type.name == 'Transform' and part == 'dust_cover' and name == 'mod_align_rear':
            height = REAR_SIGHT[2] - origin[2] + IRON_SIGHT_CAMERA_RISE
            data['m_LocalPosition'] = axes((0, height, origin[1] - REAR_SIGHT[1]))
        elif obj.type.name == 'Transform' and part == 'muzzle' and name.startswith('muzzleflash_'):
            data['m_LocalPosition']['z'] = -min(positions[1])
        else:
            continue
        save(obj, data)
    pivot_obj, pivot = component(file, 'PreviewPivot')
    pivot['pivotPosition'] = axes((center[0], center[2], -center[1]))
    save(pivot_obj, pivot)
    if gold:
        add_gold_icon_renderers(file, art, meshes_id)
    asset_name = f'{part}_gold' if gold else part
    key = f'hawks_draco_{asset_name}.bundle'
    cab = 'CAB-' + uuid.uuid5(uuid.NAMESPACE_URL, key).hex
    built = finalize(bundle, file, stock_id, key, cab, f'assets/hawks/draco/{asset_name}.prefab')
    return key, source, built


def build_stock_gold_attachment(root, part, relative, assets, art):
    source = f'assets/content/{relative}'
    bundle, file = load(root / source)
    stock_id = external(file, file.name)
    art_id = external(file, art.name)
    for obj in file.objects.values():
        if obj.type.name != 'MeshRenderer':
            continue
        renderer = obj.read_typetree()
        renderer['m_Materials'] = [
            pointer(assets[gold_attachment_material(part, file.objects[ref['m_PathID']].peek_name().rsplit('_', 1)[-1].lower())], art_id)
            for ref in renderer['m_Materials']
        ]
        save(obj, renderer)
    add_gold_icon_renderers(file, art, art_id)
    asset_name = f'{part}_gold'
    key = f'hawks_draco_{asset_name}.bundle'
    cab = 'CAB-' + uuid.uuid5(uuid.NAMESPACE_URL, key).hex
    return key, source, finalize(bundle, file, stock_id, key, cab, f'assets/hawks/draco/{asset_name}.prefab')


def build(root, project):
    geometry = project / 'work/UnityPayload' / GEOMETRY
    output = project / 'stage/SPT_Runtime/user/mods/Hawks-MicroDraco'
    target = output / 'bundles'
    target.mkdir(parents=True, exist_ok=True)
    art_bundle, art = load(geometry)
    assets = {obj.peek_name(): obj.path_id for obj in art.objects.values() if obj.type.name in ('Material', 'Mesh')}
    materials = stock_materials(root)
    bundle, file = load(root / ANIMATION_DONOR)
    _, audio = load(root / SOUND_DONOR)
    stock_id = external(file, file.name)
    art_id = external(file, art.name)
    animation_offsets = fit_model(file, art, art_id, project)
    controllers, clips, controller_cab = build_animations(root, file, target, animation_offsets)
    use_draco_controllers(file, controller_cab)
    use_stock_sound(file, audio)
    (target / KEY).write_bytes(finalize(bundle, file, stock_id, KEY, CAB, 'assets/hawks/draco/micro_draco_container.prefab'))

    bundle, file = load(root / ANIMATION_DONOR)
    stock_id = external(file, file.name)
    art_id = external(file, art.name)
    gold_offsets = fit_model(file, art, art_id, project, gold=True)
    assert gold_offsets == animation_offsets
    use_draco_controllers(file, controller_cab)
    use_stock_sound(file, audio)
    add_gold_icon_renderers(file, art, art_id)
    gold_cab = 'CAB-' + uuid.uuid5(uuid.NAMESPACE_URL, GOLD_KEY).hex
    (target / GOLD_KEY).write_bytes(finalize(bundle, file, stock_id, GOLD_KEY, gold_cab,
                                             'assets/hawks/draco/micro_draco_gold_container.prefab'))
    (target / GEOMETRY).write_bytes(build_materials(art_bundle, art, root, materials))

    catalog = json.loads((root / 'Windows.json').read_text(encoding='utf-8-sig'))

    def manifest(key, native):
        deps = {GEOMETRY, *native}
        for donor in native:
            deps.update(catalog[donor]['Dependencies'])
        return {'key': key, 'dependencyKeys': sorted(deps)}

    entries = [manifest(key, [ANIMATION_DONOR, SOUND_DONOR]) for key in (KEY, GOLD_KEY)]
    for entry in entries:
        entry['dependencyKeys'].append(controllers)
    entries.append({'key': GEOMETRY, 'dependencyKeys': ['cubemaps', 'shaders']})
    entries.append({'key': controllers, 'dependencyKeys': sorted({CONTROLLER_DONOR, *clips,
                                                                  *catalog[CONTROLLER_DONOR]['Dependencies']})})
    entries.extend({'key': key, 'dependencyKeys': []} for key in clips)
    for part, gold in [*((part, False) for part in ATTACHMENTS), ('dust_cover', True), ('muzzle', True)]:
        key, source, contents = build_attachment(root, project, part, assets, art, gold=gold)
        (target / key).write_bytes(contents)
        entries.append(manifest(key, [source]))
    for part, relative in GOLD_ATTACHMENTS.items():
        key, source, contents = build_stock_gold_attachment(root, part, relative, assets, art)
        (target / key).write_bytes(contents)
        entries.append(manifest(key, [source]))
    (output / 'bundles.json').write_text(json.dumps({'manifest': entries}, indent=2) + '\n', encoding='utf-8')
    print('Built both Draco variants and their detachable prefabs in', output)


if __name__ == '__main__':
    build(Path(sys.argv[1]), Path(__file__).resolve().parents[1])
