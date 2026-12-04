# Hawks's Micro Draco

Adds the Micro Draco and a gold variant to SPT 4.1.6. Prapor sells both factory builds at loyalty level II. The mod includes detachable Draco parts, a gold MG-47 grip, a gold AK55 magazine, and English, Simplified Chinese, and Japanese item text.

## Installation

Extract the release ZIP into your SPT 4.1.6 directory. It contains the server mod and its asset bundles. Restart the SPT server and client after installing.

## Source

Build the server project with .NET 10 and set `SptRuntime` to your local `SPT_Runtime` directory.

```powershell
dotnet build Server/Hawks.MicroDraco.csproj -c Release -p:SptRuntime="X:/SPT 4.1.6/SPT_Runtime"
```

The asset build uses Blender, Unity 2022.3.43f1, UnityPy, NumPy, SciPy, and Pillow. The scripts take the separately sourced Draco mesh and material maps, and use the assets from your local SPT installation. The source repository provides the build scripts. The installation bundles are available from Releases.

Third-party artwork and game assets remain subject to their respective terms.
