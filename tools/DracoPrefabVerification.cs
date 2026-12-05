using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

internal static class DracoPrefabVerification
{
    [Serializable]
    private sealed class SourceMesh
    {
        public float[] vertices, uvs;
    }

    public static void Run()
    {
        try
        {
            var root = Environment.GetEnvironmentVariable("DRACO_WORKSPACE");
            Require(!string.IsNullOrEmpty(root), "Missing Draco workspace path");
            var mod = Path.Combine(root, "stage/SPT_Runtime/user/mods/Hawks-MicroDraco/bundles");
            foreach (var path in File.ReadLines(Path.Combine(root, "work/unity-native-dependencies.txt")))
                Require(AssetBundle.LoadFromFile(path) != null, "Cannot load stock dependency " + path);
            foreach (var path in Directory.GetFiles(mod, "hawks_draco_*_animations.bundle"))
                Require(AssetBundle.LoadFromFile(path) != null, "Cannot load Draco animations " + path);
            Require(AssetBundle.LoadFromFile(Path.Combine(mod, "hawks_draco_controllers.bundle")) != null,
                    "Cannot load Draco animation controllers");
            var geometry = AssetBundle.LoadFromFile(Path.Combine(mod, "hawks_draco_geometry.bundle"));
            Require(geometry != null, "The model bundle failed to load");
            var meshes = geometry.LoadAllAssets<Mesh>().ToDictionary(mesh => mesh.name);
            var sources = meshes.Keys.Append("receiver").Distinct().ToDictionary(name => name,
                name => JsonUtility.FromJson<SourceMesh>(File.ReadAllText(Path.Combine(root,
                    name == "body" ? "work/Unity/Assets/Input/body.json" : $"work/model/{name}.json"))));
            foreach (var (name, mesh) in meshes)
            {
                var uv = mesh.uv;
                var source = sources[name].uvs;
                Require(uv.Length * 2 == source.Length, "Incorrect UV count for " + name);
                for (var i = 0; i < uv.Length; i++)
                    Require(Mathf.Abs(uv[i].x - source[i * 2]) < .000001f &&
                            Mathf.Abs(uv[i].y - source[i * 2 + 1]) < .000001f, "UV changed for " + name);
            }
            var bodyUv = meshes["body"].uv;
            for (var i = 0; i < sources["receiver"].uvs.Length / 2; i++)
                Require(Mathf.Abs(bodyUv[i].x - sources["receiver"].uvs[i * 2]) < .000001f &&
                        Mathf.Abs(bodyUv[i].y - sources["receiver"].uvs[i * 2 + 1]) < .000001f,
                        "Receiver UV does not match its original unwrap");
            var attachments = new[] { "pistol_grip", "handguard", "dust_cover", "muzzle" }.ToDictionary(part => part,
                part => LoadPrefab(Path.Combine(mod, $"hawks_draco_{part}.bundle"), $"assets/hawks/draco/{part}.prefab"));
            var goldAttachments = new Dictionary<string, GameObject>(attachments);
            foreach (var part in new[] { "dust_cover", "muzzle" })
                goldAttachments[part] = LoadPrefab(Path.Combine(mod, $"hawks_draco_{part}_gold.bundle"),
                    $"assets/hawks/draco/{part}_gold.prefab");
            foreach (var (suffix, parts) in new[] { ("", attachments), ("_gold", goldAttachments) })
            {
                var weapon = LoadPrefab(Path.Combine(mod, $"hawks_micro_draco{suffix}.bundle"),
                    $"assets/hawks/draco/micro_draco{suffix}_container.prefab");
                Require(weapon.TryGetComponent<WeaponPrefab>(out var prefab), "Missing EFT WeaponPrefab");
                Require(prefab._originalAnimatorController != null && prefab._animatorSimple != null
                        && prefab._animatorSpirit != null, "A native AK controller failed to load");
                foreach (var model in new[] { prefab._weaponObject, prefab._weaponObjectSimple })
                {
                    VerifyModel(model, suffix != "");
                    VerifyAttachments(parts, model, sources, suffix != "");
                }
                VerifyAnimationMounts(prefab);
                VerifySelector(prefab);
            }
            VerifyStockGoldAttachment(mod, "mg47", "pistol grips/pistolgrip_ak_kgb_mg47.bundle");
            VerifyStockGoldAttachment(mod, "ak55", "magazines/mag_ak_izhmash_ak_std_55_762x39_30.bundle");
            Debug.Log("DRACO PREFABS VERIFIED");
            EditorApplication.Exit(0);
        }
        catch (Exception error)
        {
            Debug.LogException(error);
            EditorApplication.Exit(1);
        }
    }

