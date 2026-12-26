"""Saves ready-made MetaHumans as plain files, with no cloud sign-in: shape as FBX text, skin as PNG, plus hair and shorts.

Unreal must keep ticking between steps, because the skin is worked out in the background, so every step is a generator
that yields the number of ticks to wait."""
import os, time, traceback
import unreal

OUT = os.environ["PERSON_OUT"]
PEOPLE = os.environ["PEOPLE"].split(",")
HAIR = os.environ["HAIR"].split(",")
LIB = unreal.EditorAssetLibrary
SUB = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
T0 = time.time()


def say(*a):
    line = f"{time.time() - T0:6.0f}s " + " ".join(str(x) for x in a)
    unreal.log("PERSON: " + line)
    with open(OUT + "/steps.txt", "a") as f:
        f.write(line[:180] + "\n")


def note(path, text):
    os.makedirs(os.path.dirname(f"{OUT}/{path}"), exist_ok=True)
    open(f"{OUT}/{path}", "w").write(str(text))


def attempt(what, f):
    try:
        return f()
    except Exception as e:
        say("problem:", what, type(e).__name__)
        note(f"problems/{what}.txt", traceback.format_exc())


def export(asset, folder, name=None):
    """One asset to disk. True if a file was written."""
    picture = isinstance(asset, unreal.Texture2D)
    file = f"{OUT}/{folder}/{name or asset.get_name()}.{'png' if picture else 'fbx'}"
    os.makedirs(os.path.dirname(file), exist_ok=True)
    t = unreal.AssetExportTask()
    t.set_editor_properties({"object": asset, "filename": file, "automated": True, "prompt": False, "replace_identical": True})
    if not picture:
        o = unreal.FbxExportOption()
        o.set_editor_properties({"ascii": True, "level_of_detail": False, "collision": False})
        t.set_editor_property("options", o)
    unreal.Exporter.run_asset_export_task(t)
    return os.path.exists(file)


def extras():
    """Hair, eyebrows, eyes, body skin and shorts that come with MetaHuman Creator."""
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    reg.scan_paths_synchronous(["/MetaHumanCharacter"], True)
    n = 0
    for a in reg.get_assets_by_path("/MetaHumanCharacter", True):
        p, kind = str(a.package_name), str(a.asset_class_path.asset_name)
        if kind not in ("Texture2D", "StaticMesh", "SkeletalMesh"):
            continue
        parts = p.split("/")
        hair = "GroomAssets" in p and parts[-2] in HAIR and ("CardsAtlas" in p or p.endswith("CardsMesh_Group0_LOD0") or p.endswith("CardsMesh_Group0_LOD1"))
        want = hair or "/Thumbnails/Hair/Hair_S" in p or "/Eye/Textures/T_" in p or "/Textures/Eyelashes/" in p \
            or (p.endswith("_Body_BC") or p.endswith("_Chest_BC")) or ("DefaultGarment" in p and "Short" in p)
        if want:
            n += bool(attempt("extra-" + parts[-1], lambda: export(unreal.load_asset(p), "extras/" + parts[-2])))
    say("extra files:", n)
    yield 5


def person(name):
    path = "/Game/" + name
    LIB.duplicate_asset("/MetaHumanCharacter/Optional/Presets/" + name, path)
    c = unreal.load_asset(path)
    if not SUB.try_add_object_to_edit(c):
        say(name, "could not be opened")
        return
    yield 30
    note(f"{name}/skin.txt", c.get_editor_property("skin_settings").export_text())
    attempt(name + "-eyes", lambda: note(f"{name}/eyes.txt", c.get_editor_property("eyes_settings").export_text()))
    attempt(name + "-body", lambda: note(f"{name}/body.txt", "\n".join(b.export_text() for b in SUB.get_body_constraints(c))))
    attempt(name + "-wardrobe", lambda: note(f"{name}/wardrobe.txt", SUB.get_preview_collection(c).get_editor_property("default_instance").export_text()))

    def shape():
        p = unreal.MetaHumanGeometryExportParams()
        p.set_editor_properties({"project_path": f"/Game/Shape/{name}", "head_skeletal_mesh": True, "body_skeletal_mesh": True, "full_body_skeletal_mesh": True})
        unreal.MetaHumanCharacterExportBlueprintLibrary.export_geometry(c, p)
        return sum(export(unreal.load_asset(a), name) for a in LIB.list_assets(f"/Game/Shape/{name}", True)
                   if isinstance(unreal.load_asset(a), unreal.SkeletalMesh))
    say(name, "shapes:", attempt(name + "-shape", shape))
    yield 10

    attempt(name + "-synth", lambda: SUB.commit_skin_settings(c, c.get_editor_property("skin_settings")))
    yield 150

    def skins():
        n = 0
        for prop in ("synthesized_face_textures", "body_textures"):
            for k, t in dict(c.get_editor_property(prop)).items():
                n += bool(t and attempt(f"{name}-{prop}-{k.name}", lambda: export(t, name, f"{prop.split('_')[0]}-{k.name}")))
        return n
    say(name, "skin pictures:", attempt(name + "-skins", skins))

    def materials():
        c.set_editor_property("has_high_resolution_textures", True)
        p = unreal.MetaHumanMaterialsExportParams()
        p.set_editor_property("project_path", f"/Game/Mat/{name}")
        unreal.MetaHumanCharacterExportBlueprintLibrary.export_materials(c, p)
        found = LIB.list_assets(f"/Game/Mat/{name}", True)
        note(f"{name}/materials.txt", "\n".join(found))
        return sum(export(unreal.load_asset(a), name + "/mat") for a in found if isinstance(unreal.load_asset(a), unreal.Texture2D))
    if name == PEOPLE[0]:
        say(name, "material pictures:", attempt(name + "-materials", materials))
    SUB.remove_object_to_edit(c)
    yield 10


def everything():
    yield 60
    for name in PEOPLE:
        yield from person(name)
    yield from extras()


work = everything()
state = {"wait": 0}


def tick(dt):
    if state["wait"] > 0:
        state["wait"] -= 1
        return
    try:
        state["wait"] = next(work)
    except BaseException as e:
        if not isinstance(e, StopIteration):
            say("stopped by", type(e).__name__)
            note("problems/stopped.txt", traceback.format_exc())
        unreal.unregister_slate_post_tick_callback(handle)
        say("done")
        unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(tick)
say("started")
