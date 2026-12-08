"""Run with blender -b --factory-startup --python-exit-code 1 --python tools/test_animation_library.py."""

import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy


ADDON = (Path(__file__).resolve().parents[1] / "Meddle" / "Meddle.Plugin" /
         "XivBlendBuilder" / "xivblend_animation_browser" / "__init__.py")
spec = importlib.util.spec_from_file_location("xivblend_animation_browser", ADDON)
browser = importlib.util.module_from_spec(spec)
spec.loader.exec_module(browser)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def publish(root, version):
    variant = {"variantId": version, "kind": "Body",
               "bundleRelativePathTemplate": "{race}/{faceKey}/{variantId}.json"}
    card = {"entryId": "vanilla:emote:1", "emoteId": 1, "name": "Wave",
            "category": "General", "emotion": "Joy", "variants": [variant]}
    cards = [card, dict(card, entryId="vanilla:emote:2", name="Frown", emotion="Anger"),
             dict(card, entryId="mod:3", sourceKind="Custom", name="Mod", emotion=None, category="Custom")]
    write(root / version / "catalog.json", {"schemaVersion": 2, "gameVersion": version, "entries": cards})
    write(root / "current.json", {"catalogRelativePath": f"{version}/catalog.json"})


def animated_rig(path):
    # Produce a real, asset-free animated GLB and leave a clean target rig.
    bpy.ops.object.armature_add()
    rig = bpy.context.object
    rig["xivblend_race_code"] = 801
    rig["xivblend_face_skeleton"] = "f0002"
    bone = rig.pose.bones[0]
    bone.keyframe_insert(data_path="location", frame=1)
    bone.location.x = 1.0
    bone.keyframe_insert(data_path="location", frame=31)
    bpy.context.scene.render.fps = 30
    bpy.ops.export_scene.gltf(filepath=str(path), use_selection=True, export_format="GLB")
    rig.animation_data_clear()
    bone.location.x = 0.0
    return rig


def run(root):
    browser._local_library_root = lambda: root
    browser._start_playback = lambda: False  # No screen timer in a background process.
    publish(root, "old")
    rig = animated_rig(root / "wave.glb")
    context = bpy.context
    scene = context.scene
    catalog = browser._load_catalog()
    assert [browser._entry_emotion(card) for card in catalog["entries"]] == ["Anger", "Custom", "Joy"]
    scene.xivblend_animation_page = 1
    bpy.ops.xivblend.set_animation_emotion(emotion="Joy")
    assert scene.xivblend_animation_page == 0
    assert [card["name"] for card in browser._filtered_entries(context, catalog)] == ["Wave"]
    scene.xivblend_animation_category = "Custom"
    assert not browser._filtered_entries(context, catalog)
    scene.xivblend_animation_emotion = "__ALL__"
    assert [card["name"] for card in browser._filtered_entries(context, catalog)] == ["Mod"]
    scene.xivblend_animation_category = "__ALL__"
    scene.xivblend_animation_search = "anger"
    assert [card["name"] for card in browser._filtered_entries(context, catalog)] == ["Frown"]

    entry = "vanilla:emote:1"
    stale = root / "old/c0801/f0002/old.json"
    write(stale, {"schemaVersion": 1})
    browser._play(context, entry)
    original, = browser._pending_requests
    for _ in range(5):
        browser._poll_requests()
    assert browser._pending_requests[original]["import_failures"] == 0

    publish(root, "new")
    response = lambda request: write(root / "responses" / f"{request}.json", {"status": "CatalogChanged"})
    response(original)
    browser._poll_requests()
    retry, = browser._pending_requests
    assert retry != original
    request = json.loads((root / "requests" / f"{retry}.json").read_text())
    assert request["gameVersion"] == request["variantId"] == "new"
    assert request["raceCode"] == 801 and request["faceSkeleton"] == "f0002"
    publish(root, "latest")
    response(retry)
    browser._poll_requests()
    assert not browser._pending_requests and "changed again" in browser._status

    browser._play(context, entry)
    unchanged, = browser._pending_requests
    response(unchanged)
    browser._poll_requests()
    assert not browser._pending_requests and "stale" in browser._status

    write(root / "latest/c0801/f0002/latest.json", {
        "schemaVersion": 3, "gameVersion": "latest", "entryId": entry,
        "variantId": "latest", "frameStart": 0, "frameEnd": 31,
        "layers": [{"kind": "Body", "clipRelativePath": "wave.glb", "startFrame": 0,
                    "durationFrames": 31, "sourceStartFrame": 0, "sourceEndFrame": 30}],
    })
    before = set((root / "requests").iterdir())
    assert browser._play(context, entry).startswith("Playing Wave")
    assert not browser._pending_requests and before == set((root / "requests").iterdir())
    assert rig.animation_data.action.get("xivblend_emote_id") == entry
    scene.frame_set(0)
    start = rig.pose.bones[0].location.copy()
    scene.frame_set(30)
    assert (rig.pose.bones[0].location - start).length > 0.8
    browser._restore_target(rig, restore_scene=True)


browser.register()
try:
    with TemporaryDirectory() as directory:
        run(Path(directory).resolve())
finally:
    browser.unregister()
print("XivBlend animation library regression checks passed")
