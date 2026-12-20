# FabricEye 2.0 - Final Quality Assurance Report

Every row below comes from an executed test. Nothing is hand-entered.

## Summary

| | Count |
|---|---|
| Total checks executed | 429 |
| Passed | 426 |
| Failed | 0 |
| Blocked / skipped | 0 |
| Environment warnings | 3 |
| Automated pytest cases | 188 |
| Live E2E steps/scenarios | 27 |
| Environment checks | 43 |
| Browser visual QA checks (4 viewports + interactions) | 171 |
| Line coverage (application packages) | 90.9% of 2044 statements |

Critical bugs remaining: **none known**

## Externally blocked items

- **Live Roboflow inference**: `detect.roboflow.com` / `api.roboflow.com` refused by this environment's network policy (HTTP 403 connect_rejected). The client is tested against mocked transports (auth failure, timeouts, network errors, 5xx, 429, malformed responses, missing fields) and over real HTTP against a local stand-in implementing the Roboflow API contract. No live Roboflow model was called; no Roboflow accuracy figure exists.
- **GPU / CUDA**: no GPU in this environment; all training and inference ran on 2 CPU cores.
- **Public deployment URL**: no externally reachable host was available from this environment; the production configuration (gunicorn, Dockerfile) was run and verified locally.

## A. Environment and dependencies

| ID | Check | Status | Detail |
|---|---|---|---|
| ENV-01 | Python version | PASS | 3.13.18 |
| ENV-02 | package flask | PASS | 3.1.3 |
| ENV-03 | package flask_wtf | PASS | 1.3.0 |
| ENV-04 | package werkzeug | PASS | installed |
| ENV-05 | package requests | PASS | 2.34.2 |
| ENV-06 | package numpy | PASS | 2.5.3 |
| ENV-07 | package cv2 | PASS | 5.0.0 |
| ENV-08 | package PIL | PASS | 13.0.0 |
| ENV-09 | package skimage | PASS | 0.26.0 |
| ENV-10 | package sklearn | PASS | 1.9.1 |
| ENV-11 | package joblib | PASS | 1.6.0 |
| ENV-12 | package imagehash | PASS | 5.0.3 |
| ENV-13 | package torch | PASS | 2.16.0+cu132 |
| ENV-14 | package torchvision | PASS | 0.29.2+cu132 |
| ENV-15 | package ultralytics | PASS | 8.4.250 |
| ENV-16 | package fpdf | PASS | 2.9.0 |
| ENV-17 | package yaml | PASS | 6.0.3 |
| ENV-18 | package matplotlib | PASS | 3.11.2 |
| ENV-19 | package pypdf | PASS | 5.9.0 |
| ENV-20 | package gunicorn | PASS | 27.0.1 |
| ENV-21 | package dotenv | PASS | installed |
| ENV-22 | pip check (dependency conflicts) | PASS | No broken requirements found. |
| ENV-23 | GPU / CUDA available | WARN | cuda=False (torch 2.16.0+cu132); CPU-only environment |
| ENV-24 | CPU fallback (torch matmul on CPU) | PASS | ok |
| ENV-25 | Disk space | PASS | 50.8 GB free |
| ENV-26 | Available memory | PASS | 7.3 GB available |
| ENV-27 | Environment: FABRICEYE_SECRET_KEY | WARN | not set (random key per start; set in production) |
| ENV-28 | Environment: Roboflow variables | WARN | not configured (Model A disabled; app flags REVIEW) |
| ENV-29 | file app.py | PASS | present |
| ENV-30 | file config.py | PASS | present |
| ENV-31 | file requirements.txt | PASS | present |
| ENV-32 | file .env.example | PASS | present |
| ENV-33 | file models/weights/best.pt | PASS | present |
| ENV-34 | file models/weights/last.pt | PASS | present |
| ENV-35 | file models/weights/model_metadata.json | PASS | present |
| ENV-36 | file models/weights/calibration.json | PASS | present |
| ENV-37 | file models/weights/evaluation.json | PASS | present |
| ENV-38 | file models/weights/anomaly_iforest.joblib | PASS | present |
| ENV-39 | file ai_engine/quality_profiles.json | PASS | present |
| ENV-40 | file datasets/fabriceye.yaml | PASS | present |
| ENV-41 | file frontend/static/vendor/bootstrap.min.css | PASS | present |
| ENV-42 | file frontend/static/vendor/chart.umd.min.js | PASS | present |
| ENV-43 | Application startup (factory + /api/health) | PASS | {'database': True, 'roboflow_configured': False, 'status': 'ok', 'yolo_trained': True} |

## Automated test cases (pytest)

Expected result for every case: all assertions in the test hold. Actual result: outcome reported by pytest.

