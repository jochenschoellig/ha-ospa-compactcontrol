# Vendored files

`ospa-compactcontrol-api/` is a pinned copy of files from the
[Ospa-CompactControl Web S API repository](https://github.com/jochenschoellig/ospa-compactcontrol-api) (MIT), the single
source of truth for the controller. `VERSION` names the release and commit. Do not edit these files: fix the API
repository, release it, then run

```sh
python3 scripts/sync_api.py --api <path to a clone of the API repository> --ref vX.Y.Z
```

which copies the files and regenerates `custom_components/ospa_compactcontrol/ospa/datapoints.py`.

| File | Used for |
|---|---|
| `spec/datapoints.json` | The generated datapoint module: German names, English keys (entity keys), types, units |
| `simulator/ospa_simulator.py` | The controller in tests (`tests/conftest.py`) |
| `examples/messages/*.jsonl` | Recorded messages as test fixtures |