    private static void VerifyAnimationMounts(WeaponPrefab prefab)
    {
        var model = UnityEngine.Object.Instantiate(prefab._weaponObject);
        var bones = model.GetComponentsInChildren<Transform>(true);
        var fixedMounts = new[] { "mod_pistol_grip", "mod_handguard", "mod_reciever", "mod_muzzle", "fireport" }
            .Select(name => bones.Single(bone => bone.name == name))
            .ToDictionary(bone => bone, bone => bone.localPosition);
        var magazine = bones.Single(bone => bone.name == "mod_magazine");
        var magazineSeat = magazine.localPosition;
        Require(Vector3.Distance(magazineSeat, new Vector3(-.000149f, -.434317f, -.023351f)) < .00002f,
                "Incorrect magazine seat in the prefab");

        var clips = prefab._originalAnimatorController.animationClips.Distinct().ToArray();
        var idle = clips.Single(clip => clip.name == "aks74u_idle_armed");
        idle.SampleAnimation(model, idle.length / 2f);
        foreach (var (bone, expected) in fixedMounts)
            Require(Vector3.Distance(bone.localPosition, expected) < .001f,
                    $"{bone.name} drifted during idle: {bone.localPosition} vs {expected}");
        Require(Vector3.Distance(magazine.localPosition, magazineSeat) < .001f, "Idle overwrote the magazine seat");

        var remove = clips.Single(clip => clip.name == "aks74u_mag_out_1");
        remove.SampleAnimation(model, 0f);
        Require(Vector3.Distance(magazine.localPosition, magazineSeat) < .001f, "Reload started from the wrong seat");
        remove.SampleAnimation(model, remove.length * .95f);
        Require(Vector3.Distance(magazine.localPosition, magazineSeat) > .05f, "Reload motion no longer moves the magazine");
        foreach (var (bone, expected) in fixedMounts)
            Require(Vector3.Distance(bone.localPosition, expected) < .001f,
                    $"{bone.name} drifted during reload: {bone.localPosition} vs {expected}");

        foreach (var controller in new[] { prefab._animatorSimple, prefab._animatorSpirit })
        {
            var simple = UnityEngine.Object.Instantiate(prefab._weaponObjectSimple);
            var fireport = simple.GetComponentsInChildren<Transform>(true).Single(bone => bone.name == "fireport");
            var expected = fireport.localPosition;
            var animatedIdle = controller.animationClips.Distinct().Single(clip => clip.name.StartsWith("aks74u_idle_armed_"));
            animatedIdle.SampleAnimation(simple, animatedIdle.length / 2f);
            Require(Vector3.Distance(fireport.localPosition, expected) < .001f, $"{controller.name} overwrote the fireport");
        }
        VerifyFrontSightMotion(prefab._weaponObject, prefab._originalAnimatorController);
        VerifyFrontSightMotion(prefab._weaponObjectSimple, prefab._animatorSimple);
        VerifyFrontSightMotion(prefab._weaponObjectSimple, prefab._animatorSpirit);
        Debug.Log("DRACO ANIMATED MOUNTS VERIFIED");
    }

    private static void VerifyFrontSightMotion(GameObject prefab, RuntimeAnimatorController controller)
    {
        var model = UnityEngine.Object.Instantiate(prefab);
        var front = model.GetComponentsInChildren<Transform>(true).Single(t => t.name == "mod_align_front");
        var expected = front.localPosition;
        var clips = controller.animationClips.Distinct().ToArray();
        foreach (var clip in clips)
        foreach (var sample in new[] { 0f, .5f, 1f })
        {
            clip.SampleAnimation(model, clip.length * sample);
            Require(Vector3.Distance(front.localPosition, expected) < .00002f,
                    $"{controller.name}/{clip.name} overwrote the front sight at {sample:P0}");
        }
        UnityEngine.Object.DestroyImmediate(model);
        Debug.Log($"DRACO FRONT SIGHT VERIFIED ACROSS {clips.Length} CLIPS IN {controller.name}");
    }

