"""
cbc_api.validation
==================
Physiological validation of CBC lab values and unit auto-detection.

The FastAPI layer already does structural validation (types, age range,
percentages ≤ 100). This module adds:

1. **Physiological plausibility bounds** — every lab has a min/max
   outside of which the value is almost certainly a unit-confusion
   error or data-entry typo.
2. **Unit auto-detection** — detects the common "Hgb=135" case (user
   entered g/L instead of g/dL) and auto-converts, with a warning.
3. **Fraction-vs-percentage detection** — differential percentages
   entered as fractions (0.55 instead of 55) get auto-scaled with a
   warning.
4. **Required-field logic** — for the narrative endpoint, missing sex
   or missing all-core-labs produces a clear warning, not a silent
   "all normal" result.

Everything returns a `ValidationResult` with `value`, `warnings`, and
optional `errors`. Errors block analysis; warnings are attached to the
response for UI display.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

PLAUSIBLE_RANGES: dict[str, tuple[float, float, str]] = {
    # White cell series (10^9/L = K/µL)
    "wbc":       (0.1,   500.0, "×10⁹/L"),   # leukemia can reach 300+
    "anc":       (0.01,  400.0, "×10⁹/L"),
    "alc":       (0.01,  400.0, "×10⁹/L"),
    "amc":       (0.0,    50.0, "×10⁹/L"),
    "aec":       (0.0,    50.0, "×10⁹/L"),
    "abc":       (0.0,    10.0, "×10⁹/L"),
    # Differential percentages
    "neut_pct":  (0.0,   100.0, "%"),
    "lymph_pct": (0.0,   100.0, "%"),
    "mono_pct":  (0.0,    50.0, "%"),
    "eos_pct":   (0.0,    70.0, "%"),  # hypereosinophilia can be 50%+
    "baso_pct":  (0.0,    30.0, "%"),
    # Red cell series
    "rbc":       (0.5,     8.5, "×10¹²/L"),   # severe PV ~7-8
    "hgb":       (2.0,    24.0, "g/dL"),       # Hb<2 = incompatible with life
    "hct":       (8.0,    75.0, "%"),          # same logic
    "mcv":       (40.0,  160.0, "fL"),
    "mch":       (10.0,   50.0, "pg"),
    "mchc":      (20.0,   40.0, "g/dL"),
    "rdw":       (8.0,    40.0, "%"),
    # Platelets (10^9/L = K/µL)
    "plt":       (1.0,  3000.0, "×10⁹/L"),     # extreme ET/reactive can reach 2000+
    "mpv":       (4.0,    20.0, "fL"),
}

UNIT_CONFUSION_RULES: dict[str, list[dict]] = {
    "hgb": [
        {
            "min": 40.0, "max": 240.0,
            "factor": 0.1,
            "original_unit": "g/L",
            "target_unit": "g/dL",
        },
    ],
    "mchc": [
        {
            "min": 200.0, "max": 400.0,
            "factor": 0.1,
            "original_unit": "g/L",
            "target_unit": "g/dL",
        },
    ],
    "hct": [
        {
            # Hct reported as fraction (0.42) instead of percent (42)
            "min": 0.08, "max": 0.75,
            "factor": 100.0,
            "original_unit": "fraction",
            "target_unit": "%",
        },
    ],
    "plt": [
        {
            # Sometimes reported as "250000 /µL" instead of "250 K/µL"
            "min": 1000.0, "max": 3_000_000.0,
            "factor": 0.001,
            "original_unit": "/µL",
            "target_unit": "×10⁹/L",
        },
    ],
    "wbc": [
        {
            # Same: "6500 /µL" instead of "6.5 K/µL"
            "min": 500.0, "max": 500_000.0,
            "factor": 0.001,
            "original_unit": "/µL",
            "target_unit": "×10⁹/L",
        },
    ],
    "rbc": [
        {
            # RBC as "4,500,000 /µL" instead of "4.5 M/µL"
            "min": 500_000.0, "max": 8_500_000.0,
            "factor": 0.000001,
            "original_unit": "/µL",
            "target_unit": "×10¹²/L",
        },
    ],
}

PCT_FIELDS = ("neut_pct", "lymph_pct", "mono_pct", "eos_pct", "baso_pct")

@dataclass
class FieldIssue:
    """A single validation issue (warning or error) for one lab value."""
    field: str
    level: str                # "error" | "warning" | "info"
    code: str                 # machine-parseable: "unit_confusion", "out_of_range", ...
    message_uk: str
    message_en: str
    original_value: Any = None
    corrected_value: Any = None

@dataclass
class ValidationResult:
    """Output of `validate_payload`."""
    normalised: dict                      # corrected payload to feed the engine
    errors: list[FieldIssue] = field(default_factory=list)
    warnings: list[FieldIssue] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0

    def to_dict(self, lang: str = "uk") -> dict:
        def dump(items):
            return [
                {
                    "field": i.field,
                    "code": i.code,
                    "message": i.message_uk if lang == "uk" else i.message_en,
                    "original_value": i.original_value,
                    "corrected_value": i.corrected_value,
                }
                for i in items
            ]
        return {
            "errors":   dump(self.errors),
            "warnings": dump(self.warnings),
        }

def _as_number(v: Any) -> Optional[float]:
    """Coerce to float if possible, else None."""
    if v is None:
        return None
    if isinstance(v, bool):       # bool is a subclass of int
        return None
    if isinstance(v, (int, float)):
        if isinstance(v, float) and (v != v):   # NaN
            return None
        return float(v)
    # strings — only if purely numeric
    s = str(v).strip()
    if not s:
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        return None

def _check_unit_confusion(field: str, val: float) -> Optional[dict]:
    """Check if value falls into a known unit-confusion band."""
    for rule in UNIT_CONFUSION_RULES.get(field, []):
        if rule["min"] <= val <= rule["max"]:
            return rule
    return None

def _check_fraction_pct(field: str, val: float) -> bool:
    """Percentage fields that appear as fractions (0 < val < 1 with
    nothing else > 1 in sight). We return True if this value looks
    fraction-like.

    NOTE: eos_pct and baso_pct are excluded — eosinophils (0.5-5%) and
    basophils (0-1%) routinely have legitimate values below 1%.
    Auto-converting them would corrupt valid input.
    """
    # Only fields that NEVER legitimately drop below 1% in adults
    FRACTION_PRONE_FIELDS = ("neut_pct", "lymph_pct", "mono_pct")
    return field in FRACTION_PRONE_FIELDS and 0.0 < val < 1.0

def _all_pct_fields_are_fractions(payload: dict) -> bool:
    """Return True if every supplied differential percentage is in (0, 1)
    — in which case the engine's holistic fraction-detection handles it
    better than per-field correction.

    Only checks fields that NEVER legitimately drop below 1% (neut/lymph/mono);
    eos and baso may legally be <1% on their own."""
    _CHECK = ("neut_pct", "lymph_pct", "mono_pct")
    supplied = [payload.get(f) for f in _CHECK if payload.get(f) is not None]
    if len(supplied) < 2:
        return False   # not enough signal for "all are fractions"
    values = [_as_number(v) for v in supplied]
    if any(v is None for v in values):
        return False
    return all(0.0 < v < 1.0 for v in values)

def validate_payload(payload: dict) -> ValidationResult:
    """Validate a CBC payload for physiological plausibility and unit sanity.

    Returns a ValidationResult whose `normalised` field holds the
    corrected payload to feed into the engine. Callers should check
    `has_errors` — if True, they should return a 400 response and not
    run the engine.
    """
    out_payload = dict(payload)   # shallow copy we'll mutate
    errors: list[FieldIssue] = []
    warnings: list[FieldIssue] = []

    skip_fraction_check = _all_pct_fields_are_fractions(payload)

    # Validate each lab value that is known to us
    for fld, (lo, hi, unit) in PLAUSIBLE_RANGES.items():
        raw = payload.get(fld)
        if raw is None:
            continue

        if isinstance(raw, float) and raw != raw:
            out_payload.pop(fld, None)
            warnings.append(FieldIssue(
                field=fld, level="warning", code="nan_dropped",
                message_uk=f"Значення поля '{fld}' — NaN, проігноровано.",
                message_en=f"Value of field '{fld}' is NaN; ignoring.",
                original_value=raw,
            ))
            continue

        v = _as_number(raw)
        if v is None:
            if isinstance(raw, str):
                # Try the engine's own unit-aware parser
                try:
                    from .units import parse_value_unit  # type: ignore
                    vv, _ = parse_value_unit(raw)
                    if vv is None:
                        errors.append(FieldIssue(
                            field=fld, level="error", code="not_numeric",
                            message_uk=f"Поле '{fld}' має бути числом, отримано: {raw!r}",
                            message_en=f"Field '{fld}' must be a number; got: {raw!r}",
                            original_value=raw,
                        ))
                        continue
                except Exception:
                    errors.append(FieldIssue(
                        field=fld, level="error", code="not_numeric",
                        message_uk=f"Поле '{fld}' має бути числом, отримано: {raw!r}",
                        message_en=f"Field '{fld}' must be a number; got: {raw!r}",
                        original_value=raw,
                    ))
                    continue
            else:
                errors.append(FieldIssue(
                    field=fld, level="error", code="not_numeric",
                    message_uk=f"Поле '{fld}' має бути числом.",
                    message_en=f"Field '{fld}' must be a number.",
                    original_value=raw,
                ))
                continue
            continue

        # 1. Percentage fields as fractions (0..1 instead of 0..100)
        if not skip_fraction_check and _check_fraction_pct(fld, v):
            corrected = round(v * 100.0, 2)
            out_payload[fld] = corrected
            warnings.append(FieldIssue(
                field=fld, level="warning", code="fraction_as_percent",
                message_uk=(f"Значення {fld}={v} виглядає як частка (0-1). "
                            f"Припускаю, що ви мали на увазі {corrected}%. "
                            f"Перевірте формат у вихідному аналізі."),
                message_en=(f"Value {fld}={v} looks like a fraction (0-1). "
                            f"Assuming you meant {corrected}%. Please verify the source format."),
                original_value=v,
                corrected_value=corrected,
            ))
            v = corrected
            # Fall through to plausibility check below on the corrected value

        # 2. Unit-confusion auto-correction
        rule = _check_unit_confusion(fld, v)
        if rule is not None:
            corrected = round(v * rule["factor"], 3)
            out_payload[fld] = corrected
            warnings.append(FieldIssue(
                field=fld, level="warning", code="unit_autoconverted",
                message_uk=(f"Значення {fld}={v} схоже на одиниці '{rule['original_unit']}' "
                            f"(типові для українських лабораторій). Автоматично конвертовано "
                            f"у '{rule['target_unit']}': {corrected:g}."),
                message_en=(f"Value {fld}={v} looks like '{rule['original_unit']}' units. "
                            f"Auto-converted to '{rule['target_unit']}': {corrected:g}."),
                original_value=v,
                corrected_value=corrected,
            ))
            v = corrected
            # Re-check plausibility on the corrected value
            if not (lo <= v <= hi):
                errors.append(FieldIssue(
                    field=fld, level="error", code="out_of_plausible_range",
                    message_uk=(f"Навіть після автоконвертації значення {fld}={v:g} {unit} "
                                f"виходить за фізіологічні межі ({lo:g}–{hi:g} {unit})."),
                    message_en=(f"Even after auto-conversion, {fld}={v:g} {unit} is outside "
                                f"physiological bounds ({lo:g}–{hi:g} {unit})."),
                    original_value=raw, corrected_value=v,
                ))
                continue

        # 3. Plausibility bounds
        elif not (lo <= v <= hi):
            errors.append(FieldIssue(
                field=fld, level="error", code="out_of_plausible_range",
                message_uk=(f"Значення {fld}={v:g} виходить за фізіологічні межі "
                            f"({lo:g}–{hi:g} {unit}). Перевірте одиниці вимірювання "
                            f"або правильність введення."),
                message_en=(f"Value {fld}={v:g} is outside physiological bounds "
                            f"({lo:g}–{hi:g} {unit}). Please check units and data entry."),
                original_value=raw,
            ))
            continue

    if payload.get("sex") is None and any(
        payload.get(k) is not None for k in ("hgb", "hct", "rbc")
    ):
        warnings.append(FieldIssue(
            field="sex", level="warning", code="sex_missing",
            message_uk=("Не вказано стать. Без неї референтні межі для гемоглобіну, "
                        "гематокриту та еритроцитів будуть менш точними."),
            message_en=("Sex is not provided. Reference ranges for haemoglobin, "
                        "haematocrit and RBC will be less accurate without it."),
        ))

    # Core CBC — at least one must be present
    core = ("hgb", "wbc", "plt", "hct", "rbc")
    if not any(_as_number(payload.get(k)) is not None for k in core):
        # Check if any string alias supplied
        if not any(payload.get(k) is not None for k in core):
            warnings.append(FieldIssue(
                field="payload", level="warning", code="no_core_values",
                message_uk=("Жоден з ключових показників (Hb, WBC, PLT, Hct, RBC) "
                            "не надано. Інтерпретація буде обмежена."),
                message_en=("None of the core values (Hb, WBC, PLT, Hct, RBC) were "
                            "provided. Interpretation will be limited."),
            ))

    return ValidationResult(
        normalised=out_payload,
        errors=errors,
        warnings=warnings,
    )
