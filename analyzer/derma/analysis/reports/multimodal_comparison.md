# HEMAX_DERMA — Multimodal Architecture Comparison (v3)

All models trained on identical lesion-aware HAM10000 split.
image_only and late_fusion use pretrained EfficientNet-B3 backbone.

## Headline metrics

| Model | Params | Best ep | Test Acc | Top-3 Acc | Macro F1 | Macro AUROC |
|---|---|---|---|---|---|---|
| late_fusion | 11,137,391 | 9 | 0.807 | 0.986 | 0.686 | **0.963** |

## Per-class AUROC

| Model | akiec | bcc | bkl | df | mel | nv | vasc |
|---|---|---|---|---|---|---|---|
| late_fusion | 0.973 | 0.993 | 0.942 | 0.987 | 0.907 | 0.959 | 0.977 |
