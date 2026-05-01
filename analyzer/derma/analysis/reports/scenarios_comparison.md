# HEMAX_DERMA — Scenario Comparison

Adapted from Chinothebuilder (2023), *Human Against Machine with 10000 Training Images: Dermatoscopic Image Analysis using CNNs* (SSID 2183141 Neural Computing dissertation, https://github.com/Chinothebuilder/HAM10000).

Eight training scenarios reproduced in PyTorch within the HEMAX framework, on identical lesion-aware HAM10000 split (70/15/15 by lesion_id, n_test=1520).

| Scenario | Params | Best ep | Test Acc | Top-3 Acc | Macro F1 | Macro AUC | MEL AUC | BCC AUC | NV AUC |
|---|---|---|---|---|---|---|---|---|---|
| 1_cnn_baseline | 69,187,917 | 10 | 0.787 | 0.964 | 0.560 | 0.925 | 0.879 | 0.960 | 0.932 |
| 2_cnn_dropout | 69,187,917 | 10 | 0.785 | 0.964 | 0.559 | 0.934 | 0.884 | 0.963 | 0.932 |
| 3_cnn_aug | 69,187,917 | 8 | 0.749 | 0.955 | 0.456 | 0.914 | 0.871 | 0.950 | 0.911 |
| 4_cnn_classweight | 69,187,917 | 10 | 0.336 | 0.659 | 0.305 | 0.863 | 0.757 | 0.924 | 0.886 |
| 5_cnn_focal | 69,187,917 | 9 | 0.376 | 0.686 | 0.301 | 0.862 | 0.768 | 0.910 | 0.883 |
| 6_cnn_attention | 69,196,117 | 10 | 0.337 | 0.704 | 0.292 | 0.852 | 0.785 | 0.871 | 0.887 |
| 7_resnet_transfer | 11,180,103 | 9 | 0.141 | 0.452 | 0.177 | 0.802 | 0.750 | 0.801 | 0.808 |
| 8_resnet_focal_attn | 11,180,616 | 7 | 0.136 | 0.397 | 0.141 | 0.799 | 0.744 | 0.833 | 0.821 |

## Description per scenario

**1_cnn_baseline** — Plain 4-block CNN, no regularization (notebook cell 90)

**2_cnn_dropout** — + Dropout(0.5) after each dense (notebook cell 111)

**3_cnn_aug** — + Data augmentation (notebook cell 134)

**4_cnn_classweight** — + Class weights in loss (notebook cell 150)

**5_cnn_focal** — + Focal loss replaces CE (notebook cell 172)

**6_cnn_attention** — + Attention layer before output (notebook cell 195)

**7_resnet_transfer** — ResNet-18 ImageNet transfer (PyTorch equivalent of notebook Xception, cell 214). HEMAX_DERMA v1 baseline.

**8_resnet_focal_attn** — ResNet-18 + Attention + Focal (PyTorch equivalent of notebook Xception+attention+focal, cell 261 — best in study)
