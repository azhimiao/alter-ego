"""Explicit BodyParts3D 4.3 selection. Side is the subject's own side."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Structure:
    key: str
    ids: tuple[int, ...]
    label: str
    english: str
    latin: str
    side: str
    view: str
    aliases: tuple[str, ...]
    level: float | None


def select():
    result = []

    def add(key, ids, label, english, latin, aliases=(), *, right=None, view="side",
            level=None, side="left"):
        def create(group, where):
            prefix = "左" if where == "left" else "右"
            name = f"{key}_{where[0]}"
            # Natural-language aliases stay side-specific for bilateral structures.
            synonyms = [prefix + "侧" + label, f"{where}_{key}"]
            synonyms += [prefix + a for a in aliases]
            result.append(Structure(
                name, group if isinstance(group, tuple) else (group,),
                prefix + label, f"{where.title()} {english}", latin,
                where, where if view == "side" else view,
                tuple(dict.fromkeys(synonyms)), level,
            ))
        create(ids, side)
        if right is not None:
            create(right, "right")

    # A level constrains only the picking anchor on a long existing mesh.
    add("vagus_nerve", 3926, "迷走神经干", "vagus nerve trunk", "Nervus vagus",
        ("迷走神经", "第十脑神经", "第十对脑神经", "CN X"), right=4024, level=1.47)
    add("recurrent_laryngeal_nerve", 3923, "喉返神经干", "recurrent laryngeal nerve trunk",
        "Nervus laryngeus recurrens", ("喉返神经",), right=4021, view="front")
    add("accessory_nerve", 3928, "副神经干", "accessory nerve trunk", "Nervus accessorius",
        ("副神经", "第十一脑神经", "第十一对脑神经", "CN XI"), right=4025, level=1.505)
    add("phrenic_nerve", (4157, 4279), "膈神经干", "phrenic nerve trunk",
        "Nervus phrenicus", ("膈神经", "横膈神经"), level=1.356, view="front")
    add("phrenic_pericardial_branch", 4226, "膈神经心包支", "pericardial branch of phrenic nerve",
        "Ramus pericardiacus", right=4156, view="front")
    add("phrenicoabdominal_branches", 4291, "膈神经膈腹支", "phrenicoabdominal branches",
        "Rami phrenicoabdominales", side="right", view="front")

    for rank in range(1, 9):
        suffix = "" if rank == 1 else "干"
        add(f"cervical_nerve_{rank}", 4259 + rank,
            f"第{'一二三四五六七八'[rank-1]}颈神经{suffix}（C{rank}）",
            f"cervical nerve C{rank}", f"Nervus cervicalis C{rank}",
            (f"第{rank}颈神经", f"C{rank}神经", f"C{rank}颈神经"), view="back")
    add("lesser_occipital_nerve", 4221, "枕小神经", "lesser occipital nerve",
        "Nervus occipitalis minor", view="back")
    add("great_auricular_nerve", 4173, "耳大神经干", "great auricular nerve trunk",
        "Nervus auricularis magnus", ("耳大神经",))
    add("transverse_cervical_nerve", 4257, "颈横神经", "transverse cervical nerve",
        "Nervus transversus cervicalis")
    add("supraclavicular_nerve", 4244, "锁骨上神经", "supraclavicular nerve",
        "Nervi supraclaviculares", view="front")
    add("ansa_cervicalis_superior_root", 4289, "颈袢上根", "superior root of ansa cervicalis",
        "Radix superior ansae cervicalis", ("颈襻上根",))
    add("ansa_cervicalis_inferior_root", 4272, "颈袢下根", "inferior root of ansa cervicalis",
        "Radix inferior ansae cervicalis", ("颈襻下根",))

    for rank, number, inter, cutaneous in [(1, 4245, 4174, (4159, 4209)),
                                           (2, 4248, 4178, (4163, 4213))]:
        numeral = "一二"[rank - 1]
        add(f"thoracic_nerve_{rank}", number, f"第{numeral}胸神经干（T{rank}）",
            f"thoracic nerve T{rank}", f"Nervus thoracicus T{rank}",
            (f"第{rank}胸神经", f"T{rank}神经"), view="back")
        add(f"intercostal_nerve_{rank}", inter, f"第{numeral}肋间神经干", f"intercostal nerve {rank}",
            f"Nervus intercostalis {rank}", (f"第{rank}肋间神经",))
        add(f"intercostal_{rank}_anterior_cutaneous_branch", cutaneous, f"第{numeral}肋间神经前皮支",
            f"anterior cutaneous branch of intercostal nerve {rank}",
            "Ramus cutaneus anterior", view="front")
    add("intercostal_1_lateral_cutaneous_branch", 4197, "第一肋间神经外侧皮支",
        "lateral cutaneous branch of first intercostal nerve", "Ramus cutaneus lateralis")
    add("intercostobrachial_nerve", 4185, "肋间臂神经（T2）", "intercostobrachial nerve (T2)",
        "Nervus intercostobrachialis", ("肋间臂神经",))

    for num, en, zh, term in [(4290, "superior", "上", "superior"),
                               (4276, "middle", "中", "medius"),
                               (4273, "inferior", "下", "inferior")]:
        add(f"brachial_plexus_{en}_trunk", num, f"臂丛{zh}干", f"{en} trunk of brachial plexus",
            f"Truncus {term} plexus brachialis", (f"臂丛神经{zh}干",), view="front")
    for num, en, zh, term in [(4274, "lateral", "外侧", "lateralis"),
                               (4275, "medial", "内侧", "medialis"),
                               (4280, "posterior", "后", "posterior")]:
        add(f"brachial_plexus_{en}_cord", num, f"臂丛{zh}束", f"{en} cord of brachial plexus",
            f"Fasciculus {term} plexus brachialis", (f"臂丛神经{zh}束",),
            view="back" if num == 4280 else "front")
    add("long_thoracic_nerve", 4222, "胸长神经干", "long thoracic nerve trunk",
        "Nervus thoracicus longus", ("胸长神经",))
    add("medial_pectoral_nerve", 4223, "胸内侧神经", "medial pectoral nerve",
        "Nervus pectoralis medialis", view="front")
    add("subclavian_nerve", 4241, "锁骨下肌神经干", "nerve to subclavius",
        "Nervus subclavius", ("锁骨下肌神经",), view="front")
    add("superior_subscapular_nerve", 4242, "上肩胛下神经", "superior subscapular nerve",
        "Nervus subscapularis superior", ("肩胛下神经上支",), view="back")
    add("thoracodorsal_nerve", 4256, "胸背神经", "thoracodorsal nerve",
        "Nervus thoracodorsalis", view="back")
    add("axillary_nerve", (4171, 4243), "腋神经", "axillary nerve", "Nervus axillaris",
        view="back")
    add("musculocutaneous_nerve", 4225, "肌皮神经", "musculocutaneous nerve",
        "Nervus musculocutaneus", level=1.216, view="front")
    add("radial_nerve", (4240, 4172), "桡神经", "radial nerve", "Nervus radialis",
        view="back", level=1.195)
    add("median_nerve", 4224, "正中神经", "median nerve", "Nervus medianus",
        view="front", level=1.030)
    add("ulnar_nerve", 4258, "尺神经", "ulnar nerve", "Nervus ulnaris", level=1.127)
    add("anterior_interosseous_nerve", 4158, "前臂骨间前神经", "anterior interosseous nerve",
        "Nervus interosseus antebrachii anterior", ("骨间前神经",), view="front")
    add("palmar_digital_branches", (4281, 4283, 4285, 4286, 4287), "正中神经指掌侧固有支（部分）",
        "proper palmar digital branches of median nerve (subset)",
        "Nervi digitales palmares proprii", ("掌侧指神经", "指掌侧固有神经"), view="front")

    # Extra cranial branches are distinct from the orbital group in the base atlas.
    add("trigeminal_nerve", 3980, "三叉神经干", "trigeminal nerve trunk",
        "Nervus trigeminus", ("三叉神经", "CN V"), right=4038)
    add("maxillary_nerve", 3954, "上颌神经干", "maxillary nerve trunk",
        "Nervus maxillaris", ("上颌神经", "V2神经"), right=3988)
    add("mandibular_nerve", 3951, "下颌神经", "mandibular nerve",
        "Nervus mandibularis", ("V3神经",), right=3985)
    add("inferior_alveolar_nerve", 3942, "下牙槽神经干", "inferior alveolar nerve trunk",
        "Nervus alveolaris inferior", ("下牙槽神经",), right=3903)
    add("buccal_nerve", 3935, "颊神经", "buccal nerve",
        "Nervus buccalis", ("下颌神经颊支",), right=3897)
    add("masseteric_nerve", 3953, "咬肌神经", "masseteric nerve", "Nervus massetericus", right=3987)
    add("lingual_nerve", 3949, "舌神经干", "lingual nerve trunk",
        "Nervus lingualis", ("舌神经",), right=3984)
    add("mental_nerve", 3956, "颏神经", "mental nerve",
        "Nervus mentalis", right=3990, view="front")
    add("facial_nerve", 3938, "面神经干", "facial nerve trunk",
        "Nervus facialis", ("面神经", "CN VII"), right=3899)
    add("buccal_branch_facial_nerve", 3934, "面神经颊支", "buccal branch of facial nerve",
        "Rami buccales nervi facialis", right=3896)
    add("posterior_auricular_nerve", 3973, "耳后神经干", "posterior auricular nerve trunk",
        "Nervus auricularis posterior", ("耳后神经",), right=4001)
    add("posterior_auricular_occipital_branch", 3964, "耳后神经枕支",
        "occipital branch of posterior auricular nerve", "Ramus occipitalis", right=3998, view="back")
    add("glossopharyngeal_nerve", 3939, "舌咽神经", "glossopharyngeal nerve",
        "Nervus glossopharyngeus", ("CN IX",))
    add("hypoglossal_nerve", 3941, "舌下神经干", "hypoglossal nerve trunk",
        "Nervus hypoglossus", ("舌下神经", "CN XII"), right=4027)
    return result


# Components are identified by topology, never by drawing a substitute path.
KEEP_LARGEST = {3923, 4224, 4240, 4273, 4275}
EXCLUDED = {
    "side_conflict": [3901],
    "outside_shell": [3893, 3898, 3931, 3936, 3952, 3979, 3982, 3986, 4040, 4041,
                      4268, 4269, 4270, 4271, 4278, 4282, 4284],
    "base_atlas": [4426],
}
