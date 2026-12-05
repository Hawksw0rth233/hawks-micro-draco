using SPTarkov.Common.Models.Logging;
using SPTarkov.DI.Annotations;
using SPTarkov.Server.Core.DI;
using SPTarkov.Server.Core.Models.Common;
using SPTarkov.Server.Core.Models.Eft.Common.Tables;
using SPTarkov.Server.Core.Models.Spt.Mod;
using SPTarkov.Server.Core.Models.Spt.Tables;
using SPTarkov.Server.Core.Services.Modding.Custom;

namespace Hawks.MicroDraco;

[Injectable(TypePriority = OnLoadOrder.TraderRegistration - 1)]
public sealed class DracoMod(CustomItemService customItems, TemplateTable templates, GlobalTable globals,
    TradersTable traders, BotTable bots, ISptLogger<DracoMod> logger) : IOnLoad
{
    public const string WeaponId = "f622964c9801ad8d68723891";
    private const string Donor = "5ac66d725acfc43b321d4b60";
    private const string Aks74u = "57dc2fa62459775949412633";
    private const string Akm = "59d6088586f774275f37482f";
    private const string AksGasBlock = "59d36a0086f7747e673f3946";
    private const string FactoryMagazine = "59d6272486f77466146386ff";
    private const string GoldMagazine = "f622964c9801ad8d68723926";
    private const string Ak55 = "59d625f086f774661516605d";
    private const string GoldWeaponId = "f622964c9801ad8d687238a1";
    private const int GoldPriceMultiplier = 5;

    private sealed record Part(MongoId Id, MongoId Donor, string Asset, string Slot, string Name, string ShortName,
        bool PreserveAttributes = false)
    {
        public bool Gold => Asset.EndsWith("_gold", StringComparison.Ordinal);
    }
    private sealed record Variant(MongoId Id, MongoId Preset, MongoId PresetRoot, MongoId Offer,
        string PresetGroup, string OfferGroup, string SlotGroup, bool Gold, MongoId Magazine, Part[] Parts)
    {
        public string Asset => Gold ? "micro_draco_gold" : "micro_draco";
        public string Name => Gold ? "Micro Draco (Gold)" : "Micro Draco";
    }

    private static readonly Part[] Parts =
    [
        new("f622964c9801ad8d68723901", "57e3dba62459770f0c32322b", "pistol_grip", "mod_pistol_grip", "Micro Draco pistol grip", "Draco grip"),
        new("f622964c9801ad8d68723902", "57dc32dc245977596d4ef3d3", "handguard", "mod_handguard", "Micro Draco wooden handguard", "Draco wood"),
        new("f622964c9801ad8d68723903", "57dc334d245977597164366f", "dust_cover", "mod_reciever", "Micro Draco dust cover", "Draco cover"),
        new("f622964c9801ad8d68723904", "5ac72e895acfc43b321d4bd5", "muzzle", "mod_muzzle", "Micro Draco muzzle device", "Draco muzzle"),
        new("f622964c9801ad8d68723923", "57dc334d245977597164366f", "dust_cover_gold", "mod_reciever", "Micro Draco dust cover (Gold)", "Draco cover (Gold)"),
        new("f622964c9801ad8d68723924", "5ac72e895acfc43b321d4bd5", "muzzle_gold", "mod_muzzle", "Micro Draco muzzle device (Gold)", "Draco muzzle (Gold)"),
        new("f622964c9801ad8d68723925", "5cf54404d7f00c108840b2ef", "mg47_gold", "mod_pistol_grip", "AK KGB MG-47 pistol grip (Gold)", "MG-47 (Gold)", true),
        new(GoldMagazine, Ak55, "ak55_gold", "mod_magazine", "AK 7.62x39 30-round magazine (issued '55 or later) (Gold)", "AK55 (Gold)", true),
    ];

    private static readonly Variant Standard = new(WeaponId, "f622964c9801ad8d68723892", "f622964c9801ad8d68723893",
        "f622964c9801ad8d68723895", "0", "1", "1", false, FactoryMagazine, Parts[..4]);
    private static readonly Variant Gold = new(GoldWeaponId, "f622964c9801ad8d687238a2", "f622964c9801ad8d687238a3",
        "f622964c9801ad8d687238a5", "5", "6", "7", true, GoldMagazine, [Parts[6], Parts[1], Parts[4], Parts[5]]);
    private static readonly Variant[] Variants = [Standard, Gold];

    public Task OnLoadAsync(CancellationToken cancellationToken)
    {
        foreach (var part in Parts)
            RegisterPart(part);
        foreach (var variant in Variants)
            RegisterWeapon(variant);
        AddGoldDisplayItems();
        AddOffers();
        AddToDonorBotPools();
        logger.Success("[Hawks Micro Draco] Registered both Micro Draco finishes and their detachable parts.");
        return Task.CompletedTask;
    }

    private void RegisterWeapon(Variant variant)
    {
        var donor = templates.Items[Donor];
        var (handbookCategory, bodyPrice) = GetDonorHandbook(Donor);
        if (variant.Gold)
            bodyPrice *= GoldPriceMultiplier;
        var result = customItems.CreateItemFromClone(new NewItemFromCloneDetails
        {
            ItemTplToClone = Donor,
            NewId = variant.Id,
            NewItemName = $"weapon_hawks_{variant.Asset}_762x39",
            ParentId = donor.Parent,
            HandbookParentId = handbookCategory,
            HandbookPriceRoubles = bodyPrice,
            FleaPriceRoubles = bodyPrice,
            Locales = Locales(variant.Gold),
        });
        if (!result.Success)
            throw new InvalidOperationException(string.Join(", ", result.Errors));

        var weapon = templates.Items[variant.Id].Properties!;
        weapon.Prefab = weapon.Prefab! with { Path = $"hawks_{variant.Asset}.bundle" };
        if (variant.Gold)
            weapon.BackgroundColor = "violet";
        var magazineSlot = FindSlot(Donor, "mod_magazine") ?? DracoSlots.Magazine();
        var magazineFilter = magazineSlot.Properties!.Filters!.First(filter => filter?.Filter is { Count: > 0 });
        var magazines = CollectAllowed([magazineSlot]);
        magazines.UnionWith([FactoryMagazine, Ak55, GoldMagazine]);
        weapon.Slots =
        [
            magazineSlot with
            {
                Id = variant.Gold ? "f622964c9801ad8d68723974" : magazineSlot.Id,
                Parent = variant.Id,
                Properties = magazineSlot.Properties with { Filters = [magazineFilter with { Filter = magazines }] },
            },
            .. FactorySlots(variant),
        ];
        weapon.DefMagType = variant.Magazine;
        weapon.ConflictingItems = [];
        weapon.CompactHandling = true;
        weapon.Foldable = false;
        weapon.FoldedSlot = string.Empty;
        weapon.Width = 3;
        weapon.Height = 1;
        weapon.ExtraSizeForceAdd = false;
        weapon.WeapFireType = ["single", "fullauto"];
        weapon.Ergonomics = 73;
        weapon.RecoilForceUp = 115;
        weapon.RecoilForceBack = 335;

        globals.ItemPresets[variant.Preset] = new Preset
        {
            Id = variant.Preset, Encyclopedia = variant.Id, Parent = variant.PresetRoot, Type = "Preset",
            Name = variant.Name, ChangeWeaponName = false,
            Items = [new Item { Id = variant.PresetRoot, Template = variant.Id },
                .. FactoryAssembly(variant.PresetRoot, variant.PresetGroup, variant)],
        };
    }

    private void RegisterPart(Part part)
    {
        var source = templates.Items[part.Donor];
        var (handbookCategory, handbookPrice) = GetDonorHandbook(part.Donor);
        // MG-47 and AK55 have stock flea values. The other gold parts follow
        // the prices of their non-gold Draco equivalents.
        var fleaPrice = part.PreserveAttributes ? templates.Prices.GetValueOrDefault(part.Donor, handbookPrice) : handbookPrice;
        var priceMultiplier = part.Gold ? GoldPriceMultiplier : 1;
        var result = customItems.CreateItemFromClone(new NewItemFromCloneDetails
        {
            ItemTplToClone = part.Donor,
            NewId = part.Id,
            NewItemName = $"hawks_draco_{part.Asset}",
            ParentId = source.Parent,
            HandbookParentId = handbookCategory,
            HandbookPriceRoubles = handbookPrice * priceMultiplier,
            FleaPriceRoubles = fleaPrice * priceMultiplier,
            Locales = PartLocales(part),
        });
        if (!result.Success)
            throw new InvalidOperationException(string.Join(", ", result.Errors));

        var properties = templates.Items[part.Id].Properties!;
        properties.Prefab = properties.Prefab! with { Path = $"hawks_draco_{part.Asset}.bundle" };
        if (part.Gold)
            properties.BackgroundColor = "violet";
        if (part.PreserveAttributes)
            return;
        properties.Slots = [];
        properties.ConflictingItems = [];
        properties.ExtraSizeForceAdd = false;
        properties.ExtraSizeLeft = 0;
        properties.ExtraSizeRight = 0;
        properties.ExtraSizeUp = 0;
        properties.ExtraSizeDown = part.Slot == "mod_pistol_grip" ? 1 : 0;
    }

    private IEnumerable<Slot> FactorySlots(Variant variant)
    {
        for (int index = 0; index < variant.Parts.Length; index++)
        {
            var part = variant.Parts[index];
            Slot[] donors = part.Slot switch
            {
                "mod_pistol_grip" => [FindSlot(Aks74u, part.Slot) ?? DracoSlots.Grip()],
                "mod_handguard" => [FindSlot(AksGasBlock, part.Slot) ?? DracoSlots.Attachment(part.Slot, required: true)],
                "mod_reciever" => [FindSlot(Donor, part.Slot) ?? DracoSlots.Attachment(part.Slot, required: false)],
                "mod_muzzle" => [FindSlot(Akm, part.Slot) ?? DracoSlots.AkmMuzzle(),
                    FindSlot(Donor, part.Slot) ?? DracoSlots.Ak104Muzzle()],
                _ => throw new InvalidOperationException(part.Slot),
            };
            var source = donors[0];
            var filters = source.Properties!.Filters!;
            var sourceFilter = filters.FirstOrDefault(filter => filter?.Filter is { Count: > 0 }) ?? filters.First();
            var allowed = Parts.Where(other => other.Slot == part.Slot).Select(other => other.Id).ToHashSet();
            if (part.Slot is not ("mod_reciever" or "mod_handguard"))
                allowed.UnionWith(CollectAllowed(donors));
            yield return source with
            {
                Id = $"f622964c9801ad8d687239{variant.SlotGroup}{index}",
                Parent = variant.Id,
                Properties = source.Properties with { Filters = [sourceFilter with { Filter = allowed }] },
            };
        }
    }

    private Slot? FindSlot(MongoId item, string name) =>
        templates.Items.GetValueOrDefault(item)?.Properties?.Slots?.FirstOrDefault(slot =>
            slot?.Name == name && slot.Properties?.Filters?.Any(filter => filter?.Filter is { Count: > 0 }) == true);

    private static HashSet<MongoId> CollectAllowed(IEnumerable<Slot> slots) =>
        slots.SelectMany(slot => slot.Properties?.Filters ?? [])
            .SelectMany(filter => filter?.Filter ?? []).ToHashSet();

    private (MongoId Category, double Price) GetDonorHandbook(MongoId id)
    {
        var entry = templates.Handbook.Items.FirstOrDefault(item => item.Id == id && item.Price is > 0);
        return entry is { ParentId: { } category, Price: { } price }
            ? (category, price)
            : DracoSlots.StockHandbook(id);
    }

    private void AddGoldDisplayItems()
    {
        MongoId[] hallOfFame = ["63dbd45917fff4dee40fe16e", "65424185a57eea37ed6562e9", "6542435ea57eea37ed6562f0"];
        var goldParts = Parts.Where(part => part.Gold).Select(part => part.Id).ToArray();
        foreach (var shelf in hallOfFame)
        foreach (var slot in templates.Items[shelf].Properties!.Slots!)
        {
            if (slot.Name?.StartsWith("smallTrophies", StringComparison.Ordinal) != true &&
                slot.Name?.StartsWith("bigTrophies", StringComparison.Ordinal) != true)
                continue;
            foreach (var filter in slot.Properties!.Filters!)
                filter.Filter!.UnionWith(goldParts);
        }
    }

    private void AddOffers()
    {
        const string prapor = "54cb50c76803fa8b248b4571";
        const string rubles = "5449016a4bdc2d6f028b456f";
        var assort = traders.GetTrader(prapor)!.Assort;
        foreach (var variant in Variants)
        {
            var bodyPrice = templates.Handbook.Items.Single(item => item.Id == variant.Id).Price ?? 0;
            double magazinePrice = variant.Gold
                ? templates.Handbook.Items.Single(row => row.Id == GoldMagazine).Price!.Value
                : GetDonorHandbook(FactoryMagazine).Price;
            assort.Items.Add(new Item
            {
                Id = variant.Offer, Template = variant.Id, ParentId = "hideout", SlotId = "hideout",
                Upd = new() { UnlimitedCount = true, StackObjectsCount = 999999 },
            });
            assort.Items.AddRange(FactoryAssembly(variant.Offer, variant.OfferGroup, variant));
            var factoryPrice = bodyPrice + magazinePrice;
            if (variant.Gold)
                factoryPrice += variant.Parts.Sum(part => templates.Handbook.Items.Single(row => row.Id == part.Id).Price ?? 0);
            assort.BarterScheme[variant.Offer] = [[new() { Template = rubles, Count = factoryPrice }]];
            assort.LoyalLevelItems[variant.Offer] = 2;
        }
        for (int index = 0; index < Parts.Length; index++)
        {
            var part = Parts[index];
            MongoId id = $"f622964c9801ad8d6872394{index}";
            assort.Items.Add(new Item
            {
                Id = id, Template = part.Id, ParentId = "hideout", SlotId = "hideout",
                Upd = new() { UnlimitedCount = true, StackObjectsCount = 999999 },
            });
            assort.BarterScheme[id] = [[new()
            {
                Template = rubles, Count = templates.Handbook.Items.Single(item => item.Id == part.Id).Price ?? 0,
            }]];
            assort.LoyalLevelItems[id] = 2;
        }
    }

    private void AddToDonorBotPools()
    {
        foreach (var bot in bots.Types.Values)
        {
            var inventory = bot?.BotInventory;
            if (inventory?.Equipment == null || inventory.Mods == null)
                continue;
            bool standardAdded = false;
            bool goldAdded = false;
            foreach (var pool in inventory.Equipment.Values)
            {
                if (!pool.TryGetValue(Donor, out var weight) || weight <= 0)
                    continue;
                var dracoWeight = Math.Max(1, weight / 5);
                if (dracoWeight > 1)
                {
                    pool[GoldWeaponId] = 1;
                    dracoWeight--;
                    goldAdded = true;
                }
                pool[WeaponId] = dracoWeight;
                standardAdded = true;
            }
            foreach (var variant in Variants)
            {
                if (variant.Gold ? !goldAdded : !standardAdded)
                    continue;
                inventory.Mods[variant.Id] = new() { ["mod_magazine"] = [variant.Magazine] };
                foreach (var part in variant.Parts)
                    inventory.Mods[variant.Id][part.Slot] = [part.Id];
            }
        }
    }

    private static IEnumerable<Item> FactoryAssembly(MongoId parent, string group, Variant variant)
    {
        yield return new Item { Id = $"f622964c9801ad8d687239{group}f", Template = variant.Magazine, ParentId = parent, SlotId = "mod_magazine" };
        for (int index = 0; index < variant.Parts.Length; index++)
        {
            var part = variant.Parts[index];
            yield return new Item
            {
                Id = $"f622964c9801ad8d687239{group}{index + 5}", Template = part.Id, ParentId = parent, SlotId = part.Slot,
            };
        }
    }

    private static Dictionary<string, LocaleDetails> PartLocales(Part part)
    {
        var (en, ch, jp) = part.Asset switch
        {
            "pistol_grip" => ("The factory pistol grip for the Micro Draco.",
                ("Micro Draco 原厂手枪握把", "Draco 握把", "Micro Draco 的原厂手枪握把。"),
                ("Micro Draco 純正ピストルグリップ", "Draco グリップ", "Micro Dracoの純正ピストルグリップ。")),
            "handguard" => ("The short factory wooden handguard for the Micro Draco.",
                ("Micro Draco 原厂木制护木", "Draco 木护木", "Micro Draco 的原厂短木护木。"),
                ("Micro Draco 純正木製ハンドガード", "Draco 木製ハンドガード", "Micro Dracoの純正ショート木製ハンドガード。")),
            "dust_cover" => ("The factory dust cover for the Micro Draco.",
                ("Micro Draco 原厂防尘盖", "Draco 防尘盖", "Micro Draco 的原厂防尘盖。"),
                ("Micro Draco 純正ダストカバー", "Draco ダストカバー", "Micro Dracoの純正ダストカバー。")),
            "muzzle" => ("The factory muzzle device for the Micro Draco.",
                ("Micro Draco 原厂枪口装置", "Draco 枪口", "Micro Draco 的原厂枪口装置。"),
                ("Micro Draco 純正マズルデバイス", "Draco マズル", "Micro Dracoの純正マズルデバイス。")),
            "dust_cover_gold" => ("A Micro Draco dust cover with a mirror-polished gold finish.",
                ("Micro Draco 防尘盖（金色）", "Draco 防尘盖（金色）", "采用镜面金色表面处理的 Micro Draco 防尘盖。"),
                ("Micro Draco ダストカバー（ゴールド）", "Draco カバー（ゴールド）", "鏡面仕上げの金色のMicro Draco用ダストカバー。")),
            "muzzle_gold" => ("A Micro Draco muzzle device with a mirror-polished gold finish.",
                ("Micro Draco 枪口装置（金色）", "Draco 枪口（金色）", "采用镜面金色表面处理的 Micro Draco 枪口装置。"),
                ("Micro Draco マズルデバイス（ゴールド）", "Draco マズル（ゴールド）", "鏡面仕上げの金色のMicro Draco用マズルデバイス。")),
            "mg47_gold" => ("The KGB MG-47 AK pistol grip with a mirror-polished gold finish.",
                ("AK KGB MG-47 手枪握把（金色）", "MG-47（金色）", "采用镜面金色表面处理的 KGB MG-47 AK 手枪握把。"),
                ("AK KGB MG-47 ピストルグリップ（ゴールド）", "MG-47（ゴールド）", "鏡面仕上げの金色のKGB MG-47 AK用ピストルグリップ。")),
            "ak55_gold" => ("A 30-round steel AK magazine for 7.62x39 mm cartridges, of the pattern issued from 1955 onward. This variant has a mirror-polished gold finish.",
                ("AK 7.62×39 30 发弹匣（1955 年及以后型，金色）", "AK55（金色）", "1955 年及以后配发的 AK 30 发钢制弹匣，适用 7.62×39 毫米弹药。此版本采用镜面金色表面处理。"),
                ("AK 7.62×39 30連マガジン（1955年以降型・ゴールド）", "AK55（ゴールド）", "1955年以降に支給された型のAK用スチール製30連マガジン。7.62×39 mm弾に対応し、鏡面仕上げの金色を採用している。")),
            _ => throw new InvalidOperationException("Missing Draco part localization: " + part.Asset),
        };
        return new()
        {
            ["en"] = new() { Name = part.Name, ShortName = part.ShortName, Description = en },
            ["ch"] = new() { Name = ch.Item1, ShortName = ch.Item2, Description = ch.Item3 },
            ["jp"] = new() { Name = jp.Item1, ShortName = jp.Item2, Description = jp.Item3 },
        };
    }

    private static Dictionary<string, LocaleDetails> Locales(bool gold) => new()
    {
        ["en"] = new()
        {
            Name = "Century Arms Micro Draco 7.62x39 assault rifle" + (gold ? " (Gold)" : ""),
            ShortName = gold ? "Micro Draco (Gold)" : "Micro Draco",
            Description = "Built in Romania, the MICRO DRACO Pistol is chambered in 7.62x39mm. " +
                "It is the smallest AK in the Century Arms lineup, with a 6.25-inch barrel, wooden handguards and an unloaded weight of 4.85 pounds. " +
                "Century Arms supplies the original with a 30-round US Palm magazine." +
                (gold ? " This variant has a custom gold finish." : ""),
        },
        ["ch"] = new()
        {
            Name = "Century Arms Micro Draco 7.62×39 突击步枪" + (gold ? "（金色）" : ""),
            ShortName = gold ? "Micro Draco（金色）" : "Micro Draco",
            Description = "Micro Draco 手枪产自罗马尼亚，使用 7.62×39 毫米弹药。它是 Century Arms 旗下最小的 AK 型号，" +
                "配备 6.25 英寸枪管和木制护木，空枪重 4.85 磅。原品随附一个 30 发 US Palm 弹匣。" +
                (gold ? " 此版本采用定制金色表面处理。" : ""),
        },
        ["jp"] = new()
        {
            Name = "Century Arms Micro Draco 7.62×39 アサルトライフル" + (gold ? "（ゴールド）" : ""),
            ShortName = gold ? "Micro Draco（ゴールド）" : "Micro Draco",
            Description = "ルーマニア製のMicro Dracoピストルは、7.62×39 mm弾を使用する。Century ArmsのAKシリーズで最も小型のモデルで、" +
                "6.25インチの銃身と木製ハンドガードを備え、未装填時の重量は4.85ポンド。実製品にはUS Palm製の30連マガジンが付属する。" +
                (gold ? " このモデルには金色のカスタム仕上げが施されている。" : ""),
        },
    };
}
