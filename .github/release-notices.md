# XivBlend Prototype 0.0.19

This update promotes **Perfect Final** and fixes the remaining portrait problems: void-dark eyes and mouth, sheer white clothing turning flat and opaque under broad light, and pose-created normal bands across split leg meshes.

## What changed

- Adds **Render Studio → Perfect Final**, a sharp 512-sample Cycles portrait preset that keeps the exported materials, textures, normal maps, and authored surface detail intact.
- Adds one warm, Light-Linked face softbox. It creates natural eye catchlights and reveals dark irises and the mouth without lighting the shirt, body, accessories, or background.
- Reduces the broad Perfect key slightly so pale and sheer garments keep their internal contrast instead of becoming flat white. The red clothing patch also competes less with the face.
- Repairs only verified pose-created skin-normal seams between split leg meshes. The seam-ring transfer runs after the Armature, remains unapplied, and is disabled outside Perfect Final.
- Protects authored edges and unusual mods: static seams, clothing, mismatched rigs/materials/weights, and topology-changing modifier stacks are rejected rather than guessed.
- Keeps large split-body mods responsive by caching boundary searches and considering only spatially plausible mesh pairs.
- Includes the reversible Beauty V2, Detail V2, and Mood V2 lab looks while leaving the established render presets available.
- Updates the Blender animation browser to **0.9.1** and adds Blender 5.2 regression coverage for face-light linking, eye/mouth readability, mode round-trips, seam safety, save/reload behavior, and large split-mesh scenes.

## Install and test

1. Update or reload XivBlend 0.0.19.
2. In **Animations**, press **Set Up / Update Animation Browser**.
3. Restart Blender so it loads browser 0.9.1.
4. Reopen an existing XivBlend character file; a character re-export is not required.
5. Open the Blender `N` sidebar → **XivBlend → Render Studio** and choose **Perfect Final**.

Use **Animate** or **Preview** while posing. Perfect Final is intended for the finished Cycles still.
