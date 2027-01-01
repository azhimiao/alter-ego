"""Bilingual structure catalogue and human-centred spatial aliases."""
from __future__ import annotations
import copy
import csv
import json
import sys
from pathlib import Path

import numpy as np

from modelio import SEXES, HEIGHT, read

HERE = Path(__file__).resolve().parent
SYSTEM_EXTRA = {
    "costal_cartilage": "skeleton",
    "intervertebral_discs": "skeleton",
    "thyroid": "organs",
    "corpus_callosum": "organs",
    "pineal": "organs",
    "hypothalamus": "organs",
    **{f"{prefix}_{side}": "organs" for side in "lr"
       for prefix in ("amygdala", "hippocampus", "thalamus", "insula", "cingulate")},
}
JOINT_BONES = {
    "shoulder": ["scapula_", "humerus_"],
    "elbow": ["humerus_", "forearm_"],
    "wrist": ["forearm_", "hand_"],
    "hip": ["pelvis", "femur_"],
    "knee": ["femur_", "patella_", "lower_leg_"],
    "ankle": ["lower_leg_", "foot_"],
}
NEURAL = {
    "brain", "brainstem", "cerebellum", "pituitary", "eye", "amygdala",
    "hippocampus", "thalamus", "hypothalamus", "corpus_callosum", "pineal", "insula", "cingulate"
}
BACK = {
    "spine_cervical", "spine_thoracic", "spine_lumbar", "spinal_cord", "trapezius",
    "intervertebral_discs", "scapula", "back_muscles", "rotator_cuff", "hamstrings", "calf", "gluteal",
    "kidney", "adrenal", "ureter", "cerebellum", "shoulder_muscles"
}
LATERAL = {"ear", "temple", "cheek", "insula", "deltoid", "spleen"}
SIDES = {"l": ("left", "左"), "r": ("right", "右")}


def dump(path, value):
    # Human-readable one-record-per-line output eases review and registry diffs.
    opts = {"ensure_ascii": False, "allow_nan": False, "separators": (",", ":")}
    if isinstance(value, list):
        lines = [json.dumps(x, **opts) for x in value]
        text = "[\n  " + ",\n  ".join(lines) + "\n]\n"
    else:
        lines = [json.dumps(k) + ": " + json.dumps(v, **opts) for k,v in value.items()]
        text = "{\n  " + ",\n  ".join(lines) + "\n}\n"
    path.write_text(text, encoding="utf-8")


def snap(vertices, target, scale=(1., 1., 1.)):
    delta = (vertices - np.asarray(target)) * scale
    return vertices[np.argmin((delta*delta).sum(axis=1))]


def point(v):
    return np.round(np.asarray(v, dtype=float), 5).tolist()


def catalog(cache: Path, src: Path):
    rows = json.loads((src / "catalog.json").read_text("utf-8"))
    rows = [v for v in rows if v["key"] != "reproductive"]
    rows += [{"key":key,"system":system} for key,system in SYSTEM_EXTRA.items()]
    with (HERE / "structures.tsv").open("r", encoding="utf-8-sig", newline="") as fp:
        terms = {row["key"]: row for row in csv.DictReader(fp, delimiter="\t")}
    body = {s:{p.stem:read(p).p for p in sorted((cache/s).glob("*.bin"))} for s in SEXES}
    data = []
    anchors = {}
    for source in rows:
        key,system = source["key"],source["system"]
        paired = key.endswith(("_l", "_r"))
        stem = key[:-2] if paired else key
        term = terms[stem]
        side, prefix = SIDES[key[-1]] if paired else ("center","")
        view = "back" if stem in BACK else side if paired and stem in LATERAL else "front"
        label = prefix + term["label"]
        aliases = [prefix+x for x in (term["aliases"] or "").split()]
        if system == "joints":
            meshes = [k + key[-1] if k.endswith("_") else k for k in JOINT_BONES[stem]]
        else:
            meshes = [key]
        layer = (
            "surface" if system == "skin"
            else "muscle" if system in ("muscles", "skeleton", "joints")
            else "neural" if system == "nerves" or stem in NEURAL
            else "visceral"
        )
        entry = dict(label=label, layer=layer, meshes=meshes, side=side, view=view,
                     male=None, female=None, radius=.043, aliases=aliases)
        for sex in SEXES:
            if not all(k in body[sex] for k in meshes):
                continue
            if system == "joints":
                entry[sex] = source["anchor" if sex == "male" else "anchorFemale"]
                entry["radius"] = .088 if stem in ("hip","shoulder","knee") else .068
                continue
            q = body[sex][key]
            center = .5*(q.min(axis=0) + q.max(axis=0))
            # Geometric medians and bounds prevent dense tendons skewing the camera.
            target = snap(q, .62*center + .38*np.median(q, axis=0))
            if key == "skin":
                target = [0., HEIGHT[sex]/2, 0.]
            if stem == "trapezius":
                target = snap(q, [(1 if side=="left" else -1) * .095,
                                  1.428 if sex=="male" else 1.337, -.083])
            elif stem == "gluteal":
                target = snap(q, [(1 if side=="left" else -1) * .09,
                                  .885 if sex=="male" else .835, -.102])
            elif stem in ("calf", "shin_muscles"):
                target = snap(q, [(1 if side=="left" else -1) * .098,
                                  .285 if sex=="male" else .268,
                                  -.088 if stem=="calf" else .01])
            elif stem == "pulmonary_vessels":
                target = snap(q, [0.,1.341 if sex=="male" else 1.246,.004])
            elif stem == "larynx":
                target = snap(q, [0.,1.49 if sex=="male" else 1.394,.014])
            entry[sex] = point(target)
            extent = np.max(np.ptp(q,axis=0))
            entry["radius"] = max(entry["radius"],round(float(extent)*.53,4))
        assert entry["male"] or entry["female"], key
        en = (side.title()+" " if paired else "") + term["en"]
        data.append(dict(key=key,en=en,latin=term["latin"] or "",system=system,**entry))
        anchors[key] = entry
    augment(anchors, body)
    return data, anchors


