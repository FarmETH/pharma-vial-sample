Corvanta vial - source files (sample by Tosco)

Corvanta is a made-up product. All label art is fictional.

Built in Blender 5.3 (Cycles). Units: 1 Blender unit = 10 cm.

Files
- vial-hero.blend      3-vial hero scene, full lighting set and materials
- vial-lineup.blend    4-colourway lineup scene
- vial-detail.blend    close-up scene (cap, crimp, shoulder)
- vial-turn.blend      360 turntable scene (60 frames)
- vial-singles.blend   transparent single-vial set (shadow catcher)
- vial-export.blend    the four vials side by side, plain materials
- corvanta-vial.fbx    four vials for Cinema 4D / other tools (scale x10, cm)
- corvanta-vial.obj/.mtl + label-*.png   same, as OBJ
- labels/              label artwork (PNG, 2244x600) and label.html it is made from

Swapping a label: replace label-<colour>.png with your own 2244x600 artwork
(main panel centred at 970 px from the left) and re-render.
Cap colour: one Principled Base Color per cap material.

The scene script that builds everything is in ../build/vial.py:
  Blender -b -P build/vial.py -- <test|hero|lineup|singles|detail|turn|export> <samples>
