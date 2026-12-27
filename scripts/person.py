"""Saves ready-made MetaHumans as plain files, with no cloud sign-in: shape as FBX text, skin as PNG, plus hair and shorts.

Unreal must keep ticking between steps, because the skin is worked out in the background, so every step is a generator
that yields the number of ticks to wait."""
import os, re, shutil, time, traceback
import unreal

OUT = os.environ["PERSON_OUT"]
PEOPLE = [p for p in os.environ.get("PEOPLE", "").split(",") if p]
# label, muscularity (-2.3 to 2.3), fat (-2.75 to 2.75)
BODIES = [("-own", None, None), ("-fit", 0.6, -1.0)]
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


HAIR_WANT = re.compile("Pony|Bun|Braid|Updo|Tied|Slick|Back|Knot|Tail|Hair_[ML]_", re.I)


def spent():
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs) / 1e6


def extras():
    """What there is (a list), and hair, brows, lashes and garments as files."""
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    reg.scan_paths_synchronous(["/MetaHumanCharacter"], True)
    found = [(str(a.package_name), str(a.asset_class_path.asset_name)) for a in reg.get_assets_by_path("/MetaHumanCharacter", True)]
    note("content.txt", "\n".join(f"{k} {p}" for p, k in found))
    yield 5
    n = 0
    found.sort(key=lambda a: ("/Thumbnails/" in a[0], "GroomAssets" not in a[0]))
    for p, kind in found:
        if kind not in ("Texture2D", "StaticMesh", "SkeletalMesh"):
            continue
        parts = p.split("/")
        cards = "CardsAtlas" in p or p.endswith("CardsMesh_Group0_LOD0")
        want = "/Thumbnails/" in p or ("DefaultGarment" in p and spent() < 1500) \
            or ("GroomAssets" in p and cards and spent() < 1300 and (parts[-2].startswith(("Eyebrows", "Eyelashes")) or HAIR_WANT.search(parts[-2]))) \
            or "/Textures/Eyelashes/" in p
        if want and not os.path.exists(f"{OUT}/extras/{parts[-2]}/{parts[-1]}.png"):
            n += bool(attempt("extra-" + parts[-1], lambda: export(unreal.load_asset(p), "extras/" + parts[-2])))
            if n % 15 == 0:
                unreal.SystemLibrary.collect_garbage()
                yield 1
    say("extra files:", n, f"{spent():.0f} MB")
    yield 5


def cover(name):
    """The little portrait every ready-made person carries inside their own file."""
    src = os.environ["PRESETS"] + f"/{name}.uasset"
    b = open(src, "rb").read()
    for sig, end, ext in ((b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82", "png"), (b"\xff\xd8\xff", b"\xff\xd9", "jpg")):
        i, k = b.find(sig), 0
        while i >= 0 and k < 4:
            j = b.find(end, i)
            if j < 0:
                break
            if j - i < 5000 or j - i > 3e6 or (ext == "jpg" and b[i + 6:i + 10] != b"JFIF"):
                i = b.find(sig, i + 3)
                continue
            os.makedirs(OUT + "/covers", exist_ok=True)
            open(f"{OUT}/covers/{name}-{k}.{ext}", "wb").write(b[i:j + len(end)])
            k, i = k + 1, b.find(sig, j)


SEEN = set()


def person(name):
    path = "/Game/" + name
    LIB.duplicate_asset("/MetaHumanCharacter/Optional/Presets/" + name, path)
    c = unreal.load_asset(path)
    if not SUB.try_add_object_to_edit(c):
        say(name, "could not be opened")
        return
    yield 30
    m = {str(b.get_editor_property("name")): b.get_editor_property("target_measurement") for b in SUB.get_body_constraints(c)}
    say(name, {k: round(m[k], 2) for k in ("Masculine/Feminine", "Height", "Muscularity", "Fat") if k in m})
    if m.get("Masculine/Feminine", 0) <= 0:
        SUB.remove_object_to_edit(c)
        return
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
        muscle is None or attempt(f"{name}-reshape{label}", lambda: reshape(c, muscle, fat))
        yield 10
        say(name, label, "shapes:", attempt(f"{name}-shape{label}", lambda: shape(label)))
        attempt(f"{name}-measure{label}", lambda: note(f"{name}/body{label}.txt", "\n".join(x.export_text() for x in SUB.get_body_constraints(c))))
        yield 5

    attempt(name + "-synth", lambda: SUB.commit_skin_settings(c, c.get_editor_property("skin_settings")))
    yield 150

    faces = dict(c.get_editor_property("synthesized_face_textures"))
    note(f"{name}/faces.txt", "\n".join(f"{k.name} {t and t.get_name()} {t and t.blueprint_get_size_x()}" for k, t in faces.items()))
    k_ = c.get_editor_property("skin_settings").get_editor_property("skin").get_editor_property("body_texture_index")
    if k_ not in SEEN:  # the body skins are shared, so each is saved once
        SEEN.add(k_)
        say(name, "skin pictures:", sum(bool(t and attempt(f"{name}-body-{k.name}", lambda: export(t, f"skin-{k_}", k.name)))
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
    docs = {n: {m: str(getattr(getattr(unreal, n), m).__doc__) for m in dir(getattr(unreal, n)) if m[0] != "_"}
            for n in dir(unreal) if n.startswith("MetaHumanCharacter") and ("Subsystem" in n or "Library" in n or n == "MetaHumanCharacter")}
    note("notes/docs.txt", "\n\n".join(f"{n}.{m}: {d}" for n, q in docs.items() for m, d in q.items()))
    for name in PEOPLE:
        try:
            yield from person(name)
        except Exception as e:
            say("problem:", name, type(e).__name__)
            note(f"problems/{name}.txt", traceback.format_exc())
    if not PEOPLE:
        for f in sorted(os.listdir(os.environ["PRESETS"])):
            if f.endswith(".uasset"):
                attempt("cover-" + f, lambda: cover(f[:-7]))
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
