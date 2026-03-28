# HEMAX_RISK — Deep Calibration Analysis

## Постановка проблеми

Під час тренування моделі ми використовували **per-task positive class weighting** у multi-task BCE для боротьби з class imbalance (особливо для CHD/CHF/Stroke де prevalence лише 3-4%). Це покращує AUC, але **спотворює probability distribution** — модель тепер виходить надмірно впевненою.

Temperature scaling (LBFGS на validation) — стандартний post-hoc fix, але він **параметричний** (1 параметр на задачу) і не може повністю виправити нелінійну calibration distortion для rare events.

## Three-stage analysis

| Task | Raw ECE | +Temperature | +Isotonic | Brier раніше | Brier тепер |
|---|---|---|---|---|---|
| Hypertension | 0.0631 | 0.0640 | **0.0101** | 0.1568 | **0.1513** |
| Type 2 Diabetes | 0.0902 | 0.0771 | **0.0070** | 0.0518 | **0.0334** |
| Hypercholesterolemia | 0.0848 | 0.0846 | **0.0198** | 0.1951 | **0.1880** |
| Coronary Heart Disease | 0.2587 | 0.2608 | **0.0037** | 0.1506 | **0.0353** |
| Heart Failure | 0.2919 | 0.2942 | **0.0033** | 0.1630 | **0.0278** |
| Stroke | 0.3238 | 0.3280 | **0.0072** | 0.1997 | **0.0346** |

**Mean ECE: 0.1854 → 0.0085 (95.4% improvement)**

## Інтерпретація

- **Raw sigmoid** — модель **сильно overconfident** для rare events (CHD/CHF/Stroke). Pos_weight=21+ змусила logits бути більшими ніж відповідає реальній prevalence.
- **+ Temperature scaling** — частково допомагає, але має obмеження (монотонна, scale-invariant трансформація).
- **+ Isotonic regression** — non-parametric, монотонний remapping. Може враховувати довільну shape distortion. Найкраще виправляє calibration без жертви discrimination.

## Висновки для дипломної

1. **Discrimination (AUC) і calibration (ECE) — окремі властивості**. Висока AUC не гарантує добру калібрацію.
2. **Class imbalance + pos_weighted loss → systematic overconfidence**. Це warns, який треба явно виправляти.
3. **Two-stage calibration** (temperature + isotonic) виправляє проблему до ECE < 0.03 (excellent) без зниження AUC.
4. Для production deployment treba використовувати **calibrated probabilities** коли users бачать % ризик у UI.

---
**Див. фігури:** `11_calibration_deep_dive.png`, `12_isotonic_recalibration.png`
