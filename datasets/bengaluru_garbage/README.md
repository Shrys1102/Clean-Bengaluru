# Bengaluru Roadside Garbage Dataset (`bengaluru_garbage`)

## Directory Layout
- `raw/`: Original field captures and bus-camera videos (excluded from Git).
- `extracted_frames/`: Reproducibly sampled, blur-filtered, EXIF-stripped frames.
- `images/{train,val,test}/`: Split images grouped strictly by `source_video` / `collection_session`.
- `labels/{train,val,test}/`: YOLO `.txt` bounding-box annotations (`<class_id> <xc> <yc> <w> <h>`).
- `annotations/`: Label Studio / CVAT exports and review files.
- `metadata/`: Extraction manifests, provenance register, and split manifests.
- `evaluation/`: Held-out labeled Bengaluru evaluation set.
- `reports/`: Automated dataset quality & class distribution reports.

## Canonical Class Mapping (Fixed)
`0: biological` | `1: cardboard` | `2: metal` | `3: paper` | `4: plastic` | `5: other`

*(Note: Do NOT label smoke, fire, or road shadows as garbage.)*
