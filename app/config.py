"""Process flow, machines, defect codes and yield targets of the assembly-and-test line.

The plant is fictional: "PT Batam Semikon Presisi", placed in the Batamindo Industrial Park at
Muka Kuning, Batam (Kepulauan Riau), where real electronics and semiconductor plants operate. Its
numbers are simulated and must not be read as data from any real company.

The flow is a typical back-end line for QFN/DFN packages: incoming wafer inspection, backgrind
and wafer saw, die attach, wire bond, mold, laser mark and singulation, final test, and
tape-and-reel packing. Defect categories follow common assembly practice (external visual
criteria as in JEDEC JESD22-B101, bond pull as in MIL-STD-883 method 2011).

Yield targets and hold limits are typical values for a mature line, not a published standard.
Set them from your own product control plan before using this for real decisions.
"""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("TR_DB", ROOT / "data" / "trace.db"))

WIB = timezone(timedelta(hours=7))  # Batam runs on Western Indonesia Time

PLANT = {
    "name": "PT Batam Semikon Presisi",
    "note": "fictional plant, simulated data",
    "site": "Batamindo Industrial Park, Muka Kuning, Batam, Kepulauan Riau",
    "lat": 1.044, "lon": 104.032,
}

# Steps in process order. `target` is the expected first-pass yield in percent, `hold_limit`
# the yield below which a single lot is put on hold for engineering disposition, `hours` the
# typical processing time of one lot.
STEPS = {
    "incoming": {"en": "Incoming wafer inspection", "id": "Inspeksi wafer masuk", "short": "IQC",
                 "machines": ["IQC-01", "IQC-02"], "target": 99.6, "hold_limit": 98.5, "hours": 0.6},
    "saw": {"en": "Backgrind & wafer saw", "id": "Backgrind & potong wafer", "short": "SAW",
            "machines": ["SAW-01", "SAW-02", "SAW-03"], "target": 99.2, "hold_limit": 97.8, "hours": 2.5},
    "die_attach": {"en": "Die attach", "id": "Die attach", "short": "DA",
                   "machines": ["DA-01", "DA-02", "DA-03"], "target": 99.4, "hold_limit": 98.0, "hours": 2.0},
    "wire_bond": {"en": "Wire bond", "id": "Wire bond", "short": "WB",
                  "machines": ["WB-01", "WB-02", "WB-03", "WB-04"], "target": 99.0, "hold_limit": 97.5, "hours": 4.0},
    "mold": {"en": "Mold & cure", "id": "Mold & curing", "short": "MLD",
             "machines": ["MLD-01", "MLD-02"], "target": 99.5, "hold_limit": 98.3, "hours": 3.0},
    "mark_sing": {"en": "Laser mark & singulation", "id": "Laser mark & singulasi", "short": "MKS",
                  "machines": ["MKS-01", "MKS-02"], "target": 99.6, "hold_limit": 98.6, "hours": 1.5},
    "final_test": {"en": "Final test", "id": "Uji akhir", "short": "FT",
                   "machines": ["FT-01", "FT-02", "FT-03", "FT-04"], "target": 97.5, "hold_limit": 94.0, "hours": 5.0},
    "pack": {"en": "Visual inspection & tape-and-reel", "id": "Inspeksi visual & tape-and-reel", "short": "PK",
             "machines": ["PK-01", "PK-02"], "target": 99.8, "hold_limit": 99.0, "hours": 1.0},
}
STEP_IDS = list(STEPS)
MACHINES = {m: step for step, s in STEPS.items() for m in s["machines"]}

