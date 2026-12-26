"""Writes down which MetaHuman tools and people this Unreal has."""
import json, os, traceback
import unreal

OUT = os.environ["PERSON_OUT"]


def say(*a):
    line = " ".join(str(x) for x in a)
    unreal.log("PERSON: " + line)
    with open(OUT + "/steps.txt", "a") as f:
        f.write(line[:180] + "\n")


def api():
    names = [n for n in dir(unreal) if "MetaHuman" in n]
    d = {n: [m for m in dir(getattr(unreal, n)) if not m.startswith("_")] for n in names}
    json.dump(d, open(OUT + "/api.json", "w"), indent=1)
    docs = {}
    for n in names:
        if "Subsystem" in n or "Export" in n or "BuildParameters" in n:
            docs[n] = {m: str(getattr(getattr(unreal, n), m).__doc__) for m in d[n]}
    json.dump(docs, open(OUT + "/api-docs.json", "w"), indent=1)
    say("tools listed:", len(names))


def people():
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    reg.scan_paths_synchronous(["/MetaHumanCharacter"], True)
    found = [f"{a.asset_class_path.asset_name} {a.package_name}" for a in reg.get_assets_by_path("/MetaHumanCharacter", True)]
    open(OUT + "/content.txt", "w").write("\n".join(found))
    say("content listed:", len(found))


for f in (api, people):
    try:
        f()
    except Exception:
        say("problem in", f.__name__)
        open(f"{OUT}/problem-{f.__name__}.txt", "w").write(traceback.format_exc())
