"""Unified FabricEye defect taxonomy and per-source class mappings.

Every original class name is preserved in metadata. A source class maps to
exactly one unified class, or to None (dropped, with a documented reason).
"""

UNIFIED_CLASSES = [
    "hole",           # 0  physical hole / puncture
    "stain",          # 1  stain, oil spot, discolouration
    "knot",           # 2  yarn knot / slub-like lump
    "line",           # 3  weaving line / bar running across the fabric
    "thread_defect",  # 4  pulled, thick, loose or misplaced thread
    "broken_yarn",    # 5  broken / cut yarn (cassure)
    "foreign_body",   # 6  contamination, foreign fibre or object
]
CLASS_TO_ID = {c: i for i, c in enumerate(UNIFIED_CLASSES)}

# source_id -> {original class name -> unified class or None}
SOURCE_MAPPINGS = {
    "rf_textile_hammad": {
        "Hole": "hole",
        "Knot": "knot",
        "Line": "line",
        "Stain": "stain",
    },
    "rf_tilda_patterned": {
        "Foreign-Body-Defect": "foreign_body",
        "Hole-Defect": "hole",
        "Stain-Defect": "stain",
        "Thread-Defect": "thread_defect",
    },
    "rf_fabric_fvlhp_hammad": {
        "Fabric-defect-detection": None,   # Roboflow super-category, never used on boxes
        "Cassure": "broken_yarn",         # FR: break / broken yarn
        "Tache": "stain",                 # FR: stain
        "defaut": None,                   # FR: generic 'defect' - not a defect type
        "fil tire ou gros": "thread_defect",  # FR: pulled or thick thread
    },
}

# Images that contain a dropped class are removed entirely: dropping only the
# boxes would leave real but unlabelled defects, which would teach the model
# to treat them as background.
DROP_IMAGE_IF_CLASS = {
    "rf_fabric_fvlhp_hammad": {"defaut"},
}

MERGE_NOTES = [
    "'Tache' (FR) and 'Stain-Defect' merged into 'stain': same physical defect, different language/naming.",
    "'fil tire ou gros' (pulled or thick thread) and TILDA 'Thread-Defect' merged into 'thread_defect': both are thread-level structural anomalies; TILDA does not separate pulled from thick threads.",
    "'Line' (Textile) kept separate from 'thread_defect': it labels long weaving bars across the fabric, not single-thread faults.",
    "'Cassure' kept as 'broken_yarn' rather than merged with 'hole': break of yarn without a through-hole in the source annotations.",
    "Generic 'defaut' (FR 'defect') is not a defect type; images with it are excluded rather than relabelled.",
]


def map_class(source_id: str, original_name: str):
    mapping = SOURCE_MAPPINGS[source_id]
    if original_name not in mapping:
        raise KeyError(f"Unmapped class {original_name!r} in source {source_id}")
    unified = mapping[original_name]
    return None if unified is None else CLASS_TO_ID[unified]
