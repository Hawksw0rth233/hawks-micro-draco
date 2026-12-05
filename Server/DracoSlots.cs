using SPTarkov.Server.Core.Models.Common;
using SPTarkov.Server.Core.Models.Eft.Common.Tables;

namespace Hawks.MicroDraco;

internal static class DracoSlots
{
    // Keep the stock categories and prices when another mod removes a donor from the handbook.
    internal static (MongoId Category, double Price) StockHandbook(MongoId id) => id.ToString() switch
    {
        "5ac66d725acfc43b321d4b60" => ("5b5f78fc86f77409407a7f90", 39912), // AK-104
        "57e3dba62459770f0c32322b" => ("5b5f761f86f774094242f1a1", 739),
        "57dc32dc245977596d4ef3d3" => ("5b5f75e486f77447ec5d7712", 698),
        "57dc334d245977597164366f" => ("5b5f764186f77447ec5d7714", 1198),
        "5ac72e895acfc43b321d4bd5" => ("5b5f724c86f774093f2ecf15", 600),
        "5cf54404d7f00c108840b2ef" => ("5b5f761f86f774094242f1a1", 4750),
        "59d625f086f774661516605d" => ("5b5f754a86f774094242f19b", 1763),
        "59d6272486f77466146386ff" => ("5b5f754a86f774094242f19b", 3183),
        _ => throw new ArgumentOutOfRangeException(nameof(id), id, "Unknown Draco handbook donor."),
    };

    // SPT 4.1.6 compatibility used when a mod removes or empties the original slot.
    internal static Slot Magazine() => new()
    {
        Id = "5ac66d725acfc43b321d4b6a",
        Name = "mod_magazine",
        Prototype = "55d30c394bdc2dae468b4577",
        Required = false,
        MergeSlotWithChildren = false,
        Properties = new()
        {
            Filters = [new() { AnimationIndex = -1, Filter =
            [
                "59e5d83b86f7745aed03d262", "5a01c29586f77474660c694c", "5ac66bea5acfc43b321d4aec",
                "59d625f086f774661516605d", "5b1fd4e35acfc40018633c39", "5a0060fc86f7745793204432",
                "59e5f5a486f7746c530b3ce2", "5b1fb3e15acfc4001637f068", "59d6272486f77466146386ff",
                "5e21a3c67e40bd02257a008a", "5cbdc23eae9215001136a407", "5c6175362e221600133e3b94",
                "59fafc5086f7740dbe19f6c3", "59fafc9386f774067d462453", "5cfe8010d7ad1a59283b14c6",
                "6272874a6c47bd74f92e2087", "64b9cf0ac12b9c38db26923a"
            ] }]
        }
    };

    internal static Slot Grip() => Attachment("mod_pistol_grip", required: true,
    [
        "5f6341043ada5942720e2dc5", "6087e663132d4d12c81fd96b", "5beec8ea0db834001a6f9dbf",
        "5649ad3f4bdc2df8348b4585", "5649ade84bdc2d1b2b8b4587", "59e62cc886f77440d40b52a1",
        "5a0071d486f77404e23a12b2", "57e3dba62459770f0c32322b", "5cf54404d7f00c108840b2ef",
        "5e2192a498a36665e8337386", "5b30ac585acfc433000eb79c", "59e6318286f77444dd62c4cc",
        "5cf50850d7f00c056e24104c", "5cf508bfd7f00c056e24104e", "5947f92f86f77427344a76b1",
        "5947fa2486f77425b47c1a9b", "5c6bf4aa2e2216001219b0ae", "5649ae4a4bdc2d1b2b8b4588",
        "5998517986f7746017232f7e", "623c3be0484b5003161840dc", "628c9ab845c59e5b80768a81",
        "628a664bccaab13006640e47", "63f4da90f31d4a33b87bd054", "648ae3e356c6310a830fc291",
        "651580dc71a4f10aec4b6056"
    ]);

    internal static Slot AkmMuzzle() => Attachment("mod_muzzle", required: false,
    [
        "59d64fc686f774171b243fe2", "5a0d716f1526d8000d26b1e2", "5f633f68f5750b524b45f112",
        "5c878ebb2e2216001219d48a", "59e61eb386f77440d64f5daf", "59e8a00d86f7742ad93b569c",
        "5a9ea27ca2750c00137fa672", "5cc9ad73d7f00c000e2579d4", "5c7951452e221644f31bfd5c",
        "615d8e9867085e45ef1409c6", "5a0abb6e1526d8000a025282", "59bffc1f86f77435b128b872",
        "593d489686f7745c6255d58a", "5a0d63621526d8dba31fe3bf", "5a9fbacda2750c00141e080f",
        "64942bfc6ee699f6890dff95"
    ]);

    internal static Slot Ak104Muzzle() => Attachment("mod_muzzle", required: false,
    [
        "5ac72e7d5acfc40016339a02", "5ac72e895acfc43b321d4bd5", "5f633f791b231926f2329f13",
        "5a9ea27ca2750c00137fa672", "5cc9ad73d7f00c000e2579d4", "5649ab884bdc2ded0b8b457f",
        "59bffc1f86f77435b128b872", "5e208b9842457a4a7a33d074", "5a0d63621526d8dba31fe3bf",
        "59fb257e86f7742981561852", "5a9fbacda2750c00141e080f"
    ]);

    internal static Slot Attachment(string name, bool required, HashSet<MongoId>? filter = null) => new()
    {
        Name = name,
        Prototype = "55d30c4c4bdc2db4468b457e",
        Required = required,
        MergeSlotWithChildren = false,
        Properties = new() { Filters = [new() { Shift = 0, Filter = filter ?? [] }] }
    };
}
