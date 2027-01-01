"""Named original Z-Anatomy curve objects. Only explicitly supplied sides are allowed."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    key: str
    label: str
    source: str
    latin: str
    view: str
    side: str
    aliases: tuple[str, ...]
    indices: tuple[int, ...] | None = None


def entries():
    rows = []

    def add(
        key, label, source, latin, view="front", aliases=(), indices=None, both=True
    ):
        for suffix, side, prefix in (("r", "right", "右"), ("l", "left", "左")):
            if not both and side == "left":
                continue
            extra = tuple(
                prefix + a
                if not a.isascii()
                else ("Right " if suffix == "r" else "Left ") + a
                for a in aliases
            )
            rows.append(
                Entry(
                    key + "_" + suffix,
                    prefix + label,
                    source + "." + suffix,
                    latin,
                    side if view == "side" else view,
                    side,
                    extra,
                    indices,
                )
            )

    # The two sides are separate named objects sharing the same source curve.
    add("sciatic_nerve", "坐骨神经", "Sciatic nerve", "Nervus ischiadicus", "back")
    add("tibial_nerve", "胫神经", "Tibial nerve", "Nervus tibialis", "back")
    add(
        "common_fibular_nerve",
        "腓总神经",
        "Common fibular nerve",
        "Nervus fibularis communis",
        "side",
        ("common peroneal nerve", "Nervus peroneus communis"),
    )
    add(
        "superficial_fibular_nerve",
        "腓浅神经",
        "Superficial fibular nerve",
        "Nervus fibularis superficialis",
        "side",
        ("superficial peroneal nerve",),
    )
    add(
        "deep_fibular_nerve",
        "腓深神经",
        "Deep fibular nerve",
        "Nervus fibularis profundus",
        "front",
        ("deep peroneal nerve",),
    )
    add(
        "deep_fibular_nerve_muscular_branches",
        "腓深神经肌支",
        "Muscular branches of deep fibular nerve",
        "Rami musculares nervi fibularis profundi",
    )
    add(
        "medial_sural_cutaneous_nerve",
        "腓肠内侧皮神经",
        "Medial sural cutaneous nerve",
        "Nervus cutaneus medialis surae",
        "back",
    )
    add(
        "sural_communicating_branch",
        "腓总神经腓肠交通支",
        "Sural communicating branch of common fibular nerve",
        "Ramus communicans suralis nervi fibularis communis",
        "back",
        ("腓肠交通支",),
    )
    add("sural_nerve", "腓肠神经", "Sural nerve", "Nervus suralis", "back")
    add(
        "medial_plantar_nerve",
        "足底内侧神经（近段）",
        "Medial plantar nerve",
        "Nervus plantaris medialis",
        "side",
        ("足底内侧神经",),
        indices=(0,),
    )
    add(
        "medial_dorsal_cutaneous_nerve",
        "足背内侧皮神经",
        "Medial dorsal cutaneous nerve of foot",
        "Nervus cutaneus medialis dorsalis pedis",
    )
    add(
        "intermediate_dorsal_cutaneous_nerve",
        "足背中间皮神经",
        "Intermediate dorsal cutaneous nerve of foot",
        "Nervus cutaneus intermedius dorsalis pedis",
    )
    add(
        "superior_gluteal_nerve",
        "臀上神经",
        "Superior gluteal nerve",
        "Nervus gluteus superior",
        "back",
    )
    add(
        "nerve_to_piriformis",
        "梨状肌神经",
        "Nerve to piriformis muscle",
        "Nervus musculi piriformis",
        "back",
    )
    add(
        "nerve_to_quadratus_femoris",
        "股方肌神经",
        "Nerve to quadratus femoris muscle",
        "Nervus musculi quadrati femoris",
        "back",
    )
    add("femoral_nerve", "股神经", "Femoral nerve", "Nervus femoralis")
    add(
        "anterior_femoral_cutaneous_branches",
        "股神经前皮支",
        "Anterior cutaneous branches of femoral nerve",
        "Rami cutanei anteriores nervi femoralis",
    )
    add(
        "lateral_femoral_cutaneous_nerve",
        "股外侧皮神经",
        "Lateral femoral cutaneous nerve",
        "Nervus cutaneus lateralis femoris",
        "side",
    )
    add("obturator_nerve", "闭孔神经", "Obturator nerve", "Nervus obturatorius")
    add(
        "obturator_nerve_anterior_branch",
        "闭孔神经前支",
        "Anterior branch of obturator nerve",
        "Ramus anterior nervi obturatorii",
    )
    add(
        "obturator_nerve_posterior_branch",
        "闭孔神经后支",
        "Posterior branch of obturator nerve",
        "Ramus posterior nervi obturatorii",
    )
    add(
        "iliohypogastric_nerve",
        "髂腹下神经",
        "Iliohypogastric nerve",
        "Nervus iliohypogastricus",
        "side",
    )
    add(
        "ilioinguinal_nerve",
        "髂腹股沟神经",
        "Ilio-inguinal nerve",
        "Nervus ilioinguinalis",
        "side",
        ("ilioinguinal nerve",),
    )
    add(
        "genitofemoral_nerve",
        "生殖股神经",
        "Genitofemoral nerve",
        "Nervus genitofemoralis",
    )
    add(
        "femoral_branch_genitofemoral_nerve",
        "生殖股神经股支",
        "Femoral branch of genitofemoral nerve",
        "Ramus femoralis nervi genitofemoralis",
    )
    add(
        "sympathetic_trunk",
        "交感干（颈胸段）",
        "Sympathetic trunk",
        "Truncus sympathicus",
        "front",
        ("交感干", "交感链", "交感神经干", "交感神经链"),
    )
    add(
        "sympathetic_nerves",
        "交感神经分支（部分）",
        "Sympathetic nerves",
        "Nervi sympathici",
        "side",
        ("交感神经分支",),
        indices=tuple(i for i in range(19) if i not in (1, 7, 13)),
    )

    # Existing left arm coverage comes from the separate BodyParts3D extension.
    def right(key, label, source, latin, view="front", aliases=(), indices=None):
        add(key, label, source, latin, view, aliases, indices, False)

    right(
        "brachial_plexus_roots",
        "臂丛根（部分）",
        "Roots of brachial plexus",
        "Radices plexus brachialis",
        aliases=("臂丛神经根", "臂丛根"),
        indices=(0, 1, 2, 3),
    )
    for k, e, z, l in [
        ("superior", "Superior", "上", "superior"),
        ("middle", "Middle", "中", "medius"),
        ("inferior", "Inferior", "下", "inferior"),
    ]:
        right(
            f"brachial_plexus_{k}_trunk",
            f"臂丛{z}干",
            f"{e} trunk of brachial plexus",
            f"Truncus {l} plexus brachialis",
            aliases=(f"臂丛神经{z}干",),
        )
        for division, zh in [("Anterior", "前"), ("Posterior", "后")]:
            lat = {
                "superior": "superioris",
                "middle": "medii",
                "inferior": "inferioris",
            }[k]
            right(
                f"brachial_plexus_{k}_trunk_{division.lower()}_division",
                f"臂丛{z}干{zh}股",
                f"{division} division of {k} trunk of brachial plexus",
                f"Divisio {division.lower()} trunci {lat} plexus brachialis",
            )
    right(
        "brachial_plexus_posterior_cord",
        "臂丛后束",
        "Posterior cord of brachial plexus",
        "Fasciculus posterior plexus brachialis",
        "back",
        ("臂丛神经后束",),
    )
    right("median_nerve", "正中神经", "Median nerve", "Nervus medianus")
    right("ulnar_nerve", "尺神经", "Ulnar nerve", "Nervus ulnaris", "side")
    right("axillary_nerve", "腋神经", "Axillary nerve", "Nervus axillaris", "back")
    right(
        "musculocutaneous_nerve",
        "肌皮神经",
        "Musculocutaneous nerve",
        "Nervus musculocutaneus",
    )
    right(
        "long_thoracic_nerve",
        "胸长神经干",
        "Long thoracic nerve",
        "Nervus thoracicus longus",
        "side",
        ("胸长神经",),
    )
    right(
        "suprascapular_nerve",
        "肩胛上神经",
        "Suprascapular nerve",
        "Nervus suprascapularis",
        "back",
    )
    right(
        "subclavian_nerve",
        "锁骨下肌神经干",
        "Subclavian nerve",
        "Nervus subclavius",
        "front",
        ("锁骨下肌神经",),
    )
    right(
        "superior_subscapular_nerve",
        "上肩胛下神经",
        "Superior subscapular nerve",
        "Nervus subscapularis superior",
        "back",
        ("肩胛下神经上支",),
    )
    right(
        "inferior_subscapular_nerve",
        "下肩胛下神经",
        "Inferior subscapular nerve",
        "Nervus subscapularis inferior",
        "back",
        ("肩胛下神经下支",),
    )
    right(
        "thoracodorsal_nerve",
        "胸背神经",
        "Thoracodorsal nerve",
        "Nervus thoracodorsalis",
        "back",
    )
    right(
        "medial_pectoral_nerve",
        "胸内侧神经",
        "Medial pectoral nerve",
        "Nervus pectoralis medialis",
    )
    right(
        "axillary_nerve_muscular_branches",
        "腋神经肌支",
        "Muscular branches of axillary nerve",
        "Rami musculares nervi axillaris",
        "back",
    )
    right(
        "superior_lateral_brachial_cutaneous_nerve",
        "臂外侧上皮神经",
        "Superior lateral brachial cutaneous nerve",
        "Nervus cutaneus lateralis superior brachii",
        "side",
    )
    right(
        "inferior_lateral_brachial_cutaneous_nerve",
        "臂外侧下皮神经",
        "Inferior lateral brachial cutaneous nerve",
        "Nervus cutaneus lateralis inferior brachii",
        "side",
    )
    right(
        "medial_brachial_cutaneous_nerve",
        "臂内侧皮神经",
        "Medial brachial cutaneous nerve",
        "Nervus cutaneus medialis brachii",
    )
    right(
        "medial_antebrachial_cutaneous_nerve",
        "前臂内侧皮神经",
        "Medial antebrachial cutaneous nerve",
        "Nervus cutaneus medialis antebrachii",
    )
    right(
        "lateral_antebrachial_cutaneous_nerve",
        "前臂外侧皮神经",
        "Lateral antebrachial cutaneous nerve",
        "Nervus cutaneus lateralis antebrachii",
        "side",
    )
    right(
        "posterior_antebrachial_cutaneous_nerve",
        "前臂后皮神经",
        "Posterior antebrachial cutaneous nerve",
        "Nervus cutaneus posterior antebrachii",
        "back",
    )
    right(
        "anterior_interosseous_nerve",
        "前臂骨间前神经",
        "Anterior interosseous nerve of forearm",
        "Nervus interosseus anterior antebrachii",
        "front",
        ("骨间前神经",),
    )
    right(
        "posterior_interosseous_nerve",
        "前臂骨间后神经",
        "Posterior interosseous nerve of forearm",
        "Nervus interosseus posterior antebrachii",
        "back",
        ("骨间后神经",),
    )
    for nerve, zh, lat in [
        ("radial", "桡", "radialis"),
        ("ulnar", "尺", "ulnaris"),
        ("median", "正中", "mediani"),
    ]:
        right(
            f"{nerve}_nerve_muscular_branches",
            f"{zh}神经肌支",
            f"Muscular branches of {nerve} nerve",
            f"Rami musculares nervi {lat}",
        )
        if nerve != "median":
            right(
                f"{nerve}_nerve_deep_branch",
                f"{zh}神经深支",
                f"Deep branch of {nerve} nerve",
                f"Ramus profundus nervi {lat}",
            )
            right(
                f"{nerve}_nerve_superficial_branch",
                f"{zh}神经浅支",
                f"Superficial branch of {nerve} nerve",
                f"Ramus superficialis nervi {lat}",
            )
        if nerve != "radial":
            right(
                f"{nerve}_nerve_palmar_branch",
                f"{zh}神经掌支",
                f"Palmar branch of {nerve} nerve",
                f"Ramus palmaris nervi {lat}",
            )
            right(
                f"{nerve}_nerve_palmar_digital_common",
                f"{zh}神经指掌侧总支",
                f"Common palmar digital branches of {nerve} nerve",
                f"Rami digitales palmares communes nervi {lat}",
                "front",
                (f"{zh}神经指掌侧总神经",),
            )
    return rows
