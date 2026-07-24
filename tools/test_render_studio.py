"""Headless regression test for XivBlend's Blender Render Studio controls.

Run with Blender, not the system Python::

    blender --background --factory-startup --python-exit-code 1 \
      --python tools/test_render_studio.py
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path
import sys
import tempfile

import bpy


ROOT = Path(__file__).resolve().parents[1]
ADDON = (
    ROOT
    / "Meddle"
    / "Meddle.Plugin"
    / "XivBlendBuilder"
    / "xivblend_animation_browser"
    / "__init__.py"
)
BUILDER = (
    ROOT
    / "Meddle"
    / "Meddle.Plugin"
    / "XivBlendBuilder"
    / "build_character.py"
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def close(actual: float, expected: float) -> bool:
    return math.isclose(float(actual), float(expected), rel_tol=1.0e-6, abs_tol=1.0e-6)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_addon():
    return load_module("xivblend_animation_browser", ADDON)


def verify_fresh_export_render_settings() -> None:
    """Exercise the builder setup used by newly exported character files."""
    builder = load_module("xivblend_build_character", BUILDER)
    scene = bpy.context.scene

    character = bpy.data.collections.new("Test FFXIV Character")
    setup = bpy.data.collections.new("Test Scene Setup")
    scene.collection.children.link(character)
    scene.collection.children.link(setup)

    mesh_data = bpy.data.meshes.new("Test Character Mesh")
    mesh_data.from_pydata(
        [
            (-0.5, -0.25, 0.0),
            (0.5, -0.25, 0.0),
            (0.5, 0.25, 2.0),
            (-0.5, 0.25, 2.0),
        ],
        [],
        [(0, 1, 2, 3)],
    )
    mesh_data.update()
    mesh = bpy.data.objects.new("Test Character Mesh", mesh_data)
    character.objects.link(mesh)

    armature_data = bpy.data.armatures.new("Test Character Rig")
    armature = bpy.data.objects.new("Test Character Rig", armature_data)
    character.objects.link(armature)

    builder.configure_scene_setup(scene, [mesh, armature], setup, character)
    require(scene.cycles.max_bounces == 8, "fresh export changed ordinary max bounces")
    require(
        scene.cycles.transparent_max_bounces == 128,
        "fresh export does not preserve deeply layered alpha-card hair or fur",
    )
    studio_lights = [
        obj
        for obj in setup.objects
        if obj.type == "LIGHT" and obj.get("xivblend_component") == "studio_light"
    ]
    require(len(studio_lights) == 3, "fresh export did not create three studio lights")
    for light in studio_lights:
        for attribute in ("energy", "size", "size_y", "spread"):
            stored = light.get(f"xivblend_beauty_{attribute}")
            require(stored is not None, f"fresh export omitted Beauty {attribute} baseline")
            require(
                close(stored, getattr(light.data, attribute)),
                f"fresh export stored the wrong Beauty {attribute} baseline",
            )
        for attribute, actual in (
            ("location", light.location),
            ("rotation_euler", light.rotation_euler),
            ("color", light.data.color),
        ):
            stored = light.get(f"xivblend_beauty_{attribute}")
            require(stored is not None, f"fresh export omitted Beauty {attribute} baseline")
            require(
                len(stored) == 3
                and all(close(value, wanted) for value, wanted in zip(stored, actual)),
                f"fresh export stored the wrong Beauty {attribute} baseline",
            )
        require(
            "xivblend_beauty_use_shadow" in light
            and
            bool(light.get("xivblend_beauty_use_shadow"))
            == bool(light.data.use_shadow),
            "fresh export stored the wrong Beauty shadow baseline",
        )
    require(len(scene.get("xivblend_studio_center", ())) == 3, "studio center is missing")
    require(scene.get("xivblend_studio_scale", 0.0) > 0.0, "studio scale is missing")
    require(scene.world.get("xivblend_component") == "studio_world", "studio world is untagged")
    require(
        close(scene.world.get("xivblend_beauty_strength"), 0.045),
        "studio world omitted its Beauty strength baseline",
    )


def create_legacy_studio(scene):
    """Build the old-file case: tagged lights exist but baseline props do not."""
    world = bpy.data.worlds.new("Neutral World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.045
    scene.world = world

    values = {
        "key": (100.0, 2.0, 3.0, 1.4),
        "fill": (20.0, 4.0, 5.0, 1.2),
        "rim": (40.0, 1.0, 4.5, 1.0),
    }
    colors = {
        "key": (0.91, 0.67, 0.43),
        "fill": (0.31, 0.58, 0.88),
        "rim": (0.72, 0.28, 0.91),
    }
    shadows = {"key": True, "fill": False, "rim": True}
    lights = {}
    for role, (energy, size, size_y, spread) in values.items():
        data = bpy.data.lights.new(f"{role.title()} Light Test Data", "AREA")
        data.shape = "RECTANGLE"
        data.energy = energy
        data.size = size
        data.size_y = size_y
        data.spread = spread
        data.color = colors[role]
        data.use_shadow = shadows[role]
        obj = bpy.data.objects.new(f"{role.title()} Light Test", data)
        scene.collection.objects.link(obj)
        obj["xivblend_component"] = "studio_light"
        obj["xivblend_studio_role"] = role
        lights[role] = obj

    user_data = bpy.data.lights.new("User Lamp Data", "POINT")
    user_data.energy = 321.0
    # A user's unrelated point light may have a studio-like name. Legacy name
    # fallback must remain limited to XivBlend's old AREA lights.
    user_light = bpy.data.objects.new("Key Light User Point", user_data)
    scene.collection.objects.link(user_light)
    user_area_data = bpy.data.lights.new("Key Light User Area Data", "AREA")
    user_area_data.energy = 654.0
    user_area = bpy.data.objects.new("Key Light User Area", user_area_data)
    user_area.location = (7.0, 8.0, 9.0)
    scene.collection.objects.link(user_area)
    return lights, values, user_light, user_area


def create_material_fixture(scene, name, shader, value, subsurface, *, linked=False):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material["ShaderPackage"] = shader
    material["GetMaterialValue"] = value
    principled = material.node_tree.nodes.get("Principled BSDF")
    socket = principled.inputs["Subsurface Weight"]
    socket.default_value = subsurface
    upstream = None
    if linked:
        upstream = material.node_tree.nodes.new("ShaderNodeValue")
        upstream.outputs[0].default_value = subsurface
        material.node_tree.links.new(upstream.outputs[0], socket)

    mesh_data = bpy.data.meshes.new(f"{name} Mesh")
    mesh_data.from_pydata([(0.0, 0.0, 0.0), (0.1, 0.0, 0.0), (0.0, 0.1, 0.0)], [], [(0, 1, 2)])
    mesh = bpy.data.objects.new(f"{name} Object", mesh_data)
    mesh_data.materials.append(material)
    scene.collection.objects.link(mesh)
    return material, principled, upstream


def corner_normal_signature(mesh):
    return tuple(
        tuple(round(float(component), 8) for component in normal.vector)
        for normal in mesh.corner_normals
    )


def create_seam_fixture(scene, addon):
    """Create a posed seam plus static and non-skin exclusion controls."""

    collection = bpy.data.collections.new("Legs - Seam Test Fixture")
    collection[addon.PART_CATEGORY_PROPERTY] = "Legs"
    scene.collection.children.link(collection)

    material = bpy.data.materials.new("Seam Test Skin")
    material["ShaderPackage"] = "skin.shpk"
    game_path = "chara/equipment/e0000/model/c0201e0000_dwn.mdl"
    segments = 8

    def create_shell(
        name,
        levels,
        normal_offset,
        *,
        x_offset=0.0,
        owner_collection=collection,
        owner_material=material,
    ):
        vertices = [
            (
                x_offset
                + 0.25 * math.cos((2.0 * math.pi * segment) / segments),
                0.25 * math.sin((2.0 * math.pi * segment) / segments),
                z,
            )
            for z in levels
            for segment in range(segments)
        ]
        faces = []
        for level in range(len(levels) - 1):
            for segment in range(segments):
                next_segment = (segment + 1) % segments
                lower = level * segments
                upper = (level + 1) * segments
                faces.append(
                    (
                        lower + segment,
                        lower + next_segment,
                        upper + next_segment,
                        upper + segment,
                    )
                )
        normals = [
            (
                math.cos(
                    (2.0 * math.pi * (index % segments)) / segments
                    + normal_offset
                ),
                math.sin(
                    (2.0 * math.pi * (index % segments)) / segments
                    + normal_offset
                ),
                0.0,
            )
            for index in range(len(vertices))
        ]
        mesh = bpy.data.meshes.new(f"{name} Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        mesh.normals_split_custom_set_from_vertices(normals)
        mesh["modelGamePath"] = game_path
        mesh.materials.append(owner_material)
        obj = bpy.data.objects.new(name, mesh)
        owner_collection.objects.link(obj)
        group = obj.vertex_groups.new(name="j_root")
        group.add(list(range(len(vertices))), 1.0, "REPLACE")
        return obj

    def create_armature(name, pose_scale):
        armature_data = bpy.data.armatures.new(f"{name} Data")
        armature = bpy.data.objects.new(name, armature_data)
        scene.collection.objects.link(armature)
        previous_active = bpy.context.view_layer.objects.active
        previous_selected = list(bpy.context.selected_objects)
        for selected in previous_selected:
            selected.select_set(False)
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode="EDIT")
        bone = armature_data.edit_bones.new("j_root")
        bone.head = (0.0, 0.0, -2.0)
        bone.tail = (0.0, 0.0, 2.0)
        bpy.ops.object.mode_set(mode="OBJECT")
        armature.pose.bones["j_root"].scale = pose_scale
        armature.select_set(False)
        for selected in previous_selected:
            try:
                selected.select_set(True)
            except (ReferenceError, RuntimeError):
                pass
        if previous_active is not None:
            bpy.context.view_layer.objects.active = previous_active
        return armature

    # The source has more polygons, giving every pair a deterministic,
    # acyclic high-detail-to-low-detail direction. A non-uniform posed bone
    # magnifies the small authored normal delta while preserving coincident
    # positions and identical weights, matching the real disconnected-primitive
    # failure mode instead of testing a static authored seam.
    source = create_shell("Seam Test Source", (0.0, 0.5, 1.0), 0.0)
    target = create_shell(
        "Seam Test Target",
        (-1.0, 0.0),
        math.radians(1.0),
    )
    armature = create_armature("Seam Test Armature", (0.02, 10.00, 1.00))
    for obj in (source, target):
        modifier = obj.modifiers.new("Armature", "ARMATURE")
        modifier.object = armature

    # Same valid skin metadata and same 1-degree authored seam, but without a
    # pose-created increase. It must remain untouched.
    static_source = create_shell(
        "Static Seam Source",
        (0.0, 0.5, 1.0),
        0.0,
        x_offset=2.0,
    )
    static_target = create_shell(
        "Static Seam Target",
        (-1.0, 0.0),
        math.radians(1.0),
        x_offset=2.0,
    )
    static_armature = create_armature(
        "Static Seam Armature",
        (1.0, 1.0, 1.0),
    )
    for obj in (static_source, static_target):
        modifier = obj.modifiers.new("Armature", "ARMATURE")
        modifier.object = static_armature

    # A geometrically similar clothing pair must be rejected before boundary
    # analysis because it is not skin.shpk.
    clothes_material = bpy.data.materials.new("Seam Test Clothing")
    clothes_material["ShaderPackage"] = "character.shpk"
    clothes_source = create_shell(
        "Clothing Seam Source",
        (0.0, 0.5, 1.0),
        0.0,
        x_offset=4.0,
        owner_material=clothes_material,
    )
    clothes_target = create_shell(
        "Clothing Seam Target",
        (-1.0, 0.0),
        math.radians(1.0),
        x_offset=4.0,
        owner_material=clothes_material,
    )
    for obj in (clothes_source, clothes_target):
        modifier = obj.modifiers.new("Armature", "ARMATURE")
        modifier.object = static_armature

    bpy.context.view_layer.update()
    return {
        "collection": collection,
        "source": source,
        "target": target,
        "armature": armature,
        "target_ring": set(range(segments, segments * 2)),
        "source_normals": corner_normal_signature(source.data),
        "target_normals": corner_normal_signature(target.data),
        "static_source": static_source,
        "static_target": static_target,
        "static_source_normals": corner_normal_signature(static_source.data),
        "static_target_normals": corner_normal_signature(static_target.data),
        "clothes_source": clothes_source,
        "clothes_target": clothes_target,
    }


def resolve_seam_fixture(reference):
    """Resolve fixture IDs again after Blender replaces the open Main database."""

    return {
        "source": bpy.data.objects["Seam Test Source"],
        "target": bpy.data.objects["Seam Test Target"],
        "target_ring": set(reference["target_ring"]),
        "source_normals": reference["source_normals"],
        "target_normals": reference["target_normals"],
        "static_source": bpy.data.objects["Static Seam Source"],
        "static_target": bpy.data.objects["Static Seam Target"],
        "static_source_normals": reference["static_source_normals"],
        "static_target_normals": reference["static_target_normals"],
        "clothes_source": bpy.data.objects["Clothing Seam Source"],
        "clothes_target": bpy.data.objects["Clothing Seam Target"],
    }


def seam_angle_stats(addon, left, right):
    left_snapshot = addon._seam_boundary_snapshot(bpy.context, left)
    right_snapshot = addon._seam_boundary_snapshot(bpy.context, right)
    matches = addon._reciprocal_seam_matches(
        left_snapshot,
        right_snapshot,
        1.0e-5,
    )
    rest = sorted(
        addon._angle_between(
            left_snapshot["rest_normals"][left_index],
            right_snapshot["rest_normals"][right_index],
        )
        for left_index, right_index, _distance in matches
    )
    posed = sorted(
        addon._angle_between(
            left_snapshot["posed_normals"][left_index],
            right_snapshot["posed_normals"][right_index],
        )
        for left_index, right_index, _distance in matches
    )
    p95 = min(len(rest) - 1, int(round((len(rest) - 1) * 0.95)))
    return left_snapshot, right_snapshot, matches, rest, posed, p95


def verify_seam_fixture_preconditions(addon, fixture):
    (
        source_snapshot,
        target_snapshot,
        _matches,
        rest,
        posed,
        p95,
    ) = seam_angle_stats(addon, fixture["source"], fixture["target"])
    require(
        posed[p95] - rest[p95] >= addon.PERFECT_SEAM_MIN_P95_INCREASE
        and posed[-1] - rest[-1] >= addon.PERFECT_SEAM_MIN_MAX_INCREASE
        and addon._seam_interface(
            fixture["source"],
            fixture["target"],
            source_snapshot,
            target_snapshot,
            1.0e-5,
        )
        is not None,
        "posed seam fixture does not exercise the pose-increase eligibility guard",
    )

    (
        static_source_snapshot,
        static_target_snapshot,
        _static_matches,
        static_rest,
        static_posed,
        static_p95,
    ) = seam_angle_stats(
        addon,
        fixture["static_source"],
        fixture["static_target"],
    )
    require(
        abs(static_posed[static_p95] - static_rest[static_p95])
        < math.radians(0.01)
        and abs(static_posed[-1] - static_rest[-1]) < math.radians(0.01)
        and addon._seam_interface(
            fixture["static_source"],
            fixture["static_target"],
            static_source_snapshot,
            static_target_snapshot,
            1.0e-5,
        )
        is None,
        "static authored seam was not rejected by the pose-increase guard",
    )
    require(
        addon._seam_object_signature(
            bpy.context.scene,
            fixture["clothes_source"],
        )
        is None
        and addon._seam_object_signature(
            bpy.context.scene,
            fixture["clothes_target"],
        )
        is None,
        "non-skin clothing entered seam stabilization",
    )


def verify_seam_stabilizer(addon, scene, fixture, *, visible=True):
    owned = list(addon._owned_seam_modifiers(scene))
    require(
        len(owned) == 1,
        "Perfect Final did not keep one seam stabilizer: "
        + repr([(obj.name, modifier.name) for obj, modifier in owned]),
    )
    target, modifier = owned[0]
    require(
        target == fixture["target"] and modifier.object == fixture["source"],
        "seam stabilizer did not use the deterministic source-to-target direction",
    )
    require(
        bool(modifier.show_viewport) == visible
        and bool(modifier.show_render) == visible,
        "seam stabilizer visibility does not match the render mode: "
        f"viewport={modifier.show_viewport}, render={modifier.show_render}",
    )
    require(
        modifier.type == "DATA_TRANSFER"
        and modifier.use_object_transform
        and modifier.use_loop_data
        and set(modifier.data_types_loops) == {"CUSTOM_NORMAL"}
        and modifier.loop_mapping == "POLYINTERP_NEAREST"
        and modifier.mix_mode == "REPLACE"
        and close(modifier.mix_factor, 1.0)
        and modifier.use_max_distance
        and close(
            modifier.max_distance,
            min(
                0.001,
                max(
                    0.0005,
                    float(scene.get(addon.STUDIO_SCALE_PROPERTY, 1.0))
                    * 5.0e-4,
                ),
            ),
        ),
        "seam stabilizer data-transfer profile changed: "
        + repr(
            {
                "type": modifier.type,
                "object_transform": modifier.use_object_transform,
                "loop_data": modifier.use_loop_data,
                "loop_types": set(modifier.data_types_loops),
                "mapping": modifier.loop_mapping,
                "mix": modifier.mix_mode,
                "factor": modifier.mix_factor,
                "use_max": modifier.use_max_distance,
                "distance": modifier.max_distance,
            }
        ),
    )
    group = target.vertex_groups.get(modifier.vertex_group)
    require(group is not None, "seam stabilizer lost its target vertex group")
    members = set(addon._vertex_group_members(target, group))
    require(
        members == fixture["target_ring"],
        "seam stabilizer changed normals outside the verified boundary ring",
    )
    armature_index = target.modifiers.find("Armature")
    seam_index = target.modifiers.find(modifier.name)
    require(
        seam_index > armature_index >= 0,
        "seam stabilizer is not evaluated after the Armature",
    )
    require(
        corner_normal_signature(fixture["source"].data)
        == fixture["source_normals"]
        and corner_normal_signature(fixture["target"].data)
        == fixture["target_normals"],
        "seam stabilizer rewrote authored mesh normals",
    )
    for negative in (
        fixture["static_source"],
        fixture["static_target"],
        fixture["clothes_source"],
        fixture["clothes_target"],
    ):
        require(
            addon.PERFECT_SEAM_OWNER_PROPERTY not in negative
            and not any(
                modifier.name.startswith(addon.PERFECT_SEAM_MODIFIER_PREFIX)
                for modifier in negative.modifiers
            ),
            f"seam stabilizer touched excluded object {negative.name}",
        )
    require(
        corner_normal_signature(fixture["static_source"].data)
        == fixture["static_source_normals"]
        and corner_normal_signature(fixture["static_target"].data)
        == fixture["static_target_normals"],
        "static authored seam normals changed",
    )

    if visible:
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        source_snapshot = addon._seam_boundary_snapshot(
            bpy.context, fixture["source"]
        )
        target_snapshot = addon._seam_boundary_snapshot(
            bpy.context, fixture["target"]
        )
        matches = addon._reciprocal_seam_matches(
            source_snapshot,
            target_snapshot,
            1.0e-5,
        )
        angles = [
            addon._angle_between(
                source_snapshot["posed_normals"][source_index],
                target_snapshot["posed_normals"][target_index],
            )
            for source_index, target_index, _distance in matches
        ]
        require(
            len(angles) == 8 and max(angles) < math.radians(0.1),
            "seam stabilizer did not align the evaluated boundary normals",
        )


def verify_v2_profile(addon, scene, lights, mode, center, scale) -> None:
    profile = addon.CYCLES_V2_LIGHT_PROFILES[mode]
    target = center + addon.Vector(
        (0.0, 0.0, profile["target_height"] * scale)
    )
    for role, light in lights.items():
        light_profile = profile["lights"][role]
        expected_location = center + addon.Vector(light_profile["offset"]) * scale
        require(
            all(close(value, wanted) for value, wanted in zip(light.location, expected_location)),
            f"{mode} placed the {role} light incorrectly",
        )
        require(
            close(light.data.energy, light_profile["energy"] * scale * scale)
            and close(light.data.size, light_profile["size"] * scale)
            and close(light.data.size_y, light_profile["size_y"] * scale)
            and close(light.data.spread, light_profile["spread"]),
            f"{mode} configured the {role} softbox incorrectly",
        )
        require(
            bool(light.data.use_shadow) == bool(light_profile["use_shadow"]),
            f"{mode} configured the {role} shadow incorrectly",
        )
        forward = light.rotation_euler.to_quaternion() @ addon.Vector((0.0, 0.0, -1.0))
        require(
            forward.normalized().dot((target - light.location).normalized()) > 0.99999,
            f"{mode} did not aim the {role} light at the portrait",
        )
        require(
            all(
                close(value, wanted)
                for value, wanted in zip(light.data.color, light_profile["color"])
            ),
            f"{mode} configured the {role} color incorrectly",
        )
    require(
        close(
            scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value,
            profile["world_strength"],
        ),
        f"{mode} world fill changed",
    )
    require(
        close(scene.view_settings.exposure, profile["exposure"]),
        f"{mode} exposure changed",
    )


def verify_perfect_profile(addon, scene, lights, beauty_values) -> None:
    for role, baseline in beauty_values.items():
        light = lights[role]
        profile = addon.PERFECT_LIGHT_PROFILE[role]
        expected = tuple(
            baseline[index] * profile[attribute]
            for index, attribute in enumerate(("energy", "size", "size_y", "spread"))
        )
        actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
        require(
            all(close(value, wanted) for value, wanted in zip(actual, expected)),
            f"Perfect Lab configured the {role} softbox incorrectly",
        )
        require(
            bool(light.data.use_shadow) == bool(profile["use_shadow"]),
            f"Perfect Lab configured the {role} shadow incorrectly",
        )
    require(
        close(
            scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value,
            0.045 * addon.PERFECT_WORLD_STRENGTH_SCALE,
        ),
        "Perfect Lab world fill changed",
    )
    require(
        close(scene.view_settings.exposure, addon.PERFECT_EXPOSURE),
        "Perfect Lab exposure changed",
    )
    for attribute, expected in addon.PERFECT_CYCLES_SETTINGS.items():
        if not hasattr(scene.cycles, attribute):
            continue
        actual = getattr(scene.cycles, attribute)
        if isinstance(expected, float):
            require(close(actual, expected), f"Perfect Lab changed Cycles {attribute}")
        else:
            require(actual == expected, f"Perfect Lab changed Cycles {attribute}")


def verify_face_focus(addon, scene, receiver, *, visible=True, accurate=False) -> None:
    lights = addon._face_focus_lights(scene)
    require(len(lights) == 1, "Perfect Final did not keep exactly one face-focus light")
    light = lights[0]
    profile = addon.PERFECT_FACE_FOCUS_PROFILE
    scale = float(scene.get(addon.STUDIO_SCALE_PROPERTY, 0.0))
    require(
        light.get(addon.STUDIO_COMPONENT_PROPERTY)
        == addon.STUDIO_FACE_FOCUS_COMPONENT,
        "face-focus light is missing its ownership tag",
    )
    require(
        getattr(light.light_linking, "receiver_collection", None) == receiver,
        "face-focus light is not linked exclusively to the Face collection",
    )
    require(
        bool(light.hide_render) != visible and bool(light.hide_viewport) != visible,
        "face-focus light visibility does not match the selected render mode",
    )
    require(
        light.data.type == "AREA"
        and light.data.shape == "RECTANGLE"
        and not bool(light.data.use_shadow)
        and close(light.data.energy, profile["energy"] * scale * scale)
        and close(light.data.size, profile["size"] * scale)
        and close(light.data.size_y, profile["size_y"] * scale),
        "face-focus softbox profile changed",
    )
    require(
        close(light.data.diffuse_factor, profile["diffuse_factor"])
        and close(light.data.specular_factor, profile["specular_factor"]),
        "face-focus diffuse or catchlight balance changed",
    )
    expected_color = (1.0, 1.0, 1.0) if accurate else profile["color"]
    require(
        all(
            close(value, wanted)
            for value, wanted in zip(light.data.color, expected_color)
        ),
        "face-focus softbox color does not match the color preset",
    )


class _RestrictedData:
    """Fail loudly if add-on registration tries to inspect the open file."""

    def __init__(self, accesses: list[str]):
        self._accesses = accesses

    def __getattr__(self, name: str):
        self._accesses.append(name)
        raise AssertionError(
            f"register() accessed bpy.data.{name} while Blender data was restricted"
        )


class _RestrictedBpy:
    """Delegate Blender's registration API but expose _RestrictData semantics."""

    def __init__(self, wrapped, accesses: list[str]):
        self._wrapped = wrapped
        self.data = _RestrictedData(accesses)

    def __getattr__(self, name: str):
        return getattr(self._wrapped, name)