def augment(A, body):
    def reg(key, label, layer, meshes, aliases="", view="front", side="center",
            targets=None, radius=.1, nearest=None):
        item = dict(label=label, layer=layer, meshes=meshes, side=side, view=view,
                    male=None, female=None, radius=radius, aliases=aliases.split())
        for i, sex in enumerate(SEXES):
            if not all(m in body[sex] for m in meshes):
                continue
            if targets is None:
                location = np.mean([A[m][sex] for m in meshes],axis=0)
            else:
                location = targets[i]
            if nearest:
                location = snap(body[sex][nearest],location)
            item[sex] = point(location)
        assert item["male"] or item["female"], key
        A[key] = item

    # For unknown laterality, use a midpoint to frame *both* sides in view.
    # This midpoint is not an assertion that a symptom lies on the midline.
    for k in tuple(A):
        if not k.endswith("_l") or k[:-1]+"r" not in A:
            continue
        stem = k[:-2]
        l, r = A[k], A[k[:-1]+"r"]
        for side,item in (("left",l),("right",r)):
            A[side+"_"+stem] = copy.deepcopy(item)
        aliases = " ".join(x[1:] for x in l["aliases"] if x.startswith("左"))
        rad = max(l["radius"], r["radius"], abs((l["male"] or l["female"])[0])+.055)
        if stem not in A:
            reg(stem,l["label"][1:],l["layer"],list(dict.fromkeys(l["meshes"]+r["meshes"])),
                aliases,"back" if l["view"]=="back" else "front",radius=round(rad,4),
                targets=[np.mean([l[s],r[s]],axis=0) if l[s] else None for s in SEXES])
    for plural, single, label in (("lungs","lung","双肺"),("eyes","eye","双眼"),
                                   ("kidneys","kidney","双肾"),("adrenals","adrenal","双侧肾上腺")):
        A[plural] = dict(copy.deepcopy(A[single]), label=label, aliases=[])
    def plain(key,label,layer,parts,aliases,ym,yf,zm,zf,view="front",radius=.12,nearest=None):
        reg(key,label,layer,parts.split(),aliases,view,
            targets=[[0,ym,zm],[0,yf,zf]],radius=radius,nearest=nearest)
    plain("whole_body","全身","surface","skin","整体 身体 全身上下",.86,.81,0,0,radius=.89)
    plain("head","头部","surface","skin","头 头部",1.607,1.517,0,0,radius=.143)
    plain("face","面部","surface","skin","脸 脸部 面颊",1.564,1.478,.098,.092,nearest="skin")
    plain("forehead","额部","surface","skin","额头 前额 脑门",1.641,1.552,.097,.095,nearest="skin")
    plain("prefrontal","前额区（示意）","neural","brain","前额叶 前额皮质",1.642,1.557,.075,.072,nearest="brain")
    plain("jaw","下颌","muscle","mandible","下巴 下颚",1.52,1.433,.08,.07,nearest="mandible")
    plain("nose","鼻部","surface","skin","鼻子 鼻尖",1.564,1.477,.111,.105,nearest="skin")
    plain("throat","咽喉部","visceral","larynx pharynx","咽喉 喉咙 嗓子",1.505,1.409,.01,.01)
    plain("neck","颈部","muscle","neck_muscles_l neck_muscles_r spine_cervical","脖子 脖颈 颈部",1.46,1.373,0,0)
    plain("nape","后颈部","muscle","spine_cervical trapezius_l trapezius_r","后颈 脖子后面 颈后",1.478,1.392,-.09,-.074,"back")
    plain("spine","脊柱","muscle","spine_cervical spine_thoracic spine_lumbar","脊梁 椎骨",1.267,1.183,-.069,-.044,"back",.32)
    plain("chest","胸部","surface","skin","胸口 前胸 胸部",1.299,1.21,.128,.113,nearest="skin",radius=.174)
    plain("back","背部","muscle","back_muscles_l back_muscles_r spine_thoracic","后背 背部",1.216,1.141,-.105,-.09,"back",.21)
    plain("upper_back","上背部","muscle","trapezius_l trapezius_r spine_thoracic","肩胛间 上背",1.345,1.261,-.123,-.1,"back",.179)
    plain("lower_back","下背部","muscle","spine_lumbar back_muscles_l back_muscles_r","下背 后腰 腰背",1.055,1.014,-.087,-.073,"back",.139)
    plain("waist","腰部","muscle","spine_lumbar back_muscles_l back_muscles_r","腰部 腰间 腰",1.07,1.015,-.091,-.07,"back",.17)
    A["lumbar"] = copy.deepcopy(A["spine_lumbar"])
    plain("abdomen","腹部","surface","skin","腹部 肚子 肚皮",1.041,.99,.12,.095,nearest="skin",radius=.177)
    plain("upper_abdomen","上腹部","surface","skin","上腹 上腹部 心窝",1.155,1.083,.128,.105,nearest="skin")
    plain("lower_abdomen","下腹部","surface","skin","小腹 下腹 下腹部",.939,.887,.104,.09,nearest="skin")
    A["belly"] = copy.deepcopy(A["abdomen"])
    plain("pelvic","盆腔区域","muscle","pelvis pelvic_floor","盆腔 骨盆区",.907,.85,0,0,radius=.162)
    plain("fat","皮下脂肪（体表示意）","surface","skin","脂肪 皮下脂肪 脂肪层",1.053,.992,.11,.093,nearest="skin",radius=.184)
    plain("breathing","呼吸系统","visceral","lung_l lung_r trachea bronchi diaphragm","呼吸 呼吸道",1.281,1.183,.032,.019,radius=.197)
    # Clinical region targets are not aliases for an isolated disease structure.
    for label,stem,alias,parts,layer,view,p1,p2,near,rad in REGIONS:
        for s, (side,prefix) in SIDES.items():
            mult = 1 if s=="l" else -1
            names = [name.replace("@",s) for name in parts.split()]
            reg(side+"_"+stem, prefix+label, layer, names, " ".join(prefix+x for x in alias.split()),
                side if view=="side" else view, side,
                [[mult*p[0],p[1],p[2]] for p in (p1,p2)],rad,near.replace("@",s) or None)
        if stem not in ("waist","back","neck","chest","abdomen"):
            l,r = A["left_"+stem],A["right_"+stem]
            reg(stem,label,layer,list(dict.fromkeys(l["meshes"]+r["meshes"])),alias,
                "back" if view=="back" else "front",
                targets=[np.mean([l[s],r[s]],axis=0) for s in SEXES],
                radius=round(float(max(rad,abs(l["male"][0])+.061)),4))

