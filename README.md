# RbxAssetCheck

**An offline asset-reference audit for Roblox XML exports.**

RbxAssetCheck helps Roblox creators review the animation, sound, image, mesh, and effect references saved in a place or model. It lists where each reference appears, highlights suspicious values, and groups repeated asset IDs into a reusable inventory.

**Version 0.1.0 (alpha) · Python 3.10+ · MIT · No third-party runtime dependencies**

[Deutsche Kurzanleitung](docs/QUICKSTART_DE.md)

## Try the included example

Download or copy this project, open a terminal in its root folder, and run:

```sh
python -m rbx_asset_check examples/demo.rbxlx --format html --output report.html
```

Open `report.html` in your browser. The demo intentionally contains suspicious and malformed references so you can see the different findings. Its asset IDs are test data; their availability on Roblox has not been checked.

You can run the package directly from this folder. Installing it is optional:

```sh
python -m pip install .
rbx-asset-check examples/clean.rbxmx
```

On Windows, use `py` in place of `python` if that is how your Python installation is launched.

## What it checks

- Asset references stored in XML `Content` and `ContentId` properties, including legacy and current URI representations.
- Known asset properties serialized as strings, such as animation and sound IDs.
- Malformed `rbxassetid://` values, zero placeholders, surrounding whitespace, temporary references, and unrecognized formats.
- Explicitly empty references, reported as information because they may be intentional or filled at runtime.
- Reused numeric asset IDs, with a list of the objects and properties that use them.

Each finding includes the input file, instance path, class, property, original value, and an explanation. The tool preserves numeric asset IDs as strings in JSON to avoid losing precision.

Instance paths use `/` between object names. A literal `/` inside a name is shown as `~1`, and a literal `~` as `~0`.

Repeated IDs are normal asset reuse and are not findings by themselves.

## Export your place or model

For a place, use Studio's **File → Save to File** or **Download a Copy** option and choose the XML place format, **`.rbxlx`**. Roblox documents the distinction between XML `.rbxlx` and binary `.rbxl` in its [place-file guide](https://create.roblox.com/docs/projects/place-files).

For a model, right-click the object in Explorer, choose **Save to File**, and select **`.rbxmx`**. Roblox also describes this workflow in its [partially managed Rojo guide](https://create.roblox.com/docs/projects/rojo/partially-managed).

The audit reads the saved copy. It does not connect to your running Studio session or edit the input file.

## Usage

### Read a report in the terminal

```sh
python -m rbx_asset_check "My Game.rbxlx"
```

### Save an HTML report

```sh
python -m rbx_asset_check "My Game.rbxlx" --format html --output asset-report.html
```

The HTML report is self-contained and can be opened locally. Share it only if you are comfortable sharing the file paths, instance names, and asset references it contains.

### Produce JSON for other tools

```sh
python -m rbx_asset_check "My Game.rbxlx" --format json --output asset-report.json
```

### Scan several files or a folder

```sh
python -m rbx_asset_check place.rbxlx model.rbxmx
python -m rbx_asset_check ./exports --format html --output all-assets.html
```

Folder scans discover `.rbxlx` and `.rbxmx` files recursively. Explicit binary `.rbxl` and `.rbxm` inputs are rejected with an export-format explanation.

### Use a failure threshold

```sh
python -m rbx_asset_check ./exports --fail-on error
python -m rbx_asset_check ./exports --format json --output audit.json --fail-on warning
```

`--fail-on error` fails on error findings. `--fail-on warning` fails on warning or error findings. The default, `--fail-on never`, still reports all findings but does not fail merely because a finding exists.

Run `python -m rbx_asset_check --help` for the available options.

## Understand the result

| Level | Meaning | Example |
| --- | --- | --- |
| Error | A recognized reference has malformed syntax. | `rbxassetid://not-a-number` |
| Warning | A value deserves review in its project context. | A zero placeholder, a temporary reference, or surrounding whitespace |
| Info | A reference needs context or cannot be evaluated fully offline. | An explicitly empty value or an opaque HTTP reference |

A warning is a review prompt. It does not prove that Roblox will fail to load the asset. Likewise, a clean report does not prove that the asset is available or usable by your experience.

The scanner recognizes Roblox's documented URI families, including `rbxassetid`, `rbxasset`, `rbxthumb`, `rbxgameasset`, `rbxhttp`, and `rbxtemp`. Built-in content and game-scoped names are preserved separately from numeric asset IDs. Thumbnail IDs are not included in the numeric asset inventory: depending on the thumbnail type, they can identify users, games, groups, or other objects. See Roblox's [asset URI documentation](https://create.roblox.com/docs/projects/assets).

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | The command completed without an input/output error, and the selected finding threshold was not reached. |
| `1` | Findings reached the selected `--fail-on` threshold. |
| `2` | A command-line, input, parsing, or output error occurred. |

When a batch contains unreadable or malformed inputs, inspect the reported input errors as well as findings from the files that could be scanned. An input error takes priority over a finding threshold.

### JSON structure

JSON reports use `schema_version: 1` and contain:

- `tool`: the tool name and version.
- `summary`: counts of scanned files, instances, references, unique numeric asset IDs, and findings by severity.
- `files`: each scanned file, its references, and its findings.
- `errors`: input paths that could not be scanned and the corresponding messages.
- `assets`: numeric asset IDs grouped with their uses.

Consumers should tolerate additional fields in future releases and check `schema_version` before relying on a particular layout.

## Scope and limits

RbxAssetCheck 0.1.0 is a **static reference audit**, not an asset-download or runtime test.

It does not check Roblox's servers for asset existence, moderation status, ownership, permissions, or asset type. It does not execute Lua, scan scripts for dynamically constructed IDs, or infer references that were not saved as supported XML properties. Object-backed `Content` and unfamiliar serialized representations are retained for review rather than treated as verified numeric assets.

The current release accepts XML place and model exports. It does not decode binary `.rbxl`/`.rbxm` files, archives, or live Studio data. Parsing rejects DTD declarations. Treat the results as an aid to reviewing your exported project, and verify any changes in Studio yourself.

The XML tree and report are kept in memory, so memory use grows with export size. This release has no streaming parser.

Scanning makes no network requests and requires no Roblox login, GitHub login, or API key. It leaves source files unchanged. An output path that would overwrite a scanned input is refused.

## Develop and contribute

From the project root:

```sh
python -m unittest discover -s tests -v
```

Useful contributions include small reproduction fixtures, verified support for additional asset-bearing properties, clearer explanations, and fixes for cases where a valid reference is reported incorrectly. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Format references

- [Roblox: Assets and asset URIs](https://create.roblox.com/docs/projects/assets)
- [Roblox: Place files](https://create.roblox.com/docs/projects/place-files)
- [Roblox: Partially managed Rojo](https://create.roblox.com/docs/projects/rojo/partially-managed)
- [rbx-dom: Roblox XML format](https://github.com/rojo-rbx/rbx-dom/blob/master/docs/xml.md), a reference maintained by the rbx-dom project, including the distinction between modern `Content` and legacy `ContentId` serialization.

## License

[MIT](LICENSE). RbxAssetCheck is an independent project and is not affiliated with Roblox Corporation.
