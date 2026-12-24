"""OpenMed tour: clinical NER, PII extraction and the de-identification methods.

All text here is synthetic. The first run downloads three models from Hugging
Face (about 2 GB, mostly the 434M disease model); later runs work offline with
HF_HUB_OFFLINE=1.

    .venv/bin/python openmed_01_tour.py
"""

import time

from openmed import analyze_text, deidentify, extract_pii

NOTE = (
    "Patient Maria Ortega (DOB 03/14/1961, MRN 4471882) was seen on 11/02/2026 by "
    "Dr. James Whitfield at St. Anne's Hospital, 220 Elm Street, Springfield. "
    "Phone 217-555-0143, email maria.ortega@example.com. She has type 2 diabetes "
    "and chronic kidney disease stage 3, and was started on metformin 500 mg twice "
    "daily and lisinopril 10 mg for hypertension."
)


def show(title, fn, *args, **kwargs):
    """Run one detector and print its entities with the wall time (first call includes model load)."""
    start = time.perf_counter()
    result = fn(*args, **kwargs)
    print(f"\n== {title} ({time.perf_counter() - start:.2f}s) ==")
    for e in result.entities:
        print(f"  {e.label:<22} {e.text:<32} {e.confidence:.2f}")


# 1. Clinical NER: one specialised model per entity family.
show("Disease NER (SuperClinical 434M)", analyze_text, NOTE, model_name="disease_detection_superclinical")
show("Drug NER (ElectraMed 33M)", analyze_text, NOTE,
     model_name="OpenMed/OpenMed-NER-PharmaDetect-ElectraMed-33M")

# 2. PII extraction with the default English model (SuperClinical Small 44M).
show("PII", extract_pii, NOTE)

# 3. De-identification: same detector, different ways to replace what it finds.
for method in ("mask", "replace", "hash"):
    print(f"\n== deidentify(method={method!r}) ==")
    print(" ", deidentify(NOTE, method=method).deidentified_text)

print("\n== deidentify(method='shift_dates', date_shift_days=180) ==")
print(" ", deidentify(NOTE, method="shift_dates", date_shift_days=180).deidentified_text)

# 4. Reversible pseudonymisation: keep_mapping returns what replaced what.
res = deidentify(NOTE, method="replace", keep_mapping=True, consistent=True, seed=7)
print("\n== mapping kept for re-identification ==")
print("  keys on result:", [k for k in vars(res) if not k.startswith("_")])
