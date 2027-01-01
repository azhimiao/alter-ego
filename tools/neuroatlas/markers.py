"""Named bone landmark objects for registration only."""

side_names = {
    "femur": "Femur",
    "patella": "Patella",
    "lower_leg": "Tibia|Fibula",
    "foot": "Calcaneus|Talus|Navicular bone|Cuboid bone|Medial cuneiform bone|Intermediate cuneiform bone|Lateral cuneiform bone|"
    + "|".join(
        k + " metatarsal bone" for k in ["First", "Second", "Third", "Fourth", "Fifth"]
    ),
    "scapula": "Scapula",
    "clavicle": "Clavicle",
    "humerus": "Humerus",
    "forearm": "Ulna|Radius",
    "hand": "Scaphoid bone|Triquetrum bone|Lunate bone|Capitate bone|Hamate bone|Pisiform bone|Trapezium bone|Trapezoid bone|"
    + "|".join(
        k + " metacarpal bone" for k in ["First", "Second", "Third", "Fourth", "Fifth"]
    ),
    "ribs": "|".join(
        k + " rib"
        for k in [
            "First",
            "Second",
            "Third",
            "Fourth",
            "Fifth",
            "Sixth",
            "Seventh",
            "Eighth",
            "Ninth",
            "Tenth",
            "Eleventh",
            "Twelfth",
        ]
    ),
}
landmarks = {
    "spine_cervical": ["Atlas (C1)", "Axis (C2)"]
    + [f"Vertebra C{i}" for i in range(3, 8)],
    "spine_thoracic": [f"Vertebra T{i}" for i in range(1, 13)],
    "spine_lumbar": [f"Vertebra L{i}" for i in range(1, 6)],
    "pelvis": ["Hip bone.l", "Hip bone.r", "Sacrum"],
    **{
        k + "_" + side: [x + "." + side for x in parts.split("|")]
        for k, parts in side_names.items()
        for side in "rl"
    },
}

for omitted in ("hand_l", "scapula_l", "forearm_l", "humerus_l", "clavicle_l"):
    del landmarks[omitted]
