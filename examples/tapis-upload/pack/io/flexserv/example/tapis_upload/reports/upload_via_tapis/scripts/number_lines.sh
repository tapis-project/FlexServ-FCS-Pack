#!/bin/bash
python3 - <<'PY'
import json
import os

text = json.loads(os.environ["FCS_INPUT_JSON"])["text"]
lines = text.splitlines(keepends=True)
numbered = "".join([f"{index}\t{line}" for index, line in enumerate(lines, 1)])
print(json.dumps({"text": numbered}))
PY