# label, canonical id, searchable terms, members, view layer, face, male/female
# seed locations (m), optional exact-mesh snap, camera radius (m).
REGIONS = [
 ("肩部","shoulder","肩 肩膀 肩头 肩部","deltoid_@ trapezius_@ clavicle_@","muscle","front",(.172,1.426,.012),(.163,1.318,-.016),"deltoid_@",.105),
 ("肘部","elbow","肘 肘部 胳膊肘","humerus_@ forearm_@","muscle","front",(.211,1.127,-.008),(.19,1.05,-.008),"humerus_@",.077),
 ("腕部","wrist","手腕 手脖子 腕部","forearm_@ hand_@","muscle","front",(.251,.895,.024),(.205,.828,.018),"forearm_@",.065),
 ("髋部","hip","髋 胯 胯部 髋部","femur_@ pelvis","muscle","front",(.114,.895,-.01),(.112,.854,.005),"femur_@",.10),
 ("膝部","knee","膝 膝盖 膝部 膝头","patella_@ lower_leg_@ femur_@","muscle","front",(.085,.459,.029),(.111,.445,.047),"patella_@",.087),
 ("踝部","ankle","踝 脚踝 踝部","lower_leg_@ foot_@","muscle","front",(.085,.066,-.015),(.126,.069,-.014),"lower_leg_@",.078),
 ("手部","hand","手 手掌 手心","hand_@ hand_muscles_@","muscle","front",(.264,.836,.048),(.205,.763,.035),"hand_@",.105),
 ("上臂","upper_arm","大臂 上臂","upper_arm_muscles_@ humerus_@","muscle","front",(.191,1.227,.004),(.182,1.151,-.007),"upper_arm_muscles_@",.126),
 ("前臂","forearm","小臂 前臂","forearm_muscles_@ forearm_@","muscle","front",(.233,1.015,.021),(.194,.948,.012),"forearm_muscles_@",.133),
 ("手臂","arm","胳膊 手臂 臂部","upper_arm_muscles_@ humerus_@ forearm_muscles_@ forearm_@","muscle","front",(.212,1.12,.013),(.188,1.05,.002),"",.277),
 ("下肢","leg","下肢 腿 腿部","femur_@ lower_leg_@ quadriceps_@ calf_@","muscle","front",(.092,.452,.01),(.114,.433,.024),"",.449),
 ("大腿","thigh","大腿 股部","quadriceps_@ hamstrings_@ femur_@","muscle","front",(.093,.691,.079),(.111,.628,.067),"quadriceps_@",.207),
 ("小腿","calf","小腿 小腿肚 腿肚","calf_@ shin_muscles_@ lower_leg_@","muscle","back",(.091,.297,-.093),(.125,.271,-.076),"calf_@",.192),
 ("胫前区","shin","小腿前侧 胫前","shin_muscles_@ lower_leg_@","muscle","front",(.095,.263,.016),(.116,.255,.029),"shin_muscles_@",.158),
 ("足部","foot","脚 足 脚掌 脚背 足部","foot_@ foot_muscles_@","muscle","side",(.107,.047,.086),(.14,.047,.088),"foot_@",.101),
 ("耳部","ear","耳朵 耳部","skin","surface","side",(.095,1.57,-.026),(.086,1.49,-.016),"skin",.066),
 ("眼部","eye","眼 眼部 眼睛","eye_@","neural","front",(.029,1.593,.069),(.028,1.509,.076),"eye_@",.06),
 ("颞部","temple","太阳穴 颞部","skin","surface","side",(.08,1.61,.048),(.069,1.524,.041),"skin",.068),
 ("面颊","cheek","脸 脸颊 腮帮 面颊","skin","surface","side",(.048,1.553,.071),(.046,1.477,.077),"skin",.079),
 ("颈侧","neck","颈 脖子 颈侧","neck_muscles_@","muscle","side",(.052,1.478,-.003),(.04,1.386,.002),"neck_muscles_@",.084),
 ("胸部","chest","胸 胸口 前胸","skin","surface","front",(.079,1.303,.125),(.071,1.20,.107),"skin",.109),
 ("背部","back","背 后背 背部","back_muscles_@","muscle","back",(.072,1.26,-.113),(.061,1.192,-.104),"back_muscles_@",.131),
 ("腰侧","waist","腰 腰侧","back_muscles_@ abdominal_muscles","muscle","back",(.084,1.066,-.089),(.078,1.022,-.079),"back_muscles_@",.113),
 ("腹部","abdomen","腹 腹部 肚子","skin","surface","front",(.073,1.039,.099),(.064,.988,.092),"skin",.109),
 ("臀部","glute","臀 臀部 屁股","gluteal_@","muscle","back",(.087,.889,-.122),(.081,.842,-.128),"gluteal_@",.107),
 ("足跟","heel","脚后跟 脚跟 足跟","foot_@","muscle","back",(.095,.032,-.078),(.125,.033,-.044),"foot_@",.064),
 ("足趾","toe","脚趾 脚指头 足趾","foot_@","muscle","front",(.103,.019,.136),(.138,.02,.137),"foot_@",.062),
 ("手指","finger","手指 指尖 手指头","hand_@","muscle","front",(.275,.756,.075),(.203,.684,.062),"hand_@",.068),
]

if __name__ == "__main__":
    models, source, out = [Path(s) for s in sys.argv[1:4]]
    rows, locations = catalog(models,source)
    out.mkdir(exist_ok=True, parents=True)
    dump(out/"anatomy.json",rows)
    dump(out/"anchors.json",locations)
    print(len(rows),"structures,",len(locations),"location targets")
