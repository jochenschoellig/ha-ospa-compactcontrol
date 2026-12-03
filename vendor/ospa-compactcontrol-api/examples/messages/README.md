# Example messages

WebSocket frames as [JSON Lines](https://jsonlines.org): one frame per line, as seen by a client.

```json
{"t": 0.022, "dir": "in", "data": "{\"accessAllowed\":true}"}
```

- `t`: seconds since the start of the example
- `dir`: `in` = from the controller, `out` = from the client
- `data`: the text frame exactly as sent, as a string (keep it a string: number formatting such as `7.10` or `5.0`
  is part of the example)

| File | Content | Source |
|---|---|---|
| [`login.jsonl`](login.jsonl) | Challenge, answer (empty password), login result, the full state in two messages, a heartbeat | Recorded; the challenge replaced by the one of the test vectors |
| [`target-temperature.jsonl`](target-temperature.jsonl) | Setting the target temperature and back, with confirmations | Observed values and timings |
| [`light.jsonl`](light.jsonl) | Light on, selecting scene 4, light off | Observed messages; timings approximate |
| [`light-scene-edit.jsonl`](light-scene-edit.jsonl) | Get scene 2, preview a color, cancel | Observed values and timings |
| [`pump-start-stop.jsonl`](pump-start-stop.jsonl) | Filter pump temporarily on, the first water values, temporarily off | Observed sequence; the values after the first one are illustrative, the stop message shortened |
| [`cover.jsonl`](cover.jsonl) | Open, open again (stops the cover), the web app's stop frame (does not stop it) | Observed reports; timings illustrative |

`python3 tools/generate.py --check` verifies that every datapoint in these files is documented and has the
documented type. The [simulator](../../simulator/) replays the full state from `login.jsonl`.
