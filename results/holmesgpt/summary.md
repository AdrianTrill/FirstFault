| Tool | Passed (95% interval) | Always | Never | Seconds | Calls | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| FirstFault 0.1.0 | 76.6% (65.2% to 87.2%) | 32 | 7 | 109 | 21 | $0.015 |
| HolmesGPT 0.50.0 | 89.4% (81.6% to 96.5%) | 40 | 2 | 71 | 6 | $0.005 |
| FirstFault 0.2.0rc1, made after seeing these cases | 84.4% (73.8% to 93.6%) | 38 | 6 | 75 | 17 | $0.012 |
| FirstFault 0.2.0, made after seeing these cases | 93.6% (87.9% to 98.6%) | 41 | 1 | 86 | 21 | $0.016 |
| FirstFault 0.3.0, made after seeing these cases | 92.9% (87.2% to 97.9%) | 40 | 1 | 59 | 9 | $0.013 |

| Cases | Number | FirstFault 0.1.0 | HolmesGPT 0.50.0 | FirstFault's lead |
| --- | --- | --- | --- | --- |
| All cases | 47 | 76.6% | 89.4% | -12.8 (-23.4 to -2.8) |
| Only the cause is graded | 41 | 78.9% | 91.1% | -12.2 (-23.6 to -1.6) |
| The wording is graded too | 6 | 61.1% | 77.8% | -16.7 (-38.9 to +0.0) |

| Cases | Number | FirstFault 0.2.0rc1, made after seeing these cases | HolmesGPT 0.50.0 | FirstFault's lead |
| --- | --- | --- | --- | --- |
| All cases | 47 | 84.4% | 89.4% | -5.0 (-14.9 to +3.5) |
| Only the cause is graded | 41 | 86.2% | 91.1% | -4.9 (-15.4 to +4.9) |
| The wording is graded too | 6 | 72.2% | 77.8% | -5.6 (-16.7 to +0.0) |

| Cases | Number | FirstFault 0.2.0, made after seeing these cases | HolmesGPT 0.50.0 | FirstFault's lead |
| --- | --- | --- | --- | --- |
| All cases | 47 | 93.6% | 89.4% | +4.3 (-1.4 to +10.6) |
| Only the cause is graded | 41 | 95.1% | 91.1% | +4.1 (-1.6 to +10.6) |
| The wording is graded too | 6 | 83.3% | 77.8% | +5.6 (-11.1 to +22.2) |

| Cases | Number | FirstFault 0.3.0, made after seeing these cases | HolmesGPT 0.50.0 | FirstFault's lead |
| --- | --- | --- | --- | --- |
| All cases | 47 | 92.9% | 89.4% | +3.5 (-2.8 to +11.3) |
| Only the cause is graded | 41 | 93.5% | 91.1% | +2.4 (-3.3 to +8.9) |
| The wording is graded too | 6 | 88.9% | 77.8% | +11.1 (-22.2 to +50.0) |

| Case | FirstFault 0.1.0 | HolmesGPT 0.50.0 | FirstFault 0.2.0rc1, made after seeing these cases | FirstFault 0.2.0, made after seeing these cases | FirstFault 0.3.0, made after seeing these cases |
| --- | --- | --- | --- | --- | --- |
| 02_what_is_wrong_with_pod | 100% | 100% | 100% | 100% | 100% |
| 09_crashpod | 100% | 100% | 100% | 100% | 100% |
| 10_image_pull_backoff | 100% | 100% | 100% | 100% | 100% |
| 11_init_containers | 100% | 100% | 100% | 100% | 100% |
| 12_job_crashing | 100% | 100% | 100% | 100% | 100% |
| 13a_pending_node_selector_basic | 100% | 100% | 100% | 100% | 100% |
| 14_pending_resources | 100% | 100% | 100% | 100% | 100% |
| 15_failed_readiness_probe | 100% | 100% | 100% | 100% | 100% |
| 19_detect_missing_app_details | 33% | 100% | 100% | 100% | 100% |
| 21_job_fail_curl_no_svc_account | 100% | 100% | 100% | 100% | 100% |
| 24_misconfigured_pvc | 100% | 100% | 100% | 100% | 100% |
| 25_misconfigured_ingress_class | 100% | 100% | 100% | 100% | 100% |
| 42_dns_issues_result_new_tools_no_runbook | 100% | 100% | 100% | 100% | 100% |
| 64_keda_vs_hpa_confusion | 100% | 100% | 100% | 100% | 100% |
| 65_health_check_followup | 67% | 100% | 100% | 100% | 67% |
| 66_http_error_needle | 0% | 100% | 100% | 100% | 100% |
| 67_performance_degradation | 0% | 33% | 100% | 100% | 100% |
| 68_cascading_failures | 0% | 100% | 0% | 67% | 67% |
| 69_rate_limit_exhaustion | 100% | 100% | 100% | 100% | 100% |
| 70_memory_leak_detection | 67% | 0% | 67% | 67% | 67% |
| 71_connection_pool_starvation | 67% | 100% | 0% | 100% | 67% |
| 73a_time_window_anomaly | 100% | 100% | 100% | 100% | 100% |
| 73b_time_window_anomaly | 0% | 100% | 100% | 100% | 100% |
| 74_config_change_impact | 0% | 100% | 100% | 100% | 100% |
| 75_network_flapping | 33% | 33% | 0% | 67% | 33% |
| 76_service_discovery_issue | 100% | 100% | 100% | 100% | 100% |
| 77_liveness_probe_misconfiguration | 100% | 100% | 100% | 100% | 100% |
| 78a_missing_cpu_limits | 100% | 100% | 100% | 100% | 100% |
| 78b_cpu_quota_exceeded | 100% | 100% | 100% | 100% | 100% |
| 79_configmap_mount_issue | 100% | 100% | 100% | 100% | 100% |
| 80_pvc_storage_class_mismatch | 33% | 100% | 0% | 100% | 100% |
| 81_service_account_permission_denied | 100% | 100% | 100% | 100% | 100% |
| 82_pod_anti_affinity_conflict | 100% | 100% | 100% | 100% | 100% |
| 83_secret_not_found | 100% | 100% | 100% | 100% | 100% |
| 84_network_policy_blocking_traffic | 100% | 100% | 100% | 100% | 100% |
| 85_hpa_not_scaling | 100% | 100% | 100% | 100% | 100% |
| 86_configmap_like_but_secret | 100% | 100% | 100% | 100% | 100% |
| 104a_postgres_root_issue | 100% | 100% | 100% | 100% | 100% |
| 107_log_filter_http_status_code | 100% | 100% | 100% | 100% | 100% |
| 108_logs_nearby_lines | 100% | 33% | 100% | 100% | 100% |
| 157_disk_full_statefulset | 33% | 100% | 67% | 100% | 100% |
| 228_appropriate_confidence_imagepull | 100% | 100% | 100% | 100% | 100% |
| 240_not_truncated_when_getting_pods | 0% | 33% | 0% | 0% | 0% |
| 243_pod_names_contain_service | 100% | 100% | 100% | 100% | 100% |
| 249_overconfidence_postgres | 0% | 0% | 0% | 33% | 100% |
| 270_namespace_collision | 100% | 100% | 100% | 67% | 67% |
| 284_log_fetch_transparency | 67% | 67% | 33% | 100% | 100% |