| ID | Section | Test | Status | Error / reason | Time (s) |
|---|---|---|---|---|---|
| T-001 | H/I/L/N API, UI, security, E2E | `test_login_page_renders` | PASS |  | 0.21 |
| T-002 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/]` | PASS |  | 0.08 |
| T-003 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/inspection/new]` | PASS |  | 0.08 |
| T-004 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/history]` | PASS |  | 0.08 |
| T-005 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/analytics]` | PASS |  | 0.09 |
| T-006 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/model-performance]` | PASS |  | 0.08 |
| T-007 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/settings]` | PASS |  | 0.08 |
| T-008 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/inspections/1]` | PASS |  | 0.09 |
| T-009 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/inspections/1/inspect]` | PASS |  | 0.09 |
| T-010 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/reports/1]` | PASS |  | 0.08 |
| T-011 | H/I/L/N API, UI, security, E2E | `test_protected_routes_redirect_to_login[/media/originals/00000000000000000000000000000000.jpg]` | PASS |  | 0.08 |
| T-012 | H/I/L/N API, UI, security, E2E | `test_api_requires_auth_json` | PASS |  | 0.08 |
| T-013 | H/I/L/N API, UI, security, E2E | `test_login_wrong_password` | PASS |  | 0.18 |
| T-014 | H/I/L/N API, UI, security, E2E | `test_sql_injection_in_login_fails` | PASS |  | 0.25 |
| T-015 | H/I/L/N API, UI, security, E2E | `test_login_throttle` | PASS |  | 0.44 |
| T-016 | H/I/L/N API, UI, security, E2E | `test_logout_requires_post_and_clears_session` | PASS |  | 0.15 |
| T-017 | H/I/L/N API, UI, security, E2E | `test_open_redirect_blocked` | PASS |  | 0.15 |
| T-018 | H/I/L/N API, UI, security, E2E | `test_session_cookie_flags_and_expiry` | PASS |  | 0.15 |
| T-019 | H/I/L/N API, UI, security, E2E | `test_expired_or_tampered_session_rejected` | PASS |  | 0.08 |
| T-020 | H/I/L/N API, UI, security, E2E | `test_csrf_enforced` | PASS |  | 0.18 |
| T-021 | H/I/L/N API, UI, security, E2E | `test_pages_render[/]` | PASS |  | 0.20 |
| T-022 | H/I/L/N API, UI, security, E2E | `test_pages_render[/inspection/new]` | PASS |  | 0.21 |
| T-023 | H/I/L/N API, UI, security, E2E | `test_pages_render[/history]` | PASS |  | 0.20 |
| T-024 | H/I/L/N API, UI, security, E2E | `test_pages_render[/analytics]` | PASS |  | 0.20 |
| T-025 | H/I/L/N API, UI, security, E2E | `test_pages_render[/analytics?days=7]` | PASS |  | 0.20 |
| T-026 | H/I/L/N API, UI, security, E2E | `test_pages_render[/model-performance]` | PASS |  | 0.20 |
| T-027 | H/I/L/N API, UI, security, E2E | `test_pages_render[/settings]` | PASS |  | 0.19 |
| T-028 | H/I/L/N API, UI, security, E2E | `test_empty_states` | PASS |  | 0.23 |
| T-029 | H/I/L/N API, UI, security, E2E | `test_security_headers` | PASS |  | 0.21 |
| T-030 | H/I/L/N API, UI, security, E2E | `test_no_inline_scripts_in_pages` | PASS |  | 0.32 |
| T-031 | H/I/L/N API, UI, security, E2E | `test_debug_off_and_no_traceback` | PASS |  | 0.18 |
| T-032 | H/I/L/N API, UI, security, E2E | `test_api_key_never_exposed` | PASS |  | 0.29 |
| T-033 | H/I/L/N API, UI, security, E2E | `test_health` | PASS |  | 0.10 |
| T-034 | H/I/L/N API, UI, security, E2E | `test_form_validation_errors` | PASS |  | 0.23 |
| T-035 | H/I/L/N API, UI, security, E2E | `test_missing_file` | PASS |  | 0.22 |
| T-036 | H/I/L/N API, UI, security, E2E | `test_insecure_uploads_rejected[<?php echo 1; ?>-evil.php-Unsupported file type]` | PASS |  | 0.25 |
| T-037 | H/I/L/N API, UI, security, E2E | `test_insecure_uploads_rejected[<?php echo 1; ?>-evil.jpg-not a readable image]` | PASS |  | 0.27 |
| T-038 | H/I/L/N API, UI, security, E2E | `test_insecure_uploads_rejected[GIF89a-x.gif-Unsupported file type]` | PASS |  | 0.24 |
| T-039 | H/I/L/N API, UI, security, E2E | `test_upload_too_large` | PASS |  | 0.23 |
| T-040 | H/I/L/N API, UI, security, E2E | `test_path_traversal_blocked` | PASS |  | 0.20 |
| T-041 | H/I/L/N API, UI, security, E2E | `test_filename_not_used_for_storage` | PASS |  | 3.58 |
| T-042 | H/I/L/N API, UI, security, E2E | `test_settings_admin_only` | PASS |  | 0.30 |
| T-043 | H/I/L/N API, UI, security, E2E | `test_settings_update_and_validation` | PASS |  | 0.25 |
| T-044 | H/I/L/N API, UI, security, E2E | `test_e2e_inspection_with_defects_real_yolo` | PASS |  | 1.20 |
| T-045 | H/I/L/N API, UI, security, E2E | `test_duplicate_upload_returns_existing` | PASS |  | 1.04 |
| T-046 | H/I/L/N API, UI, security, E2E | `test_xss_in_notes_escaped` | PASS |  | 1.31 |
| T-047 | H/I/L/N API, UI, security, E2E | `test_review_resolution` | PASS |  | 0.96 |
| T-048 | H/I/L/N API, UI, security, E2E | `test_e2e_dual_model_agreement_via_stub` | PASS |  | 1.22 |
| T-049 | H/I/L/N API, UI, security, E2E | `test_e2e_dual_model_disagreement_via_stub` | PASS |  | 1.19 |
| T-050 | H/I/L/N API, UI, security, E2E | `test_e2e_no_defect_image` | PASS |  | 0.73 |
| T-051 | H/I/L/N API, UI, security, E2E | `test_both_models_fail_is_review` | PASS |  | 0.48 |
| T-052 | H/I/L/N API, UI, security, E2E | `test_persistence_after_restart` | PASS |  | 0.73 |
| T-053 | F Computer vision | `test_valid_jpeg_decodes` | PASS |  | 0.02 |
| T-054 | F Computer vision | `test_png_and_color_conversion` | PASS |  | 0.01 |
| T-055 | F Computer vision | `test_grayscale_input_converted_to_bgr` | PASS |  | 0.00 |
| T-056 | F Computer vision | `test_exif_orientation_applied` | PASS |  | 0.00 |
| T-057 | F Computer vision | `test_invalid_inputs_rejected[-a.jpg-empty]` | PASS |  | 0.00 |
| T-058 | F Computer vision | `test_invalid_inputs_rejected[GIF89a....-a.gif-Unsupported file type]` | PASS |  | 0.00 |
| T-059 | F Computer vision | `test_invalid_inputs_rejected[\xff\xd8\xff\xe0 truncated garbage-a.jpg-not a readable image]` | PASS |  | 0.00 |
| T-060 | F Computer vision | `test_invalid_inputs_rejected[<?php system($_GET['c']); ?>-shell.jpg-not a readable image]` | PASS |  | 0.00 |
| T-061 | F Computer vision | `test_too_small_rejected` | PASS |  | 0.00 |
| T-062 | F Computer vision | `test_corrupted_real_image_rejected` | PASS |  | 0.01 |
| T-063 | F Computer vision | `test_quality_warnings_for_dark_blurred` | PASS |  | 0.00 |
| T-064 | F Computer vision | `test_resize_max` | PASS |  | 0.01 |
| T-065 | F Computer vision | `test_texture_features_finite_and_fixed_length` | PASS |  | 0.12 |
| T-066 | F Computer vision | `test_lbp_glcm_gabor_edges_respond_to_texture` | PASS |  | 0.01 |
| T-067 | F Computer vision | `test_texture_analyse_regions` | PASS |  | 0.12 |
| T-068 | F Computer vision | `test_geometry_measurements` | PASS |  | 0.00 |
| T-069 | F Computer vision | `test_geometry_with_calibration` | PASS |  | 0.00 |
| T-070 | F Computer vision | `test_geometry_empty_and_single` | PASS |  | 0.00 |
| T-071 | F Computer vision | `test_heatmap_valid` | PASS |  | 0.00 |
| T-072 | F Computer vision | `test_density_grid_and_clusters` | PASS |  | 0.00 |
| T-073 | F Computer vision | `test_overlay_heatmap_shape` | PASS |  | 0.00 |
| T-074 | B Dataset | `test_acquisition_record_real_images_only` | PASS |  | 0.00 |
| T-075 | B Dataset | `test_sources_have_license_and_url` | PASS |  | 0.00 |
| T-076 | B Dataset | `test_splits_readable_and_paired[train]` | PASS |  | 0.31 |
| T-077 | B Dataset | `test_splits_readable_and_paired[val]` | PASS |  | 0.07 |
| T-078 | B Dataset | `test_splits_readable_and_paired[test]` | PASS |  | 0.08 |
| T-079 | B Dataset | `test_all_boxes_valid[train]` | PASS |  | 0.22 |
| T-080 | B Dataset | `test_all_boxes_valid[val]` | PASS |  | 0.04 |
| T-081 | B Dataset | `test_all_boxes_valid[test]` | PASS |  | 0.01 |
| T-082 | B Dataset | `test_no_leakage_between_splits` | PASS |  | 0.02 |
| T-083 | B Dataset | `test_every_class_in_every_split` | PASS |  | 0.00 |
| T-084 | B Dataset | `test_class_mapping_complete_and_documented` | PASS |  | 0.00 |
| T-085 | B Dataset | `test_yolo_line_parsing_bbox_polygon_and_invalid` | PASS |  | 0.00 |
| T-086 | B Dataset | `test_roboflow_sample_stem` | PASS |  | 0.00 |
| T-087 | B Dataset | `test_preprocess_summary_consistent` | PASS |  | 0.02 |
| T-088 | B Dataset | `test_dataset_report_generated` | PASS |  | 0.00 |
| T-089 | J Database | `test_migrations_create_all_tables_and_are_idempotent` | PASS |  | 0.01 |
| T-090 | J Database | `test_password_hashed_and_auth` | PASS |  | 0.26 |
| T-091 | J Database | `test_duplicate_user_rejected` | PASS |  | 0.13 |
| T-092 | J Database | `test_lot_roll_dedup_and_conflict` | PASS |  | 0.01 |
| T-093 | J Database | `test_duplicate_inspection_image_per_roll_rejected` | PASS |  | 0.07 |
| T-094 | J Database | `test_check_constraints` | PASS |  | 0.07 |
| T-095 | J Database | `test_transaction_rollback` | PASS |  | 0.07 |
| T-096 | J Database | `test_cascade_delete_and_restrict` | PASS |  | 0.07 |
| T-097 | J Database | `test_missing_required_data_rejected` | PASS |  | 0.01 |
| T-098 | J Database | `test_settings_roundtrip_and_persistence` | PASS |  | 0.01 |
| T-099 | J Database | `test_history_filters_parameterised` | PASS |  | 0.07 |
| T-100 | E Dual-model | `test_iou_basic` | PASS |  | 0.00 |
| T-101 | E Dual-model | `test_iou_degenerate_box_no_nan` | PASS |  | 0.00 |
| T-102 | E Dual-model | `test_match_one_to_one_greedy_by_iou` | PASS |  | 0.00 |
| T-103 | E Dual-model | `test_compare_counts_and_class_conflict` | PASS |  | 0.00 |
| T-104 | E Dual-model | `test_compare_both_empty_is_full_agreement` | PASS |  | 0.00 |
| T-105 | E Dual-model | `test_wbf_merges_matching_boxes_and_keeps_provenance` | PASS |  | 0.00 |
| T-106 | E Dual-model | `test_wbf_does_not_merge_different_classes_from_same_model` | PASS |  | 0.00 |
| T-107 | E Dual-model | `test_wbf_single_model_box_is_downweighted_when_both_available` | PASS |  | 0.00 |
| T-108 | E Dual-model | `test_wbf_keeps_two_boxes_from_same_model_separate` | PASS |  | 0.00 |
| T-109 | E Dual-model | `test_nms_removes_duplicates` | PASS |  | 0.00 |
| T-110 | E Dual-model | `test_confidence_selection` | PASS |  | 0.00 |
| T-111 | E Dual-model | `test_only_one_model_available_passes_through_unchanged` | PASS |  | 0.00 |
| T-112 | E Dual-model | `test_both_models_unavailable_gives_nothing` | PASS |  | 0.00 |
| T-113 | E Dual-model | `test_unmapped_roboflow_classes_not_fused` | PASS |  | 0.00 |
| T-114 | E Dual-model | `test_disagreement_flags` | PASS |  | 0.00 |
| T-115 | E Dual-model | `test_fusion_confidence_in_range[0.05]` | PASS |  | 0.00 |
| T-116 | E Dual-model | `test_fusion_confidence_in_range[0.5]` | PASS |  | 0.00 |
| T-117 | E Dual-model | `test_fusion_confidence_in_range[0.99]` | PASS |  | 0.00 |
| T-118 | E Dual-model | `test_class_conflict_fused_once_not_double_counted` | PASS |  | 0.00 |
| T-119 | test_jobs_ui | `test_api_validation_errors_are_json` | PASS |  | 0.15 |
| T-120 | test_jobs_ui | `test_job_reports_real_stage_states_and_completes` | PASS |  | 0.78 |
| T-121 | test_jobs_ui | `test_invalid_image_fails_at_validation_stage` | PASS |  | 0.37 |
| T-122 | test_jobs_ui | `test_duplicate_job_points_to_existing` | PASS |  | 1.00 |
| T-123 | test_jobs_ui | `test_job_access_control` | PASS |  | 0.34 |
| T-124 | test_jobs_ui | `test_job_requires_csrf` | PASS |  | 0.28 |
| T-125 | test_jobs_ui | `test_asset_inventory_files_exist_and_are_licensed` | PASS |  | 0.00 |
| T-126 | test_jobs_ui | `test_assets_document_lists_every_file` | PASS |  | 0.00 |
| T-127 | test_jobs_ui | `test_all_static_references_in_css_resolve` | PASS |  | 0.01 |
| T-128 | test_jobs_ui | `test_pages_have_no_inline_styles_or_scripts_and_assets_resolve[/]` | PASS |  | 0.69 |
| T-129 | test_jobs_ui | `test_pages_have_no_inline_styles_or_scripts_and_assets_resolve[/inspection/new]` | PASS |  | 0.38 |
| T-130 | test_jobs_ui | `test_pages_have_no_inline_styles_or_scripts_and_assets_resolve[/history]` | PASS |  | 0.25 |
| T-131 | test_jobs_ui | `test_pages_have_no_inline_styles_or_scripts_and_assets_resolve[/analytics]` | PASS |  | 0.23 |
| T-132 | test_jobs_ui | `test_pages_have_no_inline_styles_or_scripts_and_assets_resolve[/model-performance]` | PASS |  | 0.23 |
| T-133 | test_jobs_ui | `test_pages_have_no_inline_styles_or_scripts_and_assets_resolve[/settings]` | PASS |  | 0.21 |
| T-134 | test_jobs_ui | `test_login_page_assets_and_hero` | PASS |  | 0.06 |
| T-135 | test_jobs_ui | `test_reduced_motion_supported` | PASS |  | 0.00 |
| T-136 | test_jobs_ui | `test_inspection_js_never_fabricates_progress` | PASS |  | 0.00 |
| T-137 | test_jobs_ui | `test_progress_write_failure_does_not_stall_job` | PASS |  | 0.83 |
| T-138 | test_jobs_ui | `test_stalled_job_reported_as_failed` | PASS |  | 0.15 |
| T-139 | C/D Models (YOLO, Roboflow) | `test_success_normalises_center_boxes_and_maps_classes` | PASS |  | 0.00 |
| T-140 | C/D Models (YOLO, Roboflow) | `test_not_configured_reports_missing_vars_without_network` | PASS |  | 0.00 |
| T-141 | C/D Models (YOLO, Roboflow) | `test_invalid_credentials` | PASS |  | 0.00 |
| T-142 | C/D Models (YOLO, Roboflow) | `test_timeout_retries_then_unavailable` | PASS |  | 1.50 |
| T-143 | C/D Models (YOLO, Roboflow) | `test_network_failure` | PASS |  | 1.50 |
| T-144 | C/D Models (YOLO, Roboflow) | `test_recovers_after_transient_5xx` | PASS |  | 0.50 |
| T-145 | C/D Models (YOLO, Roboflow) | `test_rate_limit_retry_after` | PASS |  | 0.00 |
| T-146 | C/D Models (YOLO, Roboflow) | `test_rate_limit_exhausted` | PASS |  | 0.00 |
| T-147 | C/D Models (YOLO, Roboflow) | `test_malformed_json` | PASS |  | 0.00 |
| T-148 | C/D Models (YOLO, Roboflow) | `test_missing_predictions_list` | PASS |  | 0.00 |
| T-149 | C/D Models (YOLO, Roboflow) | `test_missing_prediction_fields_are_skipped_and_reported` | PASS |  | 0.00 |
| T-150 | C/D Models (YOLO, Roboflow) | `test_404_model_not_found` | PASS |  | 0.00 |
| T-151 | C/D Models (YOLO, Roboflow) | `test_class_map_file_overrides` | PASS |  | 0.00 |
| T-152 | C/D Models (YOLO, Roboflow) | `test_yolo_refuses_untrained_or_unknown_weights` | PASS |  | 0.00 |
| T-153 | C/D Models (YOLO, Roboflow) | `test_yolo_refuses_pretrained_coco_weights` | PASS |  | 0.01 |
| T-154 | C/D Models (YOLO, Roboflow) | `test_trained_weights_load_independently_with_correct_classes` | PASS |  | 0.04 |
| T-155 | C/D Models (YOLO, Roboflow) | `test_yolo_inference_on_unseen_test_image` | PASS |  | 0.15 |
| T-156 | C/D Models (YOLO, Roboflow) | `test_yolo_different_resolutions[size0]` | PASS |  | 0.05 |
| T-157 | C/D Models (YOLO, Roboflow) | `test_yolo_different_resolutions[size1]` | PASS |  | 0.05 |
| T-158 | C/D Models (YOLO, Roboflow) | `test_yolo_different_resolutions[size2]` | PASS |  | 0.05 |
| T-159 | C/D Models (YOLO, Roboflow) | `test_yolo_different_resolutions[size3]` | PASS |  | 0.06 |
| T-160 | C/D Models (YOLO, Roboflow) | `test_yolo_multiple_defects_image` | PASS |  | 0.05 |
| T-161 | C/D Models (YOLO, Roboflow) | `test_yolo_blank_image_has_few_or_no_detections` | PASS |  | 0.04 |
| T-162 | C/D Models (YOLO, Roboflow) | `test_yolo_latency_cpu` | PASS |  | 0.17 |
| T-163 | C/D Models (YOLO, Roboflow) | `test_yolo_uses_validation_chosen_agnostic_nms` | PASS |  | 1.06 |
| T-164 | G Severity & quality | `test_all_four_severity_categories_reachable` | PASS |  | 0.00 |
| T-165 | G Severity & quality | `test_confidence_does_not_change_severity_score` | PASS |  | 0.00 |
| T-166 | G Severity & quality | `test_larger_defect_more_severe` | PASS |  | 0.00 |
| T-167 | G Severity & quality | `test_fabric_profile_changes_severity` | PASS |  | 0.00 |
| T-168 | G Severity & quality | `test_cluster_raises_severity` | PASS |  | 0.00 |
| T-169 | G Severity & quality | `test_pass_when_clean_and_both_models_agree` | PASS |  | 0.00 |
| T-170 | G Severity & quality | `test_no_detection_pass_includes_caveat` | PASS |  | 0.00 |
| T-171 | G Severity & quality | `test_reject_on_confirmed_critical` | PASS |  | 0.00 |
| T-172 | G Severity & quality | `test_small_hole_is_moderate_like_four_point_short_defect` | PASS |  | 0.00 |
| T-173 | G Severity & quality | `test_low_confidence_critical_goes_to_review_not_reject` | PASS |  | 0.00 |
| T-174 | G Severity & quality | `test_reject_on_low_quality_index` | PASS |  | 0.00 |
| T-175 | G Severity & quality | `test_borderline_band_goes_to_review` | PASS |  | 0.00 |
| T-176 | G Severity & quality | `test_boundary_exactly_pass_qi_passes` | PASS |  | 0.00 |
| T-177 | G Severity & quality | `test_model_disagreement_triggers_review` | PASS |  | 0.00 |
| T-178 | G Severity & quality | `test_one_model_unavailable_triggers_review` | PASS |  | 0.00 |
| T-179 | G Severity & quality | `test_both_models_failed_is_review_with_reason` | PASS |  | 0.00 |
| T-180 | G Severity & quality | `test_anomaly_without_detections_triggers_review` | PASS |  | 0.00 |
| T-181 | G Severity & quality | `test_missing_image_info_handled` | PASS |  | 0.00 |
| T-182 | G Severity & quality | `test_calibrated_scale_uses_four_point_and_points_per_area` | PASS |  | 0.00 |
| T-183 | G Severity & quality | `test_explanations_present_for_every_decision` | PASS |  | 0.00 |
| T-184 | G Severity & quality | `test_reject_downgraded_to_review_when_models_disagree` | PASS |  | 0.00 |
| T-185 | K PDF reports | `test_pdf_created_opens_and_contains_fields` | PASS |  | 0.04 |
| T-186 | K PDF reports | `test_pdf_many_detections_paginate` | PASS |  | 0.10 |
| T-187 | K PDF reports | `test_pdf_no_detections_and_missing_images` | PASS |  | 0.03 |
| T-188 | K PDF reports | `test_pdf_images_embedded` | PASS |  | 0.04 |

## N. Live end-to-end workflow (gunicorn over HTTP)

Roboflow calls went over real HTTP to a local stand-in server implementing the Roboflow API contract, because detect.roboflow.com is blocked by this environment's network policy. Live Roboflow inference is untested.

| ID | Scenario | Step | Expected | Actual | Status |
|---|---|---|---|---|---|
| E2E-01 | workflow | 1. Open the application | login page 200 | 200 | PASS |
| E2E-02 | workflow | 2. Log in | 302 to dashboard | 302 | PASS |
| E2E-03 | workflow | 3. Create a new inspection (open form) | form 200 | 200 | PASS |
| E2E-04 | workflow | 4. Enter lot and roll information | fields accepted | E2E-LOT-1 / R-001 (validated server-side in step 5) | PASS |
| E2E-05 | workflow | 5. Upload a real fabric image | 302 to results | 302 in 1.6s | PASS |
| E2E-06 | workflow | 6. Validate and preprocess | image decoded, metadata stored | 640x640 | PASS |
| E2E-07 | workflow | 7. Execute Roboflow inference | status ok via HTTP | ok | PASS |
| E2E-08 | workflow | 8. Execute custom YOLO inference | status ok | ok | PASS |
| E2E-09 | workflow | 9. Compare predictions | comparison stored | {'agreement_score': 1.0, 'centroid_shift': 0.0008, 'class_conflicts': [], 'iou_threshold': 0.5, 'matched': 1,  | PASS |
| E2E-10 | workflow | 10. Fuse predictions | fused detections stored with provenance | 1 fused | PASS |
| E2E-11 | workflow | 11. Calculate defect measurements | measurement per fused box | {'count': 1, 'largest_bbox_area_fraction': 0.017088, 'mean_nearest_defect_norm': None, 'px_per_mm': None, 'tot | PASS |
| E2E-12 | workflow | 12. Generate heatmaps | heatmap image served | 200 | PASS |
| E2E-13 | workflow | 13. Calculate defect severity | severity for every fused box | {'critical': 0, 'major': 0, 'minor': 1, 'moderate': 0} | PASS |
| E2E-14 | workflow | 14. Generate quality assessment | decision with explanation | PASS QI=94.0 | PASS |
| E2E-15 | workflow | 15. Display inspection results | results page 200 | 200 | PASS |
| E2E-16 | workflow | 16. Save inspection to the database | completed record | completed | PASS |
| E2E-17 | workflow | 17. Open inspection history | inspection listed | 200 | PASS |
| E2E-18 | workflow | 18. Generate PDF report | application/pdf | 354111 bytes in 0.04s | PASS |
| E2E-19 | workflow | 19. Download and verify the PDF | opens; contains code, decision, lot, QI | 2 pages | PASS |
| E2E-20 | workflow | 20. Restart and verify stored data | same record after restart | FE-20261220-8D8CD5 | PASS |
| E2E-21 | defect image | S1. Image containing defects | completed, defects found | 1 fused, PASS | PASS |
| E2E-22 | no-defect image | S2. Image with no ground-truth defects | completed; no-detection caveat shown if no detections | 0 detections, PASS | PASS |
| E2E-23 | invalid image | S3. Invalid (truncated) image | 400 with validation message | 400 | PASS |
| E2E-24 | multi-defect image | S4. Image with multiple defect types (ground truth) | completed; detected classes listed | detected classes ['thread_defect'] | PASS |
| E2E-25 | model disagreement | S5. Models disagree (stand-in returns other classes) | REVIEW, disagreement recorded, individual predictions kept | REVIEW; ['Model agreement 0.00 below 0.5', '1 overlapping detection(s) with conflicting classes'] | PASS |
| E2E-26 | one model unavailable | S6. Roboflow unavailable (connection refused) | completes with YOLO, REVIEW, failure reported | rf=unavailable yolo=ok REVIEW | PASS |
| E2E-27 | concurrency | S7. 4 concurrent inspections | all 302 | [[302, 0.9912223815917969], [302, 0.9026234149932861], [302, 1.0271966457366943], [302, 0.5024347305297852]] | PASS |

## I. Browser visual QA (headless Chrome, live gunicorn)

Viewports: {'desktop': [1440, 900], 'laptop': [1280, 800], 'tablet': [820, 1180], 'mobile': [390, 844]}. Checks per page: console errors, failed requests, broken images, horizontal overflow; plus the live upload -> progress -> result flow, viewer, report download, modals, theme, sidebar, keyboard focus, reduced motion. Screenshots: `reports/screenshots/`.

| ID | Check | Status | Detail |
|---|---|---|---|
| VQA-001 | desktop dashboard: no console errors | PASS | [] |
| VQA-002 | desktop dashboard: no failed requests | PASS | [] |
| VQA-003 | desktop dashboard: no broken images | PASS | [] |
| VQA-004 | desktop dashboard: no horizontal overflow | PASS | 0px |
| VQA-005 | desktop new_inspection: no console errors | PASS | [] |
| VQA-006 | desktop new_inspection: no failed requests | PASS | [] |
| VQA-007 | desktop new_inspection: no broken images | PASS | [] |
| VQA-008 | desktop new_inspection: no horizontal overflow | PASS | 0px |
| VQA-009 | desktop results: no console errors | PASS | [] |
| VQA-010 | desktop results: no failed requests | PASS | [] |
| VQA-011 | desktop results: no broken images | PASS | [] |
| VQA-012 | desktop results: no horizontal overflow | PASS | 0px |
| VQA-013 | desktop compare_models: no console errors | PASS | [] |
| VQA-014 | desktop compare_models: no failed requests | PASS | [] |
| VQA-015 | desktop compare_models: no broken images | PASS | [] |
| VQA-016 | desktop compare_models: no horizontal overflow | PASS | 0px |
| VQA-017 | desktop history: no console errors | PASS | [] |
| VQA-018 | desktop history: no failed requests | PASS | [] |
| VQA-019 | desktop history: no broken images | PASS | [] |
| VQA-020 | desktop history: no horizontal overflow | PASS | 0px |
| VQA-021 | desktop analytics: no console errors | PASS | [] |
| VQA-022 | desktop analytics: no failed requests | PASS | [] |
| VQA-023 | desktop analytics: no broken images | PASS | [] |
| VQA-024 | desktop analytics: no horizontal overflow | PASS | 0px |
| VQA-025 | desktop model_performance: no console errors | PASS | [] |
| VQA-026 | desktop model_performance: no failed requests | PASS | [] |
| VQA-027 | desktop model_performance: no broken images | PASS | [] |
| VQA-028 | desktop model_performance: no horizontal overflow | PASS | 0px |
| VQA-029 | desktop settings: no console errors | PASS | [] |
| VQA-030 | desktop settings: no failed requests | PASS | [] |
| VQA-031 | desktop settings: no broken images | PASS | [] |
| VQA-032 | desktop settings: no horizontal overflow | PASS | 0px |
| VQA-033 | desktop not_found: no console errors | PASS | [] |
| VQA-034 | desktop not_found: no failed requests | PASS | [] |
| VQA-035 | desktop not_found: no broken images | PASS | [] |
| VQA-036 | desktop not_found: no horizontal overflow | PASS | 0px |
| VQA-037 | laptop dashboard: no console errors | PASS | [] |
| VQA-038 | laptop dashboard: no failed requests | PASS | [] |
| VQA-039 | laptop dashboard: no broken images | PASS | [] |
| VQA-040 | laptop dashboard: no horizontal overflow | PASS | 0px |
| VQA-041 | laptop new_inspection: no console errors | PASS | [] |
| VQA-042 | laptop new_inspection: no failed requests | PASS | [] |
| VQA-043 | laptop new_inspection: no broken images | PASS | [] |
| VQA-044 | laptop new_inspection: no horizontal overflow | PASS | 0px |
| VQA-045 | laptop results: no console errors | PASS | [] |
| VQA-046 | laptop results: no failed requests | PASS | [] |
| VQA-047 | laptop results: no broken images | PASS | [] |
| VQA-048 | laptop results: no horizontal overflow | PASS | 0px |
| VQA-049 | laptop compare_models: no console errors | PASS | [] |
| VQA-050 | laptop compare_models: no failed requests | PASS | [] |
| VQA-051 | laptop compare_models: no broken images | PASS | [] |
| VQA-052 | laptop compare_models: no horizontal overflow | PASS | 0px |
| VQA-053 | laptop history: no console errors | PASS | [] |
| VQA-054 | laptop history: no failed requests | PASS | [] |
| VQA-055 | laptop history: no broken images | PASS | [] |
| VQA-056 | laptop history: no horizontal overflow | PASS | 0px |
| VQA-057 | laptop analytics: no console errors | PASS | [] |
| VQA-058 | laptop analytics: no failed requests | PASS | [] |
| VQA-059 | laptop analytics: no broken images | PASS | [] |
| VQA-060 | laptop analytics: no horizontal overflow | PASS | 0px |
| VQA-061 | laptop model_performance: no console errors | PASS | [] |
| VQA-062 | laptop model_performance: no failed requests | PASS | [] |
| VQA-063 | laptop model_performance: no broken images | PASS | [] |
| VQA-064 | laptop model_performance: no horizontal overflow | PASS | 0px |
| VQA-065 | laptop settings: no console errors | PASS | [] |
| VQA-066 | laptop settings: no failed requests | PASS | [] |
| VQA-067 | laptop settings: no broken images | PASS | [] |
| VQA-068 | laptop settings: no horizontal overflow | PASS | 0px |
| VQA-069 | laptop not_found: no console errors | PASS | [] |
| VQA-070 | laptop not_found: no failed requests | PASS | [] |
| VQA-071 | laptop not_found: no broken images | PASS | [] |
| VQA-072 | laptop not_found: no horizontal overflow | PASS | 0px |
| VQA-073 | tablet dashboard: no console errors | PASS | [] |
| VQA-074 | tablet dashboard: no failed requests | PASS | [] |
| VQA-075 | tablet dashboard: no broken images | PASS | [] |
| VQA-076 | tablet dashboard: no horizontal overflow | PASS | 0px |
| VQA-077 | tablet new_inspection: no console errors | PASS | [] |
| VQA-078 | tablet new_inspection: no failed requests | PASS | [] |
| VQA-079 | tablet new_inspection: no broken images | PASS | [] |
| VQA-080 | tablet new_inspection: no horizontal overflow | PASS | 0px |
| VQA-081 | tablet results: no console errors | PASS | [] |
| VQA-082 | tablet results: no failed requests | PASS | [] |
| VQA-083 | tablet results: no broken images | PASS | [] |
| VQA-084 | tablet results: no horizontal overflow | PASS | 0px |
| VQA-085 | tablet compare_models: no console errors | PASS | [] |
| VQA-086 | tablet compare_models: no failed requests | PASS | [] |
| VQA-087 | tablet compare_models: no broken images | PASS | [] |
| VQA-088 | tablet compare_models: no horizontal overflow | PASS | 0px |
| VQA-089 | tablet history: no console errors | PASS | [] |
| VQA-090 | tablet history: no failed requests | PASS | [] |
| VQA-091 | tablet history: no broken images | PASS | [] |
| VQA-092 | tablet history: no horizontal overflow | PASS | 0px |
| VQA-093 | tablet analytics: no console errors | PASS | [] |
| VQA-094 | tablet analytics: no failed requests | PASS | [] |
| VQA-095 | tablet analytics: no broken images | PASS | [] |
| VQA-096 | tablet analytics: no horizontal overflow | PASS | 0px |
| VQA-097 | tablet model_performance: no console errors | PASS | [] |
| VQA-098 | tablet model_performance: no failed requests | PASS | [] |
| VQA-099 | tablet model_performance: no broken images | PASS | [] |
| VQA-100 | tablet model_performance: no horizontal overflow | PASS | 0px |
| VQA-101 | tablet settings: no console errors | PASS | [] |
| VQA-102 | tablet settings: no failed requests | PASS | [] |
| VQA-103 | tablet settings: no broken images | PASS | [] |
| VQA-104 | tablet settings: no horizontal overflow | PASS | 0px |
| VQA-105 | tablet not_found: no console errors | PASS | [] |
| VQA-106 | tablet not_found: no failed requests | PASS | [] |
| VQA-107 | tablet not_found: no broken images | PASS | [] |
| VQA-108 | tablet not_found: no horizontal overflow | PASS | 0px |
| VQA-109 | mobile dashboard: no console errors | PASS | [] |
| VQA-110 | mobile dashboard: no failed requests | PASS | [] |
| VQA-111 | mobile dashboard: no broken images | PASS | [] |
| VQA-112 | mobile dashboard: no horizontal overflow | PASS | 0px |
| VQA-113 | mobile new_inspection: no console errors | PASS | [] |
| VQA-114 | mobile new_inspection: no failed requests | PASS | [] |
| VQA-115 | mobile new_inspection: no broken images | PASS | [] |
| VQA-116 | mobile new_inspection: no horizontal overflow | PASS | 0px |
| VQA-117 | mobile results: no console errors | PASS | [] |
| VQA-118 | mobile results: no failed requests | PASS | [] |
| VQA-119 | mobile results: no broken images | PASS | [] |
| VQA-120 | mobile results: no horizontal overflow | PASS | 0px |
| VQA-121 | mobile compare_models: no console errors | PASS | [] |
| VQA-122 | mobile compare_models: no failed requests | PASS | [] |
| VQA-123 | mobile compare_models: no broken images | PASS | [] |
| VQA-124 | mobile compare_models: no horizontal overflow | PASS | 0px |
| VQA-125 | mobile history: no console errors | PASS | [] |
| VQA-126 | mobile history: no failed requests | PASS | [] |
| VQA-127 | mobile history: no broken images | PASS | [] |
| VQA-128 | mobile history: no horizontal overflow | PASS | 0px |
| VQA-129 | mobile analytics: no console errors | PASS | [] |
| VQA-130 | mobile analytics: no failed requests | PASS | [] |
| VQA-131 | mobile analytics: no broken images | PASS | [] |
| VQA-132 | mobile analytics: no horizontal overflow | PASS | 0px |
| VQA-133 | mobile model_performance: no console errors | PASS | [] |
| VQA-134 | mobile model_performance: no failed requests | PASS | [] |
| VQA-135 | mobile model_performance: no broken images | PASS | [] |
| VQA-136 | mobile model_performance: no horizontal overflow | PASS | 0px |
| VQA-137 | mobile settings: no console errors | PASS | [] |
| VQA-138 | mobile settings: no failed requests | PASS | [] |
| VQA-139 | mobile settings: no broken images | PASS | [] |
| VQA-140 | mobile settings: no horizontal overflow | PASS | 0px |
| VQA-141 | mobile not_found: no console errors | PASS | [] |
| VQA-142 | mobile not_found: no failed requests | PASS | [] |
| VQA-143 | mobile not_found: no broken images | PASS | [] |
| VQA-144 | mobile not_found: no horizontal overflow | PASS | 0px |
| VQA-145 | dashboard counter animates to the database value | PASS | shown 9, db 9 |
| VQA-146 | theme toggle switches to light | PASS |  |
| VQA-147 | theme persists after reload | PASS |  |
| VQA-148 | sidebar collapses | PASS |  |
| VQA-149 | user dropdown opens | PASS |  |
| VQA-150 | upload preview shows the selected image | PASS |  |
| VQA-151 | scan animation runs while job is running | PASS |  |
| VQA-152 | scan animation stops when job completes | PASS |  |
| VQA-153 | all 7 stages reach a terminal state | PASS | ['done', 'done', 'skipped', 'done', 'done', 'done', 'done'] |
| VQA-154 | Roboflow stage honestly shown as skipped (not configured) | PASS | ['done', 'done', 'skipped', 'done', 'done', 'done', 'done'] |
| VQA-155 | progress shows 7 of 7 | PASS | 7 of 7 stages · 100% |
| VQA-156 | boxes drawn on the live image equal saved fused detections | PASS | drawn 0, saved 0 |
| VQA-157 | live verdict equals stored decision | PASS | REVIEW |
| VQA-158 | viewer YOLO tab shows exactly the saved YOLO boxes | PASS | 0 vs 0 |
| VQA-159 | compare slider visible in compare mode | PASS |  |
| VQA-160 | viewer zoom in works | PASS | 196% |
| VQA-161 | viewer zoom reset works | PASS |  |
| VQA-162 | report download produces a PDF | PASS | FE-20261220-D0398C.pdf |
| VQA-163 | review confirmation modal opens | PASS |  |
| VQA-164 | review recorded via modal + toast shown | PASS |  |
| VQA-165 | history cards view toggle | PASS |  |
| VQA-166 | history live search filters rows | PASS | 1 |
| VQA-167 | settings add-user modal opens | PASS |  |
| VQA-168 | keyboard focus is visible | PASS | solid |
| VQA-169 | no console errors during interactions | PASS | [] |
| VQA-170 | reduced motion disables decorative animation | PASS | 0s |
| VQA-171 | reduced motion shows final counter value immediately | PASS | 10 |

## M. Performance

Hardware: 2 CPU cores, 7 GB RAM, no GPU; server gunicorn 1 worker x 4 threads.

Live server:

```
{
 "startup_s": 1.69,
 "inspection_request_s": 1.61,
 "pdf_generation_s": 0.04,
 "concurrent_4_total_s": 1.22,
 "concurrent_4_each_s": [
  0.99,
  0.9,
  1.03,
  0.5
 ]
}
```

In-process pipeline stages by image size (ms):

| Image | Upload bytes | Preprocess | YOLO | Full pipeline |
|---|---|---|---|---|
| 640x640 | 156264 | 7.1 | 47.7 | 285.0 |
| 1280x960 | 328913 | 17.1 | 31.8 | 236.5 |
| 2560x1920 | 923455 | 77.0 | 33.0 | 288.2 |
| 4000x3000 | 1677815 | 232.7 | 41.4 | 344.7 |

Model load 1191 ms; peak RSS 1256.2 MB. Roboflow latency: not measured: Roboflow API unreachable from this environment.

## C. Model evaluation (independent test split)

```
{
 "precision": 0.4649,
 "recall": 0.5074,
 "f1": 0.4852,
 "mAP50": 0.495,
 "mAP50-95": 0.2138,
 "false_negative_rate": 0.4926,
 "false_discovery_rate": 0.5351
}
```
Weak classes: broken_yarn, foreign_body. Latency {'device': 'cpu (2 cores)', 'imgsz': 416, 'mean_ms': 46.1, 'p50_ms': 43.5, 'p95_ms': 63.3, 'n': 527}.

## E. Fusion selection experiment

```
{
 "split": "val",
 "images": 200,
 "second_detector": "yolo_hflip_proxy",
 "metric": "class-mean AP@0.5",
 "results": {
  "yolo_only": 0.4946,
  "yolo_hflip_proxy_only": 0.4714,
  "fused_wbf": 0.5041,
  "fused_nms": 0.4761,
  "fused_confidence": 0.4799
 },
 "selected_method": "wbf",
 "roboflow_failures": 0,
 "caveat": "Roboflow was not reachable/configured: the second detector is a horizontal-flip self-ensemble of the custom model. Rerun this script with Roboflow configured before relying on the selection."
}
```

## F. Texture anomaly detector

Test AUROC 0.6163 on 13220 tiles; TPR 0.1021 / FPR 0.044 at threshold.

## L. Security findings

Tested (see `test_api.py`, `test_db.py`, `test_cv.py`): SQL injection (login, history filters), stored XSS (notes, inspector name), CSRF on every POST, unauthenticated access to every protected route, open redirect, malicious/mislabelled uploads, upload size limit, path traversal on media routes, server-generated storage names, session cookie flags and tampering, login throttling, admin-only settings, API key never rendered, debug off, no tracebacks, strict CSP without inline scripts.

Residual risks: login throttle is in-memory (per worker, reset on restart); `SESSION_COOKIE_SECURE` must be enabled behind HTTPS; no external penetration test was performed.

## O. Bugs found and fixed

| ID | Found by | Symptom | Root cause | Fix | Retest |
|---|---|---|---|---|---|
| BUG-001 | Running the split (`dataset_splitter`) | `SameFileError` when linking split files; preprocessing silently overwrote images | Unique IDs built from the first 80 characters of file stems; different Roboflow files share long prefixes | ID = sanitised stem + 10-char SHA-1 of the full source path; explicit collision check; processed folder cleared before each run | Preprocess rerun: 3530 images = 3530 label files; split ran with 0 leaking groups |
| BUG-002 | Code review before first run | `sqlite3.Connection` has no settable attributes: migrations would raise `AttributeError` | Stray attribute assignment in `database/db.py::migrate` | Line removed | `test_db.py::test_migrations_*` pass |
| BUG-003 | `test_quality_engine.py::test_low_confidence_critical_goes_to_review_not_reject` | A single low-confidence detection could cause automatic REJECT through the area / Quality Index limits | Area and QI limits counted provisional (low-confidence) detections | Rejection now uses only confident detections; limits crossed only via low-confidence detections route to REVIEW | Quality/fusion/model suites: 53 passed |
| BUG-004 | Calibration review | Default `max_defect_area_fraction` 5% would reject nearly any visible hole | Training images are close-ups (median hole box 2.8% of frame); default assumed full-width roll images | Profile defaults raised (general 30%, denim 40%, knit 30%, premium 15%) and documented as uncalibrated defaults | Profiles regenerated |
| BUG-005 | `test_fusion.py::test_compare_counts_and_class_conflict` | Test failure | Test compared a value rounded to 4 decimals with exact 1/3 (test defect, not code) | Tolerance 1e-4 | Pass |
| BUG-006 | `test_api.py::test_e2e_inspection_with_defects_real_yolo` (first run with trained weights) | Results page crashed with `TypeError: 'builtin_function_or_method' object is not iterable` | Jinja resolved `a.severity.items` to the dict method `items` instead of the key | Use `a.severity['items']`; audited all templates for `.items` attribute access | E2E/XSS/review tests pass |
| BUG-007 | `test_cv.py::test_invalid_inputs_rejected[php-as-jpg]` (full suite run) | Uploading a non-image disguised as .jpg raised `ModuleNotFoundError: pi_heif` (HTTP 500) once Ultralytics was imported | Ultralytics monkey-patches `PIL.Image.open` and, on unidentified files, imports optional `pi_heif` | Decoder failures of any type are reported as invalid images (decompression-bomb error kept separate) | CV and upload security tests pass |
| BUG-008 | `test_api.py::test_e2e_dual_model_disagreement_via_stub` | Provenance assertion failed | Test picked an image with no custom-model detections (test defect) | Test now selects an image on which the custom model detects defects | Pass |
| BUG-009 | `test_api.py::test_e2e_dual_model_disagreement_via_stub` (with real detections) | A defect seen by both models but with different classes was counted twice and drove an automatic REJECT | Class-aware fusion kept both boxes; quality engine allowed REJECT under significant model disagreement | Spatially matched class conflicts fuse into one `class_conflict` box (confidence halved); REJECT under significant disagreement becomes REVIEW with the reasons listed | New unit tests + full regression |
| BUG-010 | UI review of live screenshots | One physical defect shown twice with different classes (thread_defect + knot) | Ultralytics default NMS is per class | Class-agnostic NMS at inference, selected on validation (precision 0.464 -> 0.542, recall 0.447 -> 0.441); evidence in calibration.json; test metrics for the deployed setting added | `test_yolo_uses_validation_chosen_agnostic_nms` + full regression |
| BUG-011 | UI review | Thresholds printed as a raw Python dict; severity doughnut oversized; `/favicon.ico` 404 | Template shortcuts | Formatted thresholds text, fixed chart container, favicon + redirect route | Screenshots re-taken |
| BUG-012 | Visual QA (`scripts/visual_qa.py`), mobile/tablet | Horizontal overflow: dashboard 73 px, history 405 px at 390 px width | Undefined `min-w-0` utility let card text force width; absolutely positioned screen-reader label escaped the scrolling table | Added `.min-w-0`, `position: relative` on `.table-responsive` | 0 px overflow on all pages at 4 viewports |
| BUG-013 | Visual QA interaction run | PDF report dropdown rendered behind the stat cards (click intercepted) | Entrance animation creates a stacking context per section; later sections painted over the menu | Header row raised (`.fe-raise`) | Report download test passes |
| BUG-014 | Visual QA live inspection (intermittent, 1 of ~6 browser runs) | Job stuck after "comparison" stage; client polled for 60 s | Progress writes shared the inspection connection and waited up to 30 s on a SQLite lock; a failure there also blocked recording the final status. Root cause not reproduced in 3 further browser runs and 6 HTTP runs | Progress uses its own connection with a 5 s lock wait and can never stop the job; final status retried 5x; watchdog marks jobs with no progress for 120 s as failed; SIGUSR2 thread-dump hook added for diagnosis | New tests `test_progress_write_failure_does_not_stall_job`, `test_stalled_job_reported_as_failed`; 3 clean browser runs |
| BUG-015 | Visual QA (test defect) | Reduced-motion counter check compared with a count taken before the live inspection added a record | Stale expected value in the QA script | Count re-read at check time | Pass |