    private static void VerifySelector(WeaponPrefab prefab)
    {
        var model = UnityEngine.Object.Instantiate(prefab._weaponObject);
        var selector = model.GetComponentsInChildren<Transform>(true).Single(bone => bone.name == "weapon_selector");
        Require(selector.GetComponentsInChildren<MeshFilter>(true).Any(filter => filter.sharedMesh?.name == "selector"),
                "Draco selector mesh is not bound to the AK selector bone");
        var clips = prefab._originalAnimatorController.animationClips.Distinct().ToArray();
        var first = clips.Single(clip => clip.name == "aks74u_firemode_0");
        var second = clips.Single(clip => clip.name == "aks74u_firemode_1");
        first.SampleAnimation(model, first.length * .99f);
        var before = selector.localRotation;
        second.SampleAnimation(model, second.length * .99f);
        var difference = Quaternion.Angle(before, selector.localRotation);
        Require(difference > 1f, $"AK selector positions do not differ: {difference:F2} degrees");
        Debug.Log($"DRACO {prefab.name}: AK selector positions differ by {difference:F2} degrees");
    }

    private static void VerifyModel(GameObject model, bool gold)
    {
        Require(model != null, "Missing weapon model");
        var filters = model.GetComponentsInChildren<MeshFilter>(true)
            .Where(filter => filter.sharedMesh != null && !filter.name.EndsWith("_matte_icon")).ToArray();
        var shapes = filters.Select(filter => filter.sharedMesh.name).Distinct().OrderBy(name => name).ToArray();
        Require(shapes.SequenceEqual(new[] { "body", "bolt", "magazine_release", "selector", "trigger" }), "Unexpected mesh set");
        foreach (var filter in filters)
        {
            var mesh = filter.sharedMesh;
            var renderer = filter.GetComponent<MeshRenderer>();
            var mats = renderer.sharedMaterials;
            Require(mesh.vertexCount > 0 && mats.Length == mesh.subMeshCount, "Invalid submesh assignment for " + filter.name);
            foreach (var mat in mats)
            {
                var finish = mat.name.Split(new[] { "__" }, StringSplitOptions.None)[0];
                VerifyMaterial(mat, gold && (finish == "receiver" || finish == "gas_assembly"));
            }
            VerifyIconRenderer(renderer);
        }
        Require(filters.Where(filter => filter.sharedMesh.name == "bolt").All(filter => filter.transform.parent.name == "weapon_bolt"),
                "Draco's bolt must be a child of the animated AK bolt bone");
        Debug.Log($"DRACO {model.name}: {filters.Length} checked mesh bindings");
    }

    private static GameObject LoadPrefab(string bundlePath, string assetPath)
    {
        var bundle = AssetBundle.LoadFromFile(bundlePath);
        Require(bundle != null, "Cannot open " + bundlePath);
        var prefab = bundle.LoadAsset<GameObject>(assetPath);
        Require(prefab != null, "Missing " + assetPath);
        return prefab;
    }

    private static void VerifyStockGoldAttachment(string mod, string name, string nativeAsset)
    {
        var nativeRoot = Environment.GetEnvironmentVariable("DRACO_NATIVE_BUNDLES");
        Require(!string.IsNullOrEmpty(nativeRoot), "Missing native bundle directory");
        var stockBundle = AssetBundle.LoadFromFile(Path.Combine(nativeRoot, "assets/content/items/mods", nativeAsset));
        Require(stockBundle != null, "Missing donor for " + name);
        var stock = stockBundle.LoadAsset<GameObject>(stockBundle.GetAllAssetNames().Single(path => path.EndsWith(".prefab")));
        var gold = LoadPrefab(Path.Combine(mod, $"hawks_draco_{name}_gold.bundle"), $"assets/hawks/draco/{name}_gold.prefab");
        Require(gold.GetComponent<PreviewPivot>() != null, "Missing inspect and icon pivot for " + name);
        Require(gold.GetComponent<LODGroup>().lodCount == stock.GetComponent<LODGroup>().lodCount,
                "Unexpected LOD count for " + name);
        var stockMeshes = stock.GetComponentsInChildren<MeshFilter>(true).ToDictionary(mesh => mesh.name);
        foreach (var filter in gold.GetComponentsInChildren<MeshFilter>(true).Where(filter => !filter.name.EndsWith("_matte_icon")))
        {
            var original = stockMeshes[filter.name];
            Require(filter.sharedMesh == original.sharedMesh && filter.transform.localPosition == original.transform.localPosition &&
                    filter.transform.localRotation == original.transform.localRotation,
                    "Gold finish changed the stock mesh or mount for " + filter.name);
            var lod = filter.name.EndsWith("_LOD0") ? "lod0" : "lod1";
            var atlas = $"{name}_{lod}_Gold";
            var renderer = filter.GetComponent<MeshRenderer>();
            var material = renderer.sharedMaterial;
            Require(material.mainTexture?.name == atlas + "BaseColor" &&
                    material.GetTexture("_Cube") is Cubemap cube && cube.name == "DracoGoldReflection",
                    "Missing mirror-gold base or reflection on " + filter.name);
            Require(material.GetColor("_ReflectColor").r <= 1f &&
                    (!material.HasProperty("_Specularness") || material.GetFloat("_Specularness") <= 1.2f),
                    "The gold attachment reflection exceeds the limit on " + filter.name);
            VerifyIconRenderer(renderer);
            if (lod == "lod0")
                Require(material.GetTexture("_SpecMap")?.name == atlas + "Specular" &&
                        material.GetTexture("_BumpMap")?.name == atlas + "Normal",
                        "Missing near-view specular or normal map on " + filter.name);
        }
        Debug.Log("DRACO STOCK GOLD ATTACHMENT VERIFIED: " + name);
    }

