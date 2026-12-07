"""Add a trained model to the picker without a redeploy:

    python -m app.ml.serving.publish --id extended --name Extended --description "More endpoints" \
        --quantum hqnn-ext v2027... --classical hqnn-ext-classical v2027... --beta

Run it where the model files are, with the app's storage settings. Every server picks it up within a minute."""

from __future__ import annotations

import argparse
import asyncio
import json

from app.clients.storage import get_storage
from app.ml.model_store import PREFIX, push_version
from app.ml.serving import catalog
from app.ml.serving.sync import CATALOG, publish_pointer


async def publish(args: argparse.Namespace) -> None:
    storage, root = get_storage(), catalog.registry_root()
    for pair in (args.quantum, args.classical):
        if pair:
            name, version = pair
            if not (root / name / version).is_dir():
                raise SystemExit(f"no such model version: {root / name / version}")
            await push_version(storage, root, name, version)
            await publish_pointer(storage, name, version)
    if args.id == catalog.DEFAULT_ID:
        return  # the standard model needs no catalog entry
    key = PREFIX + CATALOG
    entries = json.loads(await storage.get(key)) if await storage.exists(key) else []
    entry = {"id": args.id, "name": args.name, "description": args.description, "quantum": args.quantum[0],
             "classical": args.classical[0] if args.classical else None, "beta": args.beta}  # fmt: skip
    entries = [e for e in entries if e.get("id") != args.id] + [entry]
    await storage.put(key, json.dumps(entries, indent=2).encode(), "application/json")
    print(f"published {args.id}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--id", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--description", default="")
    p.add_argument("--quantum", nargs=2, metavar=("REGISTRY", "VERSION"), required=True)
    p.add_argument("--classical", nargs=2, metavar=("REGISTRY", "VERSION"))
    p.add_argument("--beta", action="store_true")
    asyncio.run(publish(p.parse_args()))


if __name__ == "__main__":
    main()
