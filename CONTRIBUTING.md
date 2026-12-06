# Contributing to RbxAssetCheck

The goal is to make saved Roblox asset references easier to inspect without uploading a project or changing its contents. Small, well-explained fixes are welcome.

## Useful contributions

- A minimal XML example that reproduces an incorrect or missing finding.
- Support for a verified asset-bearing property or serialization form.
- Better messages that help a creator find and understand a reference.
- Improvements to report accessibility or the German quick-start guide.
- Regression tests for an actual parsing, classification, or reporting bug.

Avoid broad rewrites or adding dependencies without first explaining the concrete problem they solve. The runtime currently uses only Python's standard library.

## Set up

Use Python 3.10 or newer. From the project root:

```sh
python -m rbx_asset_check examples/demo.rbxlx
python -m unittest discover -s tests -v
```

The module works directly from the source folder. If you also want the `rbx-asset-check` command, install the package in your own virtual environment with `python -m pip install .`.

## Report a problem

Include:

1. The tool version and Python version.
2. The command you ran and its relevant output.
3. What happened and what you expected.
4. A minimal `.rbxlx` or `.rbxmx` example, when you can share one.

Prefer a newly created small reproduction over a complete game export. Remove private names, scripts, credentials, and unrelated assets. XML fixtures should be original, redistributable examples; there is no need to include real asset files.

For a classification change, include a link to the relevant Roblox documentation or a reproducible Studio export. Document the distinction between a syntactically suspicious reference and an asset that cannot actually load.

## Make a change

Keep the change focused on one problem. Add a regression test when behavior changes, and update the documentation if the CLI or output changes. Run the existing tests before submitting a patch or pull request.

Please preserve these behaviors:

- Input files are read-only and scanning makes no network requests.
- IDs remain strings in JSON, including very large numeric IDs.
- Reused IDs are inventory entries, not errors by themselves.
- Explicitly empty fields remain distinguishable from properties that were never serialized.
- User-supplied names and values are escaped in HTML reports.
- Unfamiliar content is reported honestly instead of silently labeled valid or broken.
- Existing consumers can identify the JSON schema version.

In the change description, explain the behavior you implemented and the checks you ran.

## License

By contributing, you agree that your contribution may be distributed under this project's [MIT license](LICENSE). Only submit material you have the right to share.
