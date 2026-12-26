"""Saves ready-made MetaHumans as plain files, with no cloud sign-in: shape as FBX text, skin as PNG, plus hair and shorts.

Unreal must keep ticking between steps, because the skin is worked out in the background, so every step is a generator
that yields the number of ticks to wait."""
import array, os, shutil, time, traceback
import unreal

OUT = os.environ["PERSON_OUT"]
PEOPLE = os.environ["PEOPLE"].split(",")
# label, muscularity (-2.3 to 2.3), fat (-2.75 to 2.75)
BODIES = [("-a", 0.6, -1.3), ("-b", 1.0, -1.5), ("-c", 1.4, -1.6)]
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
        o.set_editor_properties({"ascii": True, "level_of_detail": False, "collision": False, "export_morph_targets": False})
        t.set_editor_property("options", o)
    unreal.Exporter.run_asset_export_task(t)
    return os.path.exists(file)


def find(method):
    """The engine's helper classes change names between versions, so look one up by what it can do."""
    for n in dir(unreal):
        c = getattr(unreal, n)
        if hasattr(c, method):
            return c
    raise LookupError(method)


SIZE = 1024
GRID = {}


def pixels(texture, file):
    """A picture that only lives in memory has no PNG export, so read its colours one by one: SIZE x SIZE RGBA, 16-bit linear."""
    sampler, lists = find("sample_texture2d_at_uv_positions"), find("convert_array_to_uv_list")
    if not GRID:
        note("notes/sampler.txt", sampler.sample_texture2d_at_uv_positions.__doc__)
        GRID["rows"] = [lists.convert_array_to_uv_list([unreal.Vector2D((x + 0.5) / SIZE, (y + 0.5) / SIZE) for y in range(r, r + 64) for x in range(SIZE)])
                        for r in range(0, SIZE, 64)]
    out = array.array("H")
    for uv in GRID["rows"]:
        got = sampler.sample_texture2d_at_uv_positions(uv, texture, unreal.GeometryScriptSampleTextureOptions())
        for c in find("convert_color_list_to_array").convert_color_list_to_array(got):
            out.extend(min(65535, max(0, int(v * 65535 + 0.5))) for v in (c.r, c.g, c.b, c.a))
    os.makedirs(os.path.dirname(f"{OUT}/{file}"), exist_ok=True)
    with open(f"{OUT}/{file}", "wb") as f:
        out.tofile(f)
    return len(out) == SIZE * SIZE * 4


def reshape(c, muscle, fat):
    """The same person with more or less muscle and fat, height kept."""
    goal = {"Muscularity": muscle, "Fat": fat}
    cons = SUB.get_body_constraints(c)
    for b in cons:
        n = str(b.get_editor_property("name"))
        if n in goal or n == "Height":
            b.set_editor_property("is_active", True)
        if n in goal:
            b.set_editor_property("target_measurement", goal[n])
    SUB.set_body_constraints(c, cons)
    SUB.commit_body_state(c)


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

    def hair():
        i = SUB.get_preview_collection(c).get_editor_property("default_instance")
        note(f"{name}/wardrobe.txt", "\n".join([str(i.get_slot_selection_data())] + [m for m in dir(i) if m[0] != "_"]))
    attempt(name + "-wardrobe", hair)

    def shape(label):
        p = unreal.MetaHumanGeometryExportParams()
        p.set_editor_properties({"project_path": f"/Game/Shape/{name}{label}", "head_skeletal_mesh": False, "body_skeletal_mesh": False, "full_body_skeletal_mesh": True})
        unreal.MetaHumanCharacterExportBlueprintLibrary.export_geometry(c, p)
        return sum(export(unreal.load_asset(a), name, "full" + label) for a in LIB.list_assets(f"/Game/Shape/{name}{label}", True)
                   if isinstance(unreal.load_asset(a), unreal.SkeletalMesh))
    for label, muscle, fat in BODIES:
        attempt(f"{name}-reshape{label}", lambda: reshape(c, muscle, fat))
        yield 10
        say(name, label, "shapes:", attempt(f"{name}-shape{label}", lambda: shape(label)))
        attempt(f"{name}-measure{label}", lambda: note(f"{name}/body{label}.txt", "\n".join(x.export_text() for x in SUB.get_body_constraints(c))))
        yield 5

    attempt(name + "-synth", lambda: SUB.commit_skin_settings(c, c.get_editor_property("skin_settings")))
    yield 150

    faces = dict(c.get_editor_property("synthesized_face_textures"))
    note(f"{name}/faces.txt", "\n".join(f"{k.name} {t and t.get_name()} {t and t.blueprint_get_size_x()}" for k, t in faces.items()))
    for k, t in faces.items():
        if t and ("BASECOLOR" == k.name or k.name in ("NORMAL", "CAVITY")):
            say(name, "face", k.name, attempt(f"{name}-face-{k.name}", lambda: pixels(t, f"{name}/face-{k.name}.rgba16")))
            yield 2
    say(name, "skin pictures:", sum(bool(t and attempt(f"{name}-body-{k.name}", lambda: export(t, name, f"body-{k.name}")))
                                    for k, t in dict(c.get_editor_property("body_textures")).items()))
    SUB.remove_object_to_edit(c)
    yield 60

    def keep():
        LIB.save_asset(path, False)
        src = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir()) + name + ".uasset"
        shutil.copy(src, f"{OUT}/{name}/{name}.uasset")
        return os.path.getsize(src)
    say(name, "asset kept:", attempt(name + "-keep", keep))


def everything():
    yield 60
    for name in PEOPLE:
        yield from person(name)
    if os.environ.get("EXTRAS") == "1":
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
