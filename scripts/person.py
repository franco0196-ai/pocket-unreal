"""Makes one MetaHuman without the cloud sign-in: a preset person, its own skin made on this machine, then files out."""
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


S = {}


def begin():
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    reg.scan_paths_synchronous(["/MetaHumanCharacter"], True)
    found = [str(a.package_name) for a in reg.get_assets_by_path("/MetaHumanCharacter/Optional/Presets", True)]
    open(OUT + "/presets.txt", "w").write("\n".join(found))
    say("ready-made people:", len(found))
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    if found:
        unreal.EditorAssetLibrary.duplicate_asset(found[0], "/Game/Person")
        c = unreal.load_asset("/Game/Person")
    else:
        c = unreal.AssetToolsHelpers.get_asset_tools().create_asset("Person", "/Game", unreal.MetaHumanCharacter, unreal.MetaHumanCharacterFactoryNew())
    say("open for editing:", sub.try_add_object_to_edit(c))
    S.update(sub=sub, c=c)


def rig():
    dna = unreal.Paths.convert_relative_path_to_full(unreal.Paths.engine_plugins_dir()) + "MetaHuman/MetaHumanCoreTechLib/Content/ArchetypeDNA/SKM_Face.dna"
    p = unreal.ImportFromDNAParams()
    for k, v in (("import_whole_rig", True), ("b_import_whole_rig", True)):
        try:
            p.set_editor_property(k, v)
        except Exception:
            pass
    say("stand-in face rig:", S["sub"].import_from_face_dna(S["c"], dna, p))
    S["c"].set_editor_property("has_high_resolution_textures", True)


def build():
    p = unreal.MetaHumanCharacterEditorBuildParameters()
    p.set_editor_property("absolute_build_path", "/Game/Built")
    S["sub"].build_meta_human(S["c"], p)
    say("built")


def files():
    n = 0
    for path in unreal.EditorAssetLibrary.list_assets("/Game", True):
        a = unreal.load_asset(path)
        ext = "fbx" if isinstance(a, (unreal.SkeletalMesh, unreal.StaticMesh)) else "tga" if isinstance(a, unreal.Texture2D) else None
        if not ext:
            continue
        t = unreal.AssetExportTask()
        t.set_editor_property("object", a)
        t.set_editor_property("filename", f"{OUT}/files/{a.get_name()}.{ext}")
        for k, v in (("automated", True), ("prompt", False), ("replace_identical", True)):
            t.set_editor_property(k, v)
        n += bool(unreal.Exporter.run_asset_export_task(t))
    say("files saved:", n)


# Unreal needs to keep ticking between steps, because the skin is worked out in the background.
STEPS = [api, begin, rig, build, files]
state = {"i": 0, "wait": 120}


def tick(dt):
    if state["wait"] > 0:
        state["wait"] -= 1
        return
    if state["i"] >= len(STEPS):
        unreal.unregister_slate_post_tick_callback(handle)
        say("done")
        unreal.SystemLibrary.quit_editor()
        return
    f = STEPS[state["i"]]
    state["i"] += 1
    state["wait"] = 200
    try:
        say("step", f.__name__)
        f()
    except Exception as e:
        say("problem in", f.__name__, type(e).__name__)
        open(f"{OUT}/problem-{f.__name__}.txt", "w").write(traceback.format_exc())


handle = unreal.register_slate_post_tick_callback(tick)
