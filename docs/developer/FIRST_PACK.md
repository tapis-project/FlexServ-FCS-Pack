# Build your first FCS pack

Build a pack that answers `org.example.greeting.catalog.greet({})` with `{"message":"Hello from FCS"}`. This example uses the same native JSON reader as the shipped Cluster pack. The greeting lives in the signed payload and the tool needs an empty permission ceiling. [Cluster tool](../../packs/workbench-cluster/io/flexserv/ui/cluster/catalog/views/tool.yaml)

Run the blocks in order in **one shell** from the FlexServ-FCS-Pack checkout. Use Python 3 with PyYAML, and set `FCS` to the absolute path of the binary you want to target. With an adjacent FlexServ-FCS checkout you can build it by running `cargo build --locked --bin fcs` in that checkout.

## Create the namespace and toolset

```sh
FCS=${FCS:-"$PWD/../FlexServ-FCS/target/debug/fcs"}
"$FCS" --version
lab=$(mktemp -d)
root="$lab/source/greeting"
ns="$root/org/example/greeting"
tool="$ns/catalog/greet"
mkdir -p "$tool"

cat > "$ns/pack.yaml" <<'YAML'
apiVersion: fcs.flexserv.tacc/v2
kind: Pack
id: org.example.greeting
version: 1.0.0
publisher: Example
files: {}
YAML

cat > "$ns/catalog/toolset.yaml" <<'YAML'
apiVersion: fcs.flexserv.tacc/v2
kind: Toolset
metadata:
  version: 1.0.0
  description: Read greetings bundled with this pack.
spec:
  uses_sets: {}
runtime:
  visible: true
  requires: {}
YAML
```

`root` is the directory you pass to the packager. Its namespace subdirectory owns `pack.yaml`. Under that namespace, `catalog/toolset.yaml` and `catalog/greet/tool.yaml` give the tool its ID. Moving either directory changes the public name callers use.

### Read the inventory

| Required field in `pack.yaml` | Meaning |
| --- | --- |
| `apiVersion` | The pack reader's format identifier, exactly `fcs.flexserv.tacc/v2`. |
| `kind` | The document discriminator, exactly `Pack`. |
| `id` | The dotted namespace corresponding to the directory that contains this inventory. |
| `version` | The semantic version of the released pack. Plan a major release for breaking public tool contracts. Individual tools also declare their own versions. |
| `publisher` | The name the site associates with the publisher's verification key. Use your own publisher for independently released packs. |
| `files` | Paths relative to the namespace mapped to 64 lowercase hexadecimal SHA-256 digests. The packaging command below generates this map from the payload. The inventory itself and its detached signature are handled separately. |

The runtime checks the document's structure and the bytes the release actually contains. [Inventory schema](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/schemas/fcs-pack.v2.schema.json) · [Packager](../../scripts/package_pack.py)

## Define the call

```sh
cat > "$tool/tool.yaml" <<'YAML'
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata:
  version: 1.0.0
  description: Return the greeting bundled with this release.
spec:
  input: {type: object, additionalProperties: false}
  output:
    type: object
    required: [message]
    properties:
      message: {type: string}
    additionalProperties: false
runtime:
  visible: true
  idempotency: idempotent
  requires: {}
steps:
  - id: read
    kind: call
    tool: io.tapis.ops.read_json@2
    input: {path: greeting.json}
result: ${{steps.read}}
YAML
printf '%s\n' '{"message":"Hello from FCS"}' > "$tool/greeting.json"
```

The `@2` reference selects the dependency's major version. FCS resolves it against the target binary when it compiles the pack. To inspect the available native implementations for your next tool, run `"$FCS" export native-contracts`. [Tool definition reference](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/TOOL_DEFINITION.md)

## Build and compare the source and ZIP

```sh
python3 scripts/package_pack.py "$root" --refresh
python3 scripts/package_pack.py "$root"
python3 scripts/package_pack.py "$root" "$lab/greeting.zip"

"$FCS" pack lint "$root" --allow-unsigned --format json > "$lab/source.json"
"$FCS" pack lint "$lab/greeting.zip" --allow-unsigned --format json > "$lab/archive.json"
python3 - "$lab/source.json" "$lab/archive.json" <<'PY'
import json, sys
from pathlib import Path
source, archive = [json.loads(Path(p).read_text()) for p in sys.argv[1:]]
assert source["manifest_hash"] == archive["manifest_hash"]
assert [p["id"] for p in archive["packs"]] == ["org.example.greeting"]
print("Matching manifest:", archive["manifest_hash"])
PY
"$FCS" tools show org.example.greeting.catalog.greet --pack "$lab/greeting.zip" --allow-unsigned
```

The inventory check prints `ok`. Inspect the displayed input and output schemas. Edit `greeting.json` and rerun the inventory check before refreshing to see a stale inventory rejected. Restore the greeting and refresh before continuing.

Keep this shell open to sign the ZIP and make an authenticated call. To give this same pack a runtime skill and two NativeShell tabs, add their files before signing. [Add a runtime skill](RUNTIME_SKILLS.md) · [Build the greeting Workbench](GREETING_WORKBENCH.md) · [Sign and test your pack](QUALIFY_A_PACK.md)