def main() -> None:
    if not bpy.app.background or getattr(bpy.app, "factory_startup", False) is False:
        raise RuntimeError("Run this test with --background --factory-startup")

    # Simulate a file saved by the retired clay-preview implementation. Blender
    # exposes bpy.data as _RestrictData while enabling an add-on, so register()
    # must defer this file migration until load_post.
    legacy = bpy.data.materials.new("XivBlend Smooth Animation Preview")
    legacy["xivblend_runtime_preview_material"] = True
    legacy_name = legacy.name
    bpy.context.scene.view_layers[0].material_override = legacy

    sys.dont_write_bytecode = True
    addon = load_addon()
    restricted_accesses: list[str] = []
    addon.bpy = _RestrictedBpy(bpy, restricted_accesses)
    registration_error = None
    try:
        addon.register()
    except Exception as error:
        registration_error = error
    finally:
        addon.bpy = bpy

    if registration_error is not None:
        # register() adds classes before its final setup steps. Make a failed
        # test repeatable in the same Blender process by undoing partial state.
        try:
            addon.unregister()
        except Exception:
            pass
        raise RuntimeError(
            f"add-on registration failed in _RestrictData context: {registration_error}"
        ) from registration_error

    unregister_scene = None
    unregister_cycles_baseline = {}
    try:
        scene = bpy.context.scene
        require(not restricted_accesses, f"register inspected bpy.data: {restricted_accesses}")
        render_items = bpy.types.Scene.bl_rna.properties[
            "xivblend_render_quality"
        ].enum_items
        perfect_item = next(
            item
            for item in render_items
            if item.identifier == addon.PERFECT_RENDER_MODE
        )
        require(
            perfect_item.name == "Perfect Final"
            and "Recommended" in perfect_item.description,
            "the finalized Perfect preset is not clearly identified in the UI",
        )
        require(
            scene.view_layers[0].material_override is legacy,
            "legacy file migration ran during restricted registration",
        )
        require(
            bpy.data.materials.get(legacy_name) is legacy,
            "legacy material was removed during restricted registration",
        )

        require(
            "xivblend_render_quality" not in scene,
            "register persisted a Render Studio preset into an unrelated file",
        )
        scene.render.engine = "CYCLES"
        scene.view_settings.exposure = 1.25
        addon._load_post_handler(None)
        require(scene.view_layers[0].material_override is None, "legacy clay override survived")
        require(bpy.data.materials.get(legacy_name) is None, "legacy clay material survived")
        require(scene.render.engine == "CYCLES", "load_post changed an unrelated file's engine")
        require(close(scene.view_settings.exposure, 1.25), "load_post changed unrelated exposure")

        lights, beauty_values, user_light, user_area = create_legacy_studio(scene)
        legacy_rig_state = {
            role: {
                "location": tuple(light.location),
                "rotation": tuple(light.rotation_euler),
                "color": tuple(light.data.color),
                "shadow": bool(light.data.use_shadow),
            }
            for role, light in lights.items()
        }
        user_energy = float(user_light.data.energy)
        user_area_state = (float(user_area.data.energy), tuple(user_area.location))
        scene["xivblend_studio_center"] = (0.25, -0.50, 1.00)
        scene["xivblend_studio_scale"] = 2.0
        face, face_principled, _ = create_material_fixture(
            scene, "Eligible Face", "skin.shpk", "GetMaterialValueFace", 0.27
        )
        face_receiver = bpy.data.collections.new("Face - Test Fixture")
        face_receiver[addon.PART_CATEGORY_PROPERTY] = "Face"
        scene.collection.children.link(face_receiver)
        face_object = bpy.data.objects["Eligible Face Object"]
        scene.collection.objects.unlink(face_object)
        face_receiver.objects.link(face_object)
        seam_fixture = create_seam_fixture(scene, addon)
        verify_seam_fixture_preconditions(addon, seam_fixture)
        body, body_principled, _ = create_material_fixture(
            scene, "Body Skin", "skin.shpk", "GetMaterialValueBody", 0.33
        )
        linked_face, linked_principled, linked_value = create_material_fixture(
            scene,
            "Linked Face",
            "skin.shpk",
            "GetMaterialValueFace",
            0.41,
            linked=True,
        )
        low_sss_face, low_sss_principled, _ = create_material_fixture(
            scene, "Low SSS Face", "skin.shpk", "GetMaterialValueFace", 0.04
        )
        orphan = bpy.data.materials.new("Orphan Face")
        orphan.use_nodes = True
        orphan["ShaderPackage"] = "skin.shpk"
        orphan["GetMaterialValue"] = "GetMaterialValueFace"
        orphan_socket = orphan.node_tree.nodes["Principled BSDF"].inputs[
            "Subsurface Weight"
        ]
        orphan_socket.default_value = 0.29

        # An old export may not have persistent Beauty baselines yet. Color may
        # be the first control used, and Accurate must not accidentally become
        # the stored white baseline before V2 captures the remaining rig.
        scene.xivblend_color_preset = "ACCURATE"
        require(
            all(
                all(close(channel, 1.0) for channel in light.data.color)
                for light in lights.values()
            ),
            "Accurate-first migration did not temporarily neutralize the rig",
        )
        scene.xivblend_render_quality = "MOOD_V2"
        scene.xivblend_color_preset = "BEAUTY"
        scene.xivblend_render_quality = "PREVIEW"
        for role, expected in beauty_values.items():
            light = lights[role]
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            restored = legacy_rig_state[role]
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected))
                and all(
                    close(value, wanted)
                    for value, wanted in zip(light.location, restored["location"])
                )
                and all(
                    close(value, wanted)
                    for value, wanted in zip(light.rotation_euler, restored["rotation"])
                )
                and all(
                    close(value, wanted)
                    for value, wanted in zip(light.data.color, restored["color"])
                )
                and bool(light.data.use_shadow) == restored["shadow"],
                f"V2-first migration did not restore the old {role} rig exactly",
            )
        require(
            close(scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value, 0.045),
            "V2-first migration did not restore the old world fill",
        )
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.27),
            "V2-first migration changed the authored face material",
        )

        scene.xivblend_render_quality = "ANIMATE"
        require(scene.render.engine == "BLENDER_EEVEE", "Animate did not retain Eevee renders")

        scene.xivblend_render_quality = "BEAUTY"
        require(scene.render.engine == "CYCLES", "Beauty did not select Cycles")
        require(scene.cycles.samples == 256, "Beauty sample count changed")
        require(scene.cycles.adaptive_min_samples == 16, "Beauty minimum samples changed")
        require(scene.cycles.texture_limit == "2048", "viewport texture limit changed")
        require(scene.cycles.max_bounces == 8, "Beauty changed ordinary max bounces")
        require(
            scene.cycles.transparent_max_bounces == 128,
            "Beauty does not preserve deeply layered alpha-card hair or fur",
        )
        require(
            close(
                face_principled.inputs["Subsurface Weight"].default_value,
                addon.FACE_SKIN_RENDER_SSS_WEIGHT,
            ),
            "Beauty did not reduce broad face subsurface wash",
        )
        require(
            close(low_sss_principled.inputs["Subsurface Weight"].default_value, 0.04),
            "Beauty increased an intentionally low face subsurface value",
        )
        require(
            close(body_principled.inputs["Subsurface Weight"].default_value, 0.33),
            "Beauty changed body skin",
        )
        require(
            linked_principled.inputs["Subsurface Weight"].is_linked
            and close(linked_value.outputs[0].default_value, 0.41),
            "Beauty changed a linked face-skin input",
        )
        require(close(orphan_socket.default_value, 0.29), "Beauty changed an orphan material")
        beauty_transforms = {
            role: {
                "location": tuple(light.location),
                "rotation": tuple(light.rotation_euler),
                "color": tuple(light.data.color),
                "shadow": bool(light.data.use_shadow),
            }
            for role, light in lights.items()
        }
        for role, expected in beauty_values.items():
            light = lights[role]
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected)),
                f"Beauty did not preserve the {role} light baseline",
            )

        # V2 in another scene must not silently turn off the legacy face look
        # in this scene. Distinct scene materials can retain independent modes.
        legacy_scene = scene
        v2_scene = bpy.data.scenes.new("Independent V2 Scene")
        v2_face, v2_principled, _ = create_material_fixture(
            v2_scene,
            "Independent V2 Face",
            "skin.shpk",
            "GetMaterialValueFace",
            0.31,
        )
        bpy.context.window.scene = v2_scene
        v2_scene.xivblend_render_quality = "BEAUTY"
        require(
            close(
                v2_principled.inputs["Subsurface Weight"].default_value,
                addon.FACE_SKIN_RENDER_SSS_WEIGHT,
            ),
            "independent scene did not apply legacy Beauty face detail",
        )
        v2_scene.xivblend_render_quality = "BEAUTY_V2"
        require(
            close(v2_principled.inputs["Subsurface Weight"].default_value, 0.31)
            and not bool(v2_face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
            "V2 did not restore the current scene's authored face material",
        )
        require(
            close(
                face_principled.inputs["Subsurface Weight"].default_value,
                addon.FACE_SKIN_RENDER_SSS_WEIGHT,
            )
            and bool(face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
            "V2 in another scene disabled the legacy face look",
        )
        bpy.context.window.scene = legacy_scene
        bpy.data.scenes.remove(v2_scene)
        scene = legacy_scene

        scene.xivblend_render_quality = "DRAMATIC"
        require(scene.render.engine == "CYCLES", "Dramatic Detail did not select Cycles")
        require(scene.cycles.samples == 256, "Dramatic Detail changed the sample budget")
        require(scene.cycles.max_bounces == 8, "Dramatic Detail changed ordinary max bounces")
        require(
            scene.cycles.transparent_max_bounces == 128,
            "Dramatic Detail lost the dense alpha-card fix",
        )
        dramatic_values = {}
        for role, baseline in beauty_values.items():
            light = lights[role]
            factors = addon.DRAMATIC_LIGHT_PROFILE[role]
            expected = tuple(
                baseline[index] * factors[attribute]
                for index, attribute in enumerate(("energy", "size", "size_y", "spread"))
            )
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected)),
                f"Dramatic Detail configured the {role} light incorrectly",
            )
            require(light.data.use_shadow, f"Dramatic Detail disabled {role} shadows")
            dramatic_values[role] = actual
        require(close(scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value, 0.018), "Dramatic Detail world fill changed")
        require(close(scene.view_settings.exposure, -0.55), "Dramatic Detail exposure changed")
        require(close(user_light.data.energy, user_energy), "Dramatic Detail changed a user light")

        scene.xivblend_render_quality = "MOOD"
        require(scene.render.engine == "CYCLES", "Mood did not select Cycles")
        center = addon.Vector((0.25, -0.50, 1.00))
        scale = 2.0
        target = center + addon.Vector((0.0, 0.0, 0.34 * scale))
        for role, light in lights.items():
            profile = addon.MOOD_LIGHT_PROFILE[role]
            expected_location = center + addon.Vector(profile["offset"]) * scale
            require(
                all(close(value, wanted) for value, wanted in zip(light.location, expected_location)),
                f"Mood placed the {role} light incorrectly",
            )
            require(
                close(light.data.energy, profile["energy"] * scale * scale)
                and close(light.data.size, profile["size"] * scale)
                and close(light.data.size_y, profile["size_y"] * scale)
                and close(light.data.spread, profile["spread"]),
                f"Mood configured the {role} softbox incorrectly",
            )
            require(
                bool(light.data.use_shadow) == bool(profile["use_shadow"]),
                f"Mood configured the {role} shadow incorrectly",
            )
            forward = light.rotation_euler.to_quaternion() @ addon.Vector((0.0, 0.0, -1.0))
            require(
                forward.normalized().dot((target - light.location).normalized()) > 0.99999,
                f"Mood did not aim the {role} light at the portrait",
            )
            require(
                all(
                    close(value, wanted)
                    for value, wanted in zip(light.data.color, addon.MOOD_LIGHT_COLORS[role])
                ),
                f"Mood configured the {role} color incorrectly",
            )
        require(
            close(
                scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value,
                addon.MOOD_WORLD_STRENGTH,
            ),
            "Mood world fill changed",
        )
        require(
            close(scene.view_settings.exposure, addon.MOOD_EXPOSURE),
            "Mood exposure changed",
        )
        require(close(user_light.data.energy, user_energy), "Mood changed a user light")
        require(
            close(user_area.data.energy, user_area_state[0])
            and tuple(user_area.location) == user_area_state[1],
            "Mood changed an unrelated user area light",
        )
        require(
            close(
                face_principled.inputs["Subsurface Weight"].default_value,
                addon.FACE_SKIN_RENDER_SSS_WEIGHT,
            ),
            "Mood recaptured the already-active face baseline",
        )

        scene.xivblend_color_preset = "ACCURATE"
        require(
            scene.view_settings.view_transform == "Khronos PBR Neutral",
            "accurate-color transform changed",
        )
        require(
            close(scene.view_settings.exposure, addon.MOOD_EXPOSURE),
            "color preset erased Mood exposure",
        )
        require(
            all(all(close(channel, 1.0) for channel in light.data.color) for light in lights.values()),
            "accurate-color Mood lights are not neutral",
        )

        scene.xivblend_render_quality = "DRAMATIC"
        require(close(scene.view_settings.exposure, -0.55), "Detail-after-Mood exposure changed")
        require(
            all(
                all(
                    close(value, wanted)
                    for value, wanted in zip(
                        (
                            lights[role].data.energy,
                            lights[role].data.size,
                            lights[role].data.size_y,
                            lights[role].data.spread,
                        ),
                        dramatic_values[role],
                    )
                )
                for role in dramatic_values
            ),
            "color preset changed the Dramatic light profile",
        )

        scene.xivblend_render_quality = "BEAUTY"
        scene.xivblend_color_preset = "BEAUTY"
        for role, expected in beauty_values.items():
            light = lights[role]
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected)),
                f"Beauty did not restore the {role} light exactly",
            )
            restored = beauty_transforms[role]
            require(
                all(close(value, wanted) for value, wanted in zip(light.location, restored["location"]))
                and all(close(value, wanted) for value, wanted in zip(light.rotation_euler, restored["rotation"]))
                and all(close(value, wanted) for value, wanted in zip(light.data.color, restored["color"]))
                and bool(light.data.use_shadow) == restored["shadow"],
                f"Beauty did not restore the {role} transform, color and shadow",
            )
        require(close(scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value, 0.045), "Beauty did not restore world fill")

        # Perfect Lab is one additive high-quality mode. It may use sharper
        # Cycles sampling and a lower-energy light profile, but it must leave
        # every authored material and all older render modes exactly intact.
        perfect_cycles_baseline = {
            attribute: getattr(scene.cycles, attribute)
            for attribute in addon.PERFECT_CYCLES_SETTINGS
            if hasattr(scene.cycles, attribute)
        }
        face_ior = float(face_principled.inputs["IOR"].default_value)
        face_node_count = len(face.node_tree.nodes)
        face_link_count = len(face.node_tree.links)
        perfect_transforms = {
            role: {
                "location": tuple(light.location),
                "rotation": tuple(light.rotation_euler),
                "color": tuple(light.data.color),
            }
            for role, light in lights.items()
        }
        scene.xivblend_render_quality = addon.PERFECT_RENDER_MODE
        require(scene.render.engine == "CYCLES", "Perfect Lab did not select Cycles")
        require(
            bool(scene.get(addon.PERFECT_CYCLES_ACTIVE_PROPERTY, False)),
            "Perfect Lab did not protect the previous Cycles settings",
        )
        verify_perfect_profile(addon, scene, lights, beauty_values)
        verify_face_focus(addon, scene, face_receiver)
        verify_seam_stabilizer(addon, scene, seam_fixture)
        addon._apply_render_quality(
            bpy.context, addon.PERFECT_RENDER_MODE, switch_viewport=False
        )
        verify_face_focus(addon, scene, face_receiver)
        verify_seam_stabilizer(addon, scene, seam_fixture)
        for role, light in lights.items():
            baseline = perfect_transforms[role]
            require(
                tuple(light.location) == baseline["location"]
                and tuple(light.rotation_euler) == baseline["rotation"]
                and all(
                    close(value, wanted)
                    for value, wanted in zip(light.data.color, baseline["color"])
                ),
                f"Perfect Lab changed the authored {role} transform or Beauty color",
            )
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.27)
            and close(face_principled.inputs["IOR"].default_value, face_ior)
            and len(face.node_tree.nodes) == face_node_count
            and len(face.node_tree.links) == face_link_count
            and not bool(face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
            "Perfect Lab changed the authored face graph or sockets",
        )
        require(
            close(body_principled.inputs["Subsurface Weight"].default_value, 0.33)
            and close(low_sss_principled.inputs["Subsurface Weight"].default_value, 0.04)
            and linked_principled.inputs["Subsurface Weight"].is_linked
            and close(linked_value.outputs[0].default_value, 0.41)
            and close(orphan_socket.default_value, 0.29),
            "Perfect Lab changed a non-target or authored skin material",
        )

        scene.xivblend_color_preset = "ACCURATE"
        verify_face_focus(addon, scene, face_receiver, accurate=True)
        require(
            all(
                all(close(channel, 1.0) for channel in light.data.color)
                for light in lights.values()
            ),
            "Accurate Perfect Lab lights are not neutral",
        )
        scene.xivblend_color_preset = "BEAUTY"
        verify_face_focus(addon, scene, face_receiver)
        verify_perfect_profile(addon, scene, lights, beauty_values)
        for role, light in lights.items():
            require(
                all(
                    close(value, wanted)
                    for value, wanted in zip(
                        light.data.color, perfect_transforms[role]["color"]
                    )
                ),
                f"Beauty color did not restore the Perfect Lab {role} baseline",
            )

        scene.xivblend_render_quality = "PREVIEW"
        verify_face_focus(addon, scene, face_receiver, visible=False)
        verify_seam_stabilizer(
            addon,
            scene,
            seam_fixture,
            visible=False,
        )
        require(
            not bool(scene.get(addon.PERFECT_CYCLES_ACTIVE_PROPERTY, False)),
            "Preview left Perfect Lab's Cycles override active",
        )
        for attribute, expected in perfect_cycles_baseline.items():
            actual = getattr(scene.cycles, attribute)
            require(
                close(actual, expected) if isinstance(expected, float) else actual == expected,
                f"Preview did not restore pre-Perfect Cycles {attribute}",
            )
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.27),
            "Preview after Perfect Lab changed the authored face material",
        )

        scene.xivblend_render_quality = addon.PERFECT_RENDER_MODE
        scene.xivblend_render_quality = "BEAUTY"
        require(
            close(
                face_principled.inputs["Subsurface Weight"].default_value,
                addon.FACE_SKIN_RENDER_SSS_WEIGHT,
            ),
            "legacy Beauty did not reapply its existing face profile after Perfect Lab",
        )
        for role, expected in beauty_values.items():
            light = lights[role]
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected)),
                f"Perfect Lab did not return the {role} light to legacy Beauty exactly",
            )
        require(
            close(scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value, 0.045),
            "Perfect Lab did not return the world to legacy Beauty exactly",
        )

        # V2 Lab is additive: every candidate has its own normalized light rig,
        # preserves the source material, and can return to the exact legacy
        # Beauty setup. This is the safety net while the looks are evaluated.
        center = addon.Vector((0.25, -0.50, 1.00))
        for mode in ("BEAUTY_V2", "DETAIL_V2", "MOOD_V2"):
            scene.xivblend_render_quality = mode
            require(scene.render.engine == "CYCLES", f"{mode} did not select Cycles")
            verify_v2_profile(addon, scene, lights, mode, center, 2.0)
            require(
                close(face_principled.inputs["Subsurface Weight"].default_value, 0.27)
                and not bool(face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
                f"{mode} did not restore the authored face subsurface value",
            )
            require(
                close(body_principled.inputs["Subsurface Weight"].default_value, 0.33),
                f"{mode} changed body skin",
            )
            require(close(user_light.data.energy, user_energy), f"{mode} changed a user light")
            require(
                close(user_area.data.energy, user_area_state[0])
                and tuple(user_area.location) == user_area_state[1],
                f"{mode} changed an unrelated user area light",
            )

        scene.xivblend_color_preset = "ACCURATE"
        require(
            all(all(close(channel, 1.0) for channel in light.data.color) for light in lights.values()),
            "accurate-color V2 lights are not neutral",
        )
        scene.xivblend_color_preset = "BEAUTY"
        verify_v2_profile(addon, scene, lights, "MOOD_V2", center, 2.0)

        scene.xivblend_render_quality = "BEAUTY"
        require(
            close(
                face_principled.inputs["Subsurface Weight"].default_value,
                addon.FACE_SKIN_RENDER_SSS_WEIGHT,
            ),
            "legacy Beauty no longer applies its existing face profile after V2",
        )
        for role, expected in beauty_values.items():
            light = lights[role]
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected)),
                f"V2 did not return the {role} light to legacy Beauty exactly",
            )
        require(
            close(scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value, 0.045),
            "V2 did not return the world to legacy Beauty exactly",
        )

        scene.xivblend_render_quality = "DRAMATIC"
        for role, expected in dramatic_values.items():
            light = lights[role]
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected)),
                f"repeated Dramatic selection drifted the {role} light",
            )

        scene.xivblend_render_quality = "PREVIEW"
        require(scene.render.engine == "BLENDER_EEVEE", "Preview did not restore Eevee")
        for role, expected in beauty_values.items():
            light = lights[role]
            actual = (light.data.energy, light.data.size, light.data.size_y, light.data.spread)
            require(
                all(close(value, wanted) for value, wanted in zip(actual, expected)),
                f"Preview did not restore the {role} Beauty light",
            )
        require(close(scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value, 0.045), "Preview did not restore world fill")
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.27),
            "Preview did not restore the original face subsurface value",
        )
        require(
            close(low_sss_principled.inputs["Subsurface Weight"].default_value, 0.04),
            "Preview did not restore the low-SSS face baseline",
        )
        face_principled.inputs["Subsurface Weight"].default_value = 0.19
        scene.xivblend_render_quality = "MOOD"
        scene.xivblend_render_quality = "PREVIEW"
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.19),
            "face baseline did not refresh after a user edit in Preview",
        )

        # A material artist may rewire the active output while a final preset
        # is selected. Preview must still restore the exact Principled node
        # XivBlend changed, even when that node is no longer the active shader.
        scene.xivblend_render_quality = "MOOD"
        face_tree = face.node_tree
        face_output = next(
            node
            for node in face_tree.nodes
            if node.type == "OUTPUT_MATERIAL" and node.is_active_output
        )
        face_tree.links.remove(face_output.inputs["Surface"].links[0])
        replacement = face_tree.nodes.new("ShaderNodeBsdfDiffuse")
        face_tree.links.new(replacement.outputs["BSDF"], face_output.inputs["Surface"])
        scene.xivblend_render_quality = "PREVIEW"
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.19)
            and not bool(face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
            "Preview did not restore a face Principled node after output rewiring",
        )
        face_tree.links.remove(face_output.inputs["Surface"].links[0])
        face_tree.links.new(face_principled.outputs["BSDF"], face_output.inputs["Surface"])
        face_tree.nodes.remove(replacement)

        scene.xivblend_render_quality = "MOOD"
        unrelated_scene = bpy.data.scenes.new("Unrelated Save Scene")
        bpy.context.window.scene = unrelated_scene
        addon._save_pre_handler(None)
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.19)
            and not bool(face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
            "save_pre did not restore active face skin from another scene",
        )
        addon._resume_after_save()
        require(
            close(
                face_principled.inputs["Subsurface Weight"].default_value,
                addon.FACE_SKIN_RENDER_SSS_WEIGHT,
            )
            and bool(face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
            "save_post did not resume the exact face profile from another scene",
        )
        bpy.context.window.scene = scene
        scene.xivblend_render_quality = "PREVIEW"

        # The save callback is delayed briefly by Blender. If the user changes
        # back to Preview in that gap, it must not resurrect final-mode SSS.
        scene.xivblend_render_quality = "MOOD"
        addon._save_pre_handler(None)
        scene.xivblend_render_quality = "PREVIEW"
        addon._resume_after_save()
        require(
            close(face_principled.inputs["Subsurface Weight"].default_value, 0.19)
            and not bool(face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)),
            "delayed save resume reapplied face tuning after switching to Preview",
        )

        scene.xivblend_background_preset = "TRANSPARENT"
        require(scene.render.film_transparent, "transparent background did not enable film alpha")

        scene.xivblend_output_preset = "EXR"
        require(scene.render.image_settings.file_format == "OPEN_EXR", "EXR output changed")
        require(scene.render.image_settings.color_depth == "16", "EXR depth changed")

        # Simulate reopening a final-mode file: no enum callback fires, so the
        # load handler must migrate Cycles, rebuild Mood without drift and
        # reapply temporary face detail after saving the untouched baseline.
        scene.xivblend_render_quality = "MOOD"
        scene.cycles.transparent_max_bounces = 8
        with tempfile.TemporaryDirectory(prefix="xivblend-render-studio-") as folder:
            blend_path = str(Path(folder) / "saved-mood.blend")
            bpy.ops.wm.save_as_mainfile(filepath=blend_path, check_existing=False)
            bpy.ops.wm.open_mainfile(filepath=blend_path)
            scene = bpy.context.scene
            require(scene.xivblend_render_quality == "MOOD", "saved Mood mode was lost")
            require(
                scene.cycles.transparent_max_bounces == 128,
                "load_post did not migrate an already-selected Mood file",
            )
            require(scene.cycles.max_bounces == 8, "load_post changed ordinary max bounces")
            reopened_face = bpy.data.materials["Eligible Face"]
            reopened_socket = reopened_face.node_tree.nodes["Principled BSDF"].inputs[
                "Subsurface Weight"
            ]
            require(
                close(
                    reopened_socket.default_value,
                    addon.FACE_SKIN_RENDER_SSS_WEIGHT,
                ),
                "Mood reload lost face detail",
            )
            scene.xivblend_render_quality = "PREVIEW"
            require(
                close(reopened_socket.default_value, 0.19),
                "Preview after Mood reload did not restore the saved face baseline",
            )

            # A V2 file reopens into the same candidate without persisting any
            # temporary face-material mutation.
            scene.xivblend_render_quality = "DETAIL_V2"
            require(
                close(reopened_socket.default_value, 0.19)
                and not bool(
                    reopened_face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)
                ),
                "Detail V2 changed the authored face before save",
            )
            v2_blend_path = str(Path(folder) / "saved-detail-v2.blend")
            bpy.ops.wm.save_as_mainfile(filepath=v2_blend_path, check_existing=False)
            bpy.ops.wm.open_mainfile(filepath=v2_blend_path)
            scene = bpy.context.scene
            require(
                scene.xivblend_render_quality == "DETAIL_V2",
                "saved Detail V2 mode was lost",
            )
            reopened_face = bpy.data.materials["Eligible Face"]
            reopened_socket = reopened_face.node_tree.nodes["Principled BSDF"].inputs[
                "Subsurface Weight"
            ]
            require(
                close(reopened_socket.default_value, 0.19)
                and not bool(
                    reopened_face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)
                ),
                "Detail V2 reload mutated the authored face subsurface value",
            )
            verify_v2_profile(
                addon,
                scene,
                {
                    role: next(
                        light
                        for light in addon._studio_lights(scene)
                        if addon._studio_light_role(light) == role
                    )
                    for role in ("key", "fill", "rim")
                },
                "DETAIL_V2",
                addon.Vector((0.25, -0.50, 1.00)),
                2.0,
            )

            perfect_saved_baseline = {
                attribute: getattr(scene.cycles, attribute)
                for attribute in addon.PERFECT_CYCLES_SETTINGS
                if hasattr(scene.cycles, attribute)
            }
            scene.xivblend_render_quality = addon.PERFECT_RENDER_MODE
            perfect_lights = {
                role: next(
                    light
                    for light in addon._studio_lights(scene)
                    if addon._studio_light_role(light) == role
                )
                for role in ("key", "fill", "rim")
            }
            verify_perfect_profile(
                addon, scene, perfect_lights, beauty_values
            )
            reopened_face_receiver = bpy.data.collections["Face - Test Fixture"]
            verify_face_focus(addon, scene, reopened_face_receiver)
            reopened_seam_fixture = resolve_seam_fixture(seam_fixture)
            verify_seam_stabilizer(
                addon,
                scene,
                reopened_seam_fixture,
            )
            require(
                close(reopened_socket.default_value, 0.19)
                and not bool(
                    reopened_face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)
                ),
                "Perfect Lab changed the authored face before save",
            )
            perfect_blend_path = str(Path(folder) / "saved-perfect.blend")
            bpy.ops.wm.save_as_mainfile(filepath=perfect_blend_path, check_existing=False)
            bpy.ops.wm.open_mainfile(filepath=perfect_blend_path)
            scene = bpy.context.scene
            require(
                scene.xivblend_render_quality == addon.PERFECT_RENDER_MODE,
                "saved Perfect Lab mode was lost",
            )
            reopened_face = bpy.data.materials["Eligible Face"]
            reopened_socket = reopened_face.node_tree.nodes["Principled BSDF"].inputs[
                "Subsurface Weight"
            ]
            perfect_lights = {
                role: next(
                    light
                    for light in addon._studio_lights(scene)
                    if addon._studio_light_role(light) == role
                )
                for role in ("key", "fill", "rim")
            }
            verify_perfect_profile(
                addon, scene, perfect_lights, beauty_values
            )
            reopened_face_receiver = bpy.data.collections["Face - Test Fixture"]
            verify_face_focus(addon, scene, reopened_face_receiver)
            reopened_seam_fixture = resolve_seam_fixture(seam_fixture)
            verify_seam_stabilizer(
                addon,
                scene,
                reopened_seam_fixture,
            )
            require(
                close(reopened_socket.default_value, 0.19)
                and not bool(
                    reopened_face.get(addon.FACE_SKIN_PROFILE_ACTIVE_PROPERTY, False)
                ),
                "Perfect Lab reload mutated the authored face material",
            )
            scene.xivblend_render_quality = "PREVIEW"
            verify_face_focus(
                addon, scene, reopened_face_receiver, visible=False
            )
            verify_seam_stabilizer(
                addon,
                scene,
                reopened_seam_fixture,
                visible=False,
            )
            for attribute, expected in perfect_saved_baseline.items():
                actual = getattr(scene.cycles, attribute)
                require(
                    close(actual, expected)
                    if isinstance(expected, float)
                    else actual == expected,
                    f"Preview after Perfect reload did not restore Cycles {attribute}",
                )
            for role, expected in beauty_values.items():
                light = perfect_lights[role]
                actual = (
                    light.data.energy,
                    light.data.size,
                    light.data.size_y,
                    light.data.spread,
                )
                require(
                    all(close(value, wanted) for value, wanted in zip(actual, expected)),
                    f"Preview after Perfect reload did not restore the {role} Beauty light",
                )
            require(
                close(
                    scene.world.node_tree.nodes["Background"].inputs[
                        "Strength"
                    ].default_value,
                    0.045,
                ),
                "Preview after Perfect reload did not restore the Beauty world",
            )

            # Disabling the add-on while Perfect is active must also return
            # user-owned Cycles options instead of leaving the Lab filter behind.
            scene.cycles.pixel_filter_type = "GAUSSIAN"
            scene.cycles.filter_width = 2.25
            if hasattr(scene.cycles, "light_sampling_threshold"):
                scene.cycles.light_sampling_threshold = 0.037
            unregister_cycles_baseline = {
                attribute: getattr(scene.cycles, attribute)
                for attribute in addon.PERFECT_CYCLES_SETTINGS
                if hasattr(scene.cycles, attribute)
            }
            unregister_scene = scene
            scene.xivblend_render_quality = addon.PERFECT_RENDER_MODE
    finally:
        addon.unregister()

    require(unregister_scene is not None, "unregister Perfect fixture was not created")
    require(
        not bool(unregister_scene.get(addon.PERFECT_CYCLES_ACTIVE_PROPERTY, False)),
        "unregister left Perfect Lab's Cycles override active",
    )
    for attribute, expected in unregister_cycles_baseline.items():
        actual = getattr(unregister_scene.cycles, attribute)
        require(
            close(actual, expected) if isinstance(expected, float) else actual == expected,
            f"unregister did not restore pre-Perfect Cycles {attribute}",
        )
    require(
        all(
            light.hide_render and light.hide_viewport
            for light in addon._face_focus_lights(unregister_scene)
        ),
        "unregister left the face-focus light active",
    )

    require(
        not hasattr(bpy.types.Scene, "xivblend_render_quality"),
        "add-on properties survived unregister",
    )
    verify_fresh_export_render_settings()
    print("XIVBLEND_RENDER_STUDIO_TEST=PASS")


if __name__ == "__main__":
    main()
