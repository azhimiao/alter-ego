"""Selected objects from BodyParts3D, compatibility version 4.3 (FJ IDs).

Keep this explicit. FMA IDs alone can match duplicate representations, e.g.
the lungs include more than one mesh with the same source segment name.
"""
from __future__ import annotations

HEAD = {
    "brain": [
        1732,1733,1744,1745,1750,1751,1754,1757,1758,1776,
        1787,1788,1789,1790,1797,1798,1800,1801,1802,1805,
        1806,1823,1833,1834,1841,1842,
        *[str(i)+suffix for i in (7462,7463,*range(7465,7470),
                                   *range(7471,7477),7478,7479)
          for suffix in ("","M")],
    ],
    "amygdala_l":[1753], "amygdala_r":[1829],
    "hippocampus_l":[1759], "hippocampus_r":[1807],
    "insula_l":[1748], "insula_r":[1749],
    "cingulate_l":[7470], "cingulate_r":["7470M"],
    "hypothalamus":[1760,1808], "thalamus_l":[1782], "thalamus_r":[1827],
    "corpus_callosum":[1742], "pineal":[1795], "pituitary":[1796],
    "cerebellum":[1781,1830],
    "brainstem":[1769,1831,1770,1817,1775,1822],
}
TRUNK = {
    "lung_l":list(range(6595,6604)), "lung_r":list(range(6604,6613)),
    "bronchi":[6533,6583], "trachea":[2541],
    "pulmonary_vessels":[2924,2925,2933,2944,2950,2955,2966,3019,3020,3040],
    "heart":[2417,2418,2419,2420,2421,*range(2426,2440)],
    "aorta":[3411,3413,3427],
    "vena_cava_inferior":[3441,3659], "vena_cava_superior":[3645],
    "thyroid":[3670,3671,3672], "thymus":[3150,3151],
    "spleen":[2561], "esophagus":[2563], "stomach":[2564], "appendix":[2565],
    "liver":[2816,*range(2818,2825)], "pancreas":[2629],
    "colon":[2566,2567,2571,2572], "small_intestine":list(range(2573,2629)),
    "kidney_l":[3145], "kidney_r":[3147], "adrenal_l":[3129], "adrenal_r":[3130],
    "ureter_l":[3144], "ureter_r":[3146], "bladder":[3149],
    "spine_cervical":[3176,3177,3161,3164,3167,3170,3172],
    "spine_thoracic":[3158,3160,3163,3166,3169,3171,3173,3174,3175,3154,3155,3156],
    "spine_lumbar":[3157,3159,3162,3165,3168],
    "intervertebral_discs":list(range(3202,3225)),
    "sternum":[3153,3178,3290],
    "costal_cartilage":[3239,3242,3245,3248,3251,3254,3255,3333,3335,3337,
                        3339,3341,3343,3345,3667,3668,3669,"3667M","3668M","3669M"],
    "pelvis":[3152,3288,3393],
    "clavicle_l":[3237], "clavicle_r":[3362],
    "humerus_l":[3262], "humerus_r":[3368],
    "forearm_l":[3277,3286], "forearm_r":[3349,3391],
}
for key,ids in {"trapezius":[1520,1521,1554],
                "deltoid":[1467,1468,1513],
                "chest_muscles":[1446,1447,1464]}.items():
    TRUNK[key+"_l"] = [str(i)+"M" for i in ids]
    TRUNK[key+"_r"] = ids
LEGS = {
    "femur_l":[3259], "femur_r":[3365],
    "lower_leg_l":[3260,3282], "lower_leg_r":[3366,3387],
}
# The cord uses the same registration as adjacent nerve rootlets.
SPINAL = {"spinal_cord":[4426]}
OBJECTS = {**HEAD, **TRUNK, **LEGS, **SPINAL}
IDS = sorted({"FJ"+str(i) for group in OBJECTS.values() for i in group} | {"FJ2810"})

# Soft tissues near the axilla often have an inverted warp in the original
# template. Carry them through the same regularisation as the new upper bones.
REMAP = set(TRUNK) | {"diaphragm","abdominal_muscles","arteries_thorax",
                       "veins_thorax","coronary_arteries","larynx","gallbladder"} | {
    prefix+"_"+side for side in ("l","r") for prefix in (
        "back_muscles","shoulder_muscles","neck_muscles","upper_arm_muscles",
        "scapula","ribs","intercostals","rotator_cuff",
    )
}
# Caps are per output mesh. Each distinct source object gets a guaranteed
# minimum number of triangles before merging (see build.py).
CAPS = {
    "brain":50000, "cerebellum":9500, "brainstem":7000,
    "corpus_callosum":2950, "cingulate":4100, "insula":2000,
    "hypothalamus":1550, "thyroid":3600, "thymus":1600, "adrenal":1320,
    "lung":13500, "heart":19400, "bronchi":3450, "trachea":2420,
    "spinal_cord":5300, "pulmonary_vessels":4830, "aorta":3100,
    "liver":13000, "colon":8500, "small_intestine":11400, "pancreas":3070,
    "spine_cervical":9500, "spine_thoracic":14500, "spine_lumbar":10000,
    "intervertebral_discs":5900, "sternum":3070, "costal_cartilage":6200,
    "pelvis":8100, "trapezius":7200, "deltoid":3900, "chest_muscles":4300,
    "skull":24700, "intercostals":15500, "abdominal_muscles":13800,
    "back_muscles":14100, "neck_muscles":7100, "shoulder_muscles":7800,
    "ribs":13300, "breast":11900, "eye":8900, "cranial_nerves":10400,
    "pharynx":6700, "larynx":7200, "pelvic_floor":6100, "teeth":7350,
    "arteries_pelvis":6200, "arteries_thorax":9200, "arteries_abdomen":8500,
    "arteries_head":9700, "arteries_arm":6100, "arteries_leg":9350,
    "veins_thorax":9300, "veins_abdomen":8150, "veins_pelvis":9900,
    "veins_arm":6900, "veins_leg":9630, "forearm_muscles":8600,
}


def budget(key, total):
    stem = key[:-2] if key.endswith(("_l","_r")) else key
    return min(CAPS.get(stem,total),total)

