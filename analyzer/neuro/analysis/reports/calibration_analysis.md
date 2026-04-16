# HEMAX_RISK — Deep Calibration Analysis

## Постановка проблеми

Під час тренування моделі ми використовували **per-task positive class weighting** у multi-task BCE для боротьби з class imbalance (особливо для CHD/CHF/Stroke де prevalence лише 3-4%). Це покращує AUC, але **спотворює probability distribution** — модель тепер виходить надмірно впевненою.

Temperature scaling (LBFGS на validation) — стандартний post-hoc fix, але він **параметричний** (1 параметр на задачу) і не може повністю виправити нелінійну calibration distortion для rare events.

## Three-stage analysis

| Task | Raw ECE | +Temperature | +Isotonic | Brier раніше | Brier тепер |
|---|---|---|---|---|---|
| Depression (moderate+) | 0.2779 | 0.2664 | **0.0130** | 0.1796 | **0.0847** |
| Depression (severe) | 0.3269 | 0.3212 | **0.0081** | 0.1771 | **0.0350** |
| Sleep deficiency | 0.3523 | 0.3522 | **0.0117** | 0.2377 | **0.1112** |
| Daytime dysfunction | 0.2482 | 0.2488 | **0.0158** | 0.2347 | **0.1713** |
| Suicidal ideation | 0.3828 | 0.3701 | **0.0068** | 0.2046 | **0.0413** |
| Snoring / apnea risk | 0.0436 | 0.0387 | **0.0242** | 0.2254 | **0.2255** |
| Chronic trouble sleeping | 0.2233 | 0.2233 | **0.0114** | 0.2251 | **0.1733** |

**Mean ECE: 0.2650 → 0.0130 (95.1% improvement)**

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
