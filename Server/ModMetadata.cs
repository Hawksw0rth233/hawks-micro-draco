using SPTarkov.Server.Core.Models.Spt.Mod;

namespace Hawks.MicroDraco;

public record ModMetadata : IModMetadata
{
    public string ModGuid { get; init; } = "team.aminus.micro-draco";
    public string Name { get; init; } = "Hawks's Micro Draco";
    public string Author { get; init; } = "Hawks";
    public List<string>? Contributors { get; init; }
    public SemanticVersioning.Version Version { get; init; } = new("0.1.2");
    public SemanticVersioning.Range SptVersion { get; init; } = new("~4.1.6");
    public List<string>? Incompatibilities { get; init; }
    public Dictionary<string, SemanticVersioning.Range>? ModDependencies { get; init; }
    public string? Url { get; init; } = "https://github.com/Hawksw0rth233/hawks-micro-draco";
    public string License { get; init; } = "Source and third-party assets retain their respective rights";
    public bool HasPrepatcher { get; init; } = false;
}