    private static void VerifyMaterial(Material mat, bool gold)
    {
        Require(mat != null && mat.shader != null && mat.shader.name != "Hidden/InternalErrorShader",
                "Missing native material shader");
        var tokens = mat.name.Split(new[] { "__" }, StringSplitOptions.None);
        var atlas = tokens[1];
        Require((tokens.Length == 3 && tokens[2] == "gold") == gold, "Incorrect Draco finish on " + mat.name);
        Require(atlas == "micro_draco_lower" || atlas == "micro_draco_upper", "Invalid Draco atlas");
        var texturePrefix = atlas + (gold ? "_Gold" : "_");
        Require(mat.mainTexture != null && mat.mainTexture.name == texturePrefix + "BaseColor", "Missing Draco diffuse");
        Require(mat.GetTexture("_BumpMap")?.name == texturePrefix + "Normal", "Missing Draco normal");
        Require(mat.GetTexture("_SpecMap")?.name == texturePrefix + "Specular", "Missing Draco specular");
        Require(mat.GetTexture("_Cube") != null, "Missing native reflection cubemap");
        if (gold)
        {
            Require(mat.GetTexture("_Cube") is Cubemap cube && cube.name == "DracoGoldReflection",
                    "Gold must use the polished-gold reflection");
            Require(mat.GetFloat("_Specularness") <= 1.2f && mat.GetColor("_ReflectColor").r <= 1f,
                    "The equipped gold material must use the capped reflection");
        }
    }

    private static void VerifyIconRenderer(MeshRenderer renderer)
    {
        var materials = renderer.sharedMaterials;
        var child = renderer.transform.Find(renderer.name + "_matte_icon");
        if (!materials.Any(mat => mat.name.EndsWith("__gold")))
        {
            Require(child == null, "Unexpected new renderer on a matte or black component");
            return;
        }
        Require(child != null && child.localPosition == Vector3.zero && child.localRotation == Quaternion.identity
            && child.localScale == Vector3.one, "Incorrect icon renderer position on " + renderer.name);
        Require(child.GetComponent<MeshFilter>().sharedMesh == renderer.GetComponent<MeshFilter>().sharedMesh,
                "Icon renderer uses different geometry on " + renderer.name);
        var overlay = child.GetComponent<MeshRenderer>();
        var iconMaterials = overlay.sharedMaterials;
        Require(iconMaterials.Length == materials.Length &&
                overlay.shadowCastingMode == UnityEngine.Rendering.ShadowCastingMode.Off,
                "Icon renderer submeshes or shadow mode differ on " + renderer.name);
        for (var index = 0; index < iconMaterials.Length; index++)
        {
            var icon = iconMaterials[index];
            var original = materials[index];
            var gold = original.name.EndsWith("__gold");
            Require(icon.shader.name == "Hawks/Draco/ControlledGold_Icon" &&
                    icon.GetFloat("_DrawIcon") == (gold ? 1f : 0f),
                "Controlled reflection must render only gold submeshes on " + renderer.name);
            if (gold)
            {
                Require(icon.mainTexture == original.mainTexture, "Icon lost the original gold base color");
                Require(icon.GetTexture("_Cube") == original.GetTexture("_Cube"),
                    "The controlled reflection lost the original gold cubemap");
            }
        }
    }