# Defect codes, each owned by one step. `weight` is its usual share of that step's rejects.
DEFECTS = {
    "WCR": {"step": "incoming", "en": "Wafer crack or edge chip", "id": "Wafer retak atau gompal tepi", "weight": 3},
    "SCR": {"step": "incoming", "en": "Surface scratch", "id": "Goresan permukaan", "weight": 4},
    "MAP": {"step": "incoming", "en": "Wafer map mismatch", "id": "Peta wafer tidak sesuai", "weight": 2},
    "CHP": {"step": "saw", "en": "Die chipping", "id": "Die gompal", "weight": 6},
    "CRK": {"step": "saw", "en": "Die crack", "id": "Die retak", "weight": 2},
    "KRF": {"step": "saw", "en": "Kerf off-centre", "id": "Jalur potong bergeser", "weight": 2},
    "VOD": {"step": "die_attach", "en": "Epoxy void", "id": "Rongga epoksi", "weight": 4},
    "TLT": {"step": "die_attach", "en": "Die tilt", "id": "Die miring", "weight": 3},
    "MSD": {"step": "die_attach", "en": "Missing or shifted die", "id": "Die hilang atau bergeser", "weight": 2},
    "NSP": {"step": "wire_bond", "en": "Non-stick on pad", "id": "Bond tidak menempel di pad", "weight": 4},
    "NSL": {"step": "wire_bond", "en": "Non-stick on lead", "id": "Bond tidak menempel di lead", "weight": 3},
    "WSW": {"step": "wire_bond", "en": "Wire sweep", "id": "Kawat tersapu", "weight": 2},
    "BLF": {"step": "wire_bond", "en": "Ball lift", "id": "Ball terangkat", "weight": 2},
    "VOI": {"step": "mold", "en": "Mold void", "id": "Rongga mold", "weight": 4},
    "INC": {"step": "mold", "en": "Incomplete fill", "id": "Pengisian tidak penuh", "weight": 2},
    "FLS": {"step": "mold", "en": "Mold flash", "id": "Sisa mold (flash)", "weight": 3},
    "MKD": {"step": "mark_sing", "en": "Mark defect", "id": "Cacat marking", "weight": 3},
    "BUR": {"step": "mark_sing", "en": "Burr", "id": "Burr", "weight": 3},
    "PKC": {"step": "mark_sing", "en": "Package chipping", "id": "Kemasan gompal", "weight": 2},
    "OPS": {"step": "final_test", "en": "Open/short", "id": "Open/short", "weight": 4},
    "LKG": {"step": "final_test", "en": "Leakage current", "id": "Arus bocor", "weight": 3},
    "PAR": {"step": "final_test", "en": "Parametric fail", "id": "Gagal parametrik", "weight": 5},
    "FUN": {"step": "final_test", "en": "Functional fail", "id": "Gagal fungsional", "weight": 3},
    "ORI": {"step": "pack", "en": "Wrong orientation", "id": "Orientasi salah", "weight": 2},
    "LDB": {"step": "pack", "en": "Bent or damaged terminal", "id": "Terminal bengkok/rusak", "weight": 3},
    "CNT": {"step": "pack", "en": "Count mismatch", "id": "Jumlah tidak sesuai", "weight": 1},
}

# Fictional devices. `test_factor` scales the final-test fallout (complex chips fail more).
PRODUCTS = {
    "BSP-PM32": {"en": "Power management IC, QFN-32", "id": "IC manajemen daya, QFN-32",
                 "dies_per_wafer": 1450, "mix": 5, "test_factor": 1.0},
    "BSP-MC48": {"en": "Microcontroller, QFN-48", "id": "Mikrokontroler, QFN-48",
                 "dies_per_wafer": 980, "mix": 3, "test_factor": 1.3},
    "BSP-SN08": {"en": "Sensor interface, DFN-8", "id": "Antarmuka sensor, DFN-8",
                 "dies_per_wafer": 3100, "mix": 2, "test_factor": 0.8},
}

# Three 8-hour shifts, local time (WIB).
SHIFTS = {
    "A": {"start": 7, "en": "Shift A (07-15)", "id": "Shift A (07-15)"},
    "B": {"start": 15, "en": "Shift B (15-23)", "id": "Shift B (15-23)"},
    "C": {"start": 23, "en": "Shift C (23-07)", "id": "Shift C (23-07)"},
}

LOT_STATUSES = {
    "wip": {"en": "In process", "id": "Dalam proses"},
    "hold": {"en": "On hold", "id": "Ditahan"},
    "split": {"en": "Split", "id": "Dipecah"},
    "done": {"en": "Packed", "id": "Selesai dikemas"},
}

# Yield bands used for colours and alerts.
YIELD_BANDS = {
    "ok": {"en": "On target", "id": "Sesuai target", "color": "#1f9d6b"},
    "below": {"en": "Below target", "id": "Di bawah target", "color": "#d98a00"},
    "hold": {"en": "Below hold limit", "id": "Di bawah batas tahan", "color": "#c8102e"},
    "none": {"en": "No output yet", "id": "Belum ada output", "color": "#8a8f98"},
}


def shift_at(ts: datetime) -> str:
    """The shift (A, B or C) that was working at time `ts`."""
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    hour = ts.astimezone(WIB).hour
    if 7 <= hour < 15:
        return "A"
    if 15 <= hour < 23:
        return "B"
    return "C"
