# FabricEye custom YOLO - evaluation report

Model: YOLO11n (Ultralytics) `fabriceye-yolo11n-20261220` (SHA-256 `ad6676f24cf66531...`), 15 epochs, imgsz 416, CPU only (2 cores), no GPU.

Confidence threshold 0.149 chosen on the validation split (argmax of class-mean F1 curve on validation split).

## Test set (independent)

| Metric | Value |
|---|---|
| precision | 0.4649 |
| recall | 0.5074 |
| f1 | 0.4852 |
| mAP50 | 0.495 |
| mAP50-95 | 0.2138 |
| false_negative_rate | 0.4926 |
| false_discovery_rate | 0.5351 |

| Class | Boxes | P | R | F1 | AP50 | AP50-95 | FNR |
|---|---|---|---|---|---|---|---|
| hole | 148 | 0.6716 | 0.8108 | 0.7347 | 0.8095 | 0.428 | 0.1892 |
| stain | 165 | 0.6036 | 0.646 | 0.6241 | 0.6688 | 0.2982 | 0.354 |
| knot | 107 | 0.4918 | 0.8411 | 0.6207 | 0.7744 | 0.3093 | 0.1589 |
| line | 71 | 0.3121 | 0.4648 | 0.3734 | 0.3967 | 0.1232 | 0.5352 |
| thread_defect | 106 | 0.4655 | 0.3396 | 0.3927 | 0.3438 | 0.1475 | 0.6604 |
| broken_yarn | 34 | 0.4315 | 0.1765 | 0.2505 | 0.2074 | 0.0773 | 0.8235 |
| foreign_body | 17 | 0.2783 | 0.2731 | 0.2757 | 0.2643 | 0.1131 | 0.7269 |

Image level: {'defective_images': 514, 'clean_images': 16, 'tp': 432, 'fn': 82, 'fp': 0, 'tn': 16, 'image_recall': 0.8405, 'image_false_positive_rate': 0.0, 'note': 'only 16 defect-free test images; image-level FPR estimate is very uncertain'}

Latency: {'device': 'cpu (2 cores)', 'imgsz': 416, 'mean_ms': 46.1, 'p50_ms': 43.5, 'p95_ms': 63.3, 'n': 527}
Model size: 5.47 MB; peak RSS 1344.1 MB

## Findings

- Test mAP50 0.495, mAP50-95 0.214 on 648 boxes in 530 images.
- Weak classes (AP50 < half of overall mAP50 or recall < 0.3): broken_yarn, foreign_body.
- Train/val loss gap at final epoch (box+cls): 0.556. Validation loss exceeds training loss noticeably: some overfitting or distribution shift.
- Training ran 15 epochs on CPU; metrics were still improving at the last epoch, so more epochs (or GPU training) would likely help.
- Image-level FPR rests on very few defect-free test images and should not be relied on.

Figures: `training/runs/test_eval/` (confusion matrix, PR/F1 curves), `training/runs/fabriceye_yolo11n/results.png` (training curves).