    private static void VerifyAttachments(Dictionary<string, GameObject> attachments, GameObject weapon,
                                          Dictionary<string, SourceMesh> sources, bool gold)
    {
        var parts = new[]
        {
            ("pistol_grip", "mod_pistol_grip"),
            ("handguard", "mod_handguard"),
            ("dust_cover", "mod_reciever"),
            ("muzzle", "mod_muzzle")
        };
        var model = UnityEngine.Object.Instantiate(weapon);
        var sourceOffset = new Vector3(0f, -.280669f, -.06936f);
        foreach (var (part, slot) in parts)
        {
            var anchor = model.GetComponentsInChildren<Transform>(true).Single(t => t.name == slot);
            var fitted = UnityEngine.Object.Instantiate(attachments[part], anchor, false);
            // Apply the game SlotView.InsertItem transform, including a donor ModPlacer if present.
            var placer = fitted.GetComponent<ModPlacer>();
            fitted.transform.localPosition = placer != null ? placer.ModPosition : Vector3.zero;
            fitted.transform.localRotation = Quaternion.Euler(placer != null ? placer.ModRotation : new Vector3(90, 0, 0));
            fitted.transform.localScale = placer != null ? placer.ModScale : Vector3.one;
            foreach (var mesh in fitted.GetComponentsInChildren<MeshFilter>(true).Where(mesh => !mesh.name.EndsWith("_matte_icon")))
            {
                Require(mesh.sharedMesh != null && mesh.sharedMesh.name == part, "Unresolved attachment mesh for " + part);
                var renderer = mesh.GetComponent<MeshRenderer>();
                foreach (var mat in renderer.sharedMaterials)
                    VerifyMaterial(mat, gold && (part == "dust_cover" || part == "muzzle"));
                VerifyIconRenderer(renderer);
                var sourceVertices = sources[part].vertices;
                var points = mesh.sharedMesh.vertices;
                // Compare the assembled mesh against the original Draco model in the weapon frame.
                for (var i = 0; i < points.Length; i++)
                {
                    var position = anchor.parent.InverseTransformPoint(mesh.transform.TransformPoint(points[i]));
                    var expected = sourceOffset + new Vector3(sourceVertices[i * 3], sourceVertices[i * 3 + 1],
                                                               sourceVertices[i * 3 + 2]);
                    const float tolerance = .00003f;
                    Require((position - expected).sqrMagnitude < tolerance * tolerance,
                            $"Misaligned {part} on {weapon.name}: {(position - expected).magnitude * 1000f:F3} mm");
                }
            }
            if (part == "handguard")
                Require(fitted.GetComponentsInChildren<GripPose>(true).Length == 2, "Missing common and alternative support-hand poses");
            if (part == "dust_cover")
            {
                var rear = fitted.GetComponentsInChildren<Transform>(true).Single(t => t.name == "mod_align_rear");
                var front = model.GetComponentsInChildren<Transform>(true).Single(t => t.name == "mod_align_front");
                var aim = model.GetComponentsInChildren<Transform>(true).Single(t => t.name == "aim_camera");
                var rearOnWeapon = anchor.parent.InverseTransformPoint(rear.position);
                var frontOnWeapon = anchor.parent.InverseTransformPoint(front.position);
                var aimOnWeapon = anchor.parent.InverseTransformPoint(aim.position);
                var frontPost = sourceOffset + new Vector3(0f, -.27008f, .113f + .007f);
                Require(Vector3.Distance(frontOnWeapon, frontPost) < .00002f, "Front marker left the Draco front post");
                Require(Mathf.Abs(frontOnWeapon.z - rearOnWeapon.z) < .00002f, "Iron sight markers have different heights");
                Require(Mathf.Abs(rearOnWeapon.z - aimOnWeapon.z) < .00002f, "Rear sight and aim heights differ");
            }
            Debug.Log("DRACO attached " + part + " at " + slot);
        }
    }

    private static void Require(bool condition, string message)
    {
        if (!condition)
            throw new InvalidDataException(message);
    }
}
