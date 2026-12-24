# `refmuse-cli`

Pure Python 3.10+ standard-library CLI for the public [RefMuse](https://refmuse.com/agents) game art, cinema still, PBR material, 60fps animation, and VFX/shader reference library. Zero third-party dependencies, zero Base64 output.

## Install

```bash
pip install ./packages/refmuse-cli
# Or run directly without installing:
PYTHONPATH=packages/refmuse-cli/src python -m refmuse_cli health
```

## Usage (Zero API Key Required)

```bash
refmuse health
refmuse verticals
refmuse search "cyberpunk rain" --vertical game_art --limit 3
refmuse search "stone" --vertical pbr_material --limit 3 --json
refmuse detail <asset_id> --json
refmuse download <asset_id> --out ./.refmuse_refs --variant preview
```

Optional Pro token (`$6.90/mo`, see [refmuse.com/pricing](https://refmuse.com/pricing)):

```bash
export REFMUSE_API_TOKEN="your-refmuse-token"
refmuse download <pbr_asset_id> --out ./textures --variant maps --res 2k --channels albedo,normal,roughness,ao,height
```
