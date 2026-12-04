using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

internal static class DracoMeshBuild
{
    [Serializable]
    private sealed class Geometry
    {
        public float[] vertices, normals, uvs;
        public Surface[] surfaces;
    }

    [Serializable]
    private sealed class Surface
    {
        public string material;
        public int[] indices;
    }

    private const string Input = "Assets/Input/";
    private const string Output = "Assets/Draco/";
    private static readonly string[] Meshes =
    {
        "body", "bolt", "trigger", "selector", "magazine_release", "pistol_grip", "handguard", "dust_cover", "muzzle"
    };

    public static void Run()
    {
        Directory.CreateDirectory(Output);
        AssetDatabase.Refresh();
        var assetPaths = new List<string>();
        var materials = new HashSet<string>();
        foreach (var name in Meshes)
        {
            var data = JsonUtility.FromJson<Geometry>(File.ReadAllText(Input + name + ".json"));
            var mesh = new Mesh { name = name, indexFormat = data.vertices.Length / 3 > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
            mesh.vertices = Vec3(data.vertices);
            mesh.normals = Vec3(data.normals);
            mesh.uv = Enumerable.Range(0, data.uvs.Length / 2).Select(i => new Vector2(data.uvs[2 * i], data.uvs[2 * i + 1])).ToArray();
            mesh.subMeshCount = data.surfaces.Length;
            for (int i = 0; i < data.surfaces.Length; i++)
            {
                mesh.SetTriangles(data.surfaces[i].indices, i);
                materials.Add(data.surfaces[i].material);
            }
            mesh.RecalculateBounds();
            mesh.RecalculateTangents();
            var path = Output + name + ".asset";
            var existingMesh = AssetDatabase.LoadAssetAtPath<Mesh>(path);
            if (existingMesh == null)
                AssetDatabase.CreateAsset(mesh, path);
            else
            {
                EditorUtility.CopySerialized(mesh, existingMesh);
                EditorUtility.SetDirty(existingMesh);
                UnityEngine.Object.DestroyImmediate(mesh);
            }
            assetPaths.Add(path);
        }
        foreach (var atlas in new[] { "micro_draco_lower", "micro_draco_upper" })
        {
            assetPaths.Add(ImportTexture(atlas, "BaseColor", false));
            assetPaths.Add(ImportTexture(atlas, "Specular", false));
            assetPaths.Add(ImportTexture(atlas, "Normal", true));
            assetPaths.Add(ImportTexture(atlas, "GoldBaseColor", false));
            assetPaths.Add(ImportTexture(atlas, "GoldSpecular", false));
            assetPaths.Add(ImportTexture(atlas, "GoldNormal", true));
        }
        assetPaths.Add(ImportReflection());
        var goldFinishes = File.ReadAllLines(Input + "gold-finishes.txt").ToHashSet();
        var goldMaterials = materials.Where(name => goldFinishes.Contains(name.Split(new[] { "__" }, StringSplitOptions.None)[0]))
            .Select(name => name + "__gold").ToArray();
        materials.UnionWith(goldMaterials);
        foreach (var name in File.ReadAllLines(Input + "gold-attachment-materials.txt"))
        {
            var atlas = name.Split(new[] { "__" }, StringSplitOptions.None)[1];
            assetPaths.Add(ImportTexture(atlas, "GoldBaseColor", false));
            if (atlas.EndsWith("_lod0", StringComparison.Ordinal))
            {
                assetPaths.Add(ImportTexture(atlas, "GoldSpecular", false));
                assetPaths.Add(ImportTexture(atlas, "GoldNormal", true));
            }
            materials.Add(name);
        }
        foreach (var name in materials.OrderBy(name => name))
        {
            // Serialized material shell. The packager supplies the native EFT shader and maps.
            var path = Output + name + ".mat";
            var material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (material == null)
                AssetDatabase.CreateAsset(new Material(Shader.Find("Standard")) { name = name }, path);
            assetPaths.Add(path);
        }
        var iconShader = AssetDatabase.LoadAssetAtPath<Shader>(Input + "DracoGoldIcon.shader");
        if (iconShader == null)
            throw new InvalidOperationException("Missing Draco icon shader");
        foreach (var atlas in materials.Where(name => name.EndsWith("__gold", StringComparison.Ordinal))
                     .Select(name => name.Split(new[] { "__" }, StringSplitOptions.None)[1])
                     .Distinct().Append("skip").OrderBy(name => name))
        {
            var name = $"draco_icon_{atlas}";
            var path = Output + name + ".mat";
            var material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (material == null)
            {
                material = new Material(iconShader) { name = name };
                AssetDatabase.CreateAsset(material, path);
            }
            material.shader = iconShader;
            material.SetFloat("_DrawIcon", atlas == "skip" ? 0 : 1);
            if (atlas != "skip")
            {
                material.mainTexture = AssetDatabase.LoadAssetAtPath<Texture2D>(Input + atlas + "_GoldBaseColor.png");
                material.SetTexture("_BumpMap", AssetDatabase.LoadAssetAtPath<Texture2D>(Input + atlas + "_GoldNormal.png"));
                material.SetTexture("_Cube", AssetDatabase.LoadAssetAtPath<Cubemap>(Input + "DracoGoldReflection.png"));
            }
            EditorUtility.SetDirty(material);
            assetPaths.Add(path);
        }
        AssetDatabase.SaveAssets();
        var destination = Path.GetFullPath("../UnityPayload");
        Directory.CreateDirectory(destination);
        var config = new AssetBundleBuild { assetBundleName = "hawks_draco_geometry.bundle", assetNames = assetPaths.ToArray() };
        var built = BuildPipeline.BuildAssetBundles(destination, new[] { config }, BuildAssetBundleOptions.ChunkBasedCompression, BuildTarget.StandaloneWindows64);
        if (built == null)
            throw new InvalidOperationException("Could not build the Draco mesh payload");
        Debug.Log("DRACO GEOMETRY BUILD PASSED");
    }

    private static string ImportTexture(string atlas, string suffix, bool normal)
    {
        var path = Input + $"{atlas}_{suffix}.png";
        var importer = (TextureImporter)AssetImporter.GetAtPath(path);
        importer.textureType = normal ? TextureImporterType.NormalMap : TextureImporterType.Default;
        importer.sRGBTexture = !normal;
        importer.mipmapEnabled = true;
        importer.maxTextureSize = 2048;
        importer.textureCompression = TextureImporterCompression.CompressedHQ;
        importer.alphaIsTransparency = false;
        importer.SaveAndReimport();
        return path;
    }

    private static string ImportReflection()
    {
        const string path = Input + "DracoGoldReflection.png";
        var importer = (TextureImporter)AssetImporter.GetAtPath(path);
        importer.textureShape = TextureImporterShape.TextureCube;
        importer.generateCubemap = TextureImporterGenerateCubemap.Cylindrical;
        var settings = new TextureImporterSettings();
        importer.ReadTextureSettings(settings);
        settings.cubemapConvolution = TextureImporterCubemapConvolution.None;
        importer.SetTextureSettings(settings);
        importer.sRGBTexture = true;
        importer.mipmapEnabled = true;
        importer.textureCompression = TextureImporterCompression.Uncompressed;
        importer.SaveAndReimport();
        return path;
    }

    private static Vector3[] Vec3(float[] xyz)
    {
        return Enumerable.Range(0, xyz.Length / 3).Select(i => new Vector3(xyz[i * 3], xyz[i * 3 + 1], xyz[i * 3 + 2])).ToArray();
    }

}
