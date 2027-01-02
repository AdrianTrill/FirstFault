# A small model on a laptop

FirstFault 0.3.1 with Qwen 3.5 (9 billion parameters, as Ollama ships it), on a MacBook with an M4 and 24 GB of memory. It investigated the [recordings](https://huggingface.co/datasets/AdrianTrill/broken-kubernetes-clusters) of HolmesGPT's cases, with one run per case, an hour per run, and a context of 65,536 tokens. The judge is the same as for all other runs on these cases.

It solved 7 of 23, gave 6 wrong answers, and had no answer after an hour in 10. DeepSeek V4.1 Flash solves the same cases in 65 of 69 runs.

What to keep in mind:

- **It was stopped early.** All 47 cases were planned. After 23, in the order of their names, the result was clear. One more case crashed, because the model wrote nothing when it was asked for a summary, and was not repeated.
- **The laptop was shared.** Shortly after midnight, other programs started to use it too, and from then on the model answered about 40 times an hour instead of 70. So some of the 10 runs without an answer might have got one on an idle laptop.
- **The cost in the files means nothing.** It is calculated with DeepSeek's prices.

| Case | Result | Minutes | Model calls | DeepSeek |
| --- | --- | --- | --- | --- |
| 02_what_is_wrong_with_pod | solved | 40 | 32 | 3 of 3 |
| 09_crashpod | solved | 5 | 5 | 3 of 3 |
| 11_init_containers | wrong | 9 | 12 | 3 of 3 |
| 12_job_crashing | solved | 6 | 6 | 3 of 3 |
| 13a_pending_node_selector_basic | solved | 26 | 54 | 3 of 3 |
| 14_pending_resources | wrong | 45 | 60 | 3 of 3 |
| 15_failed_readiness_probe | wrong | 39 | 32 | 3 of 3 |
| 19_detect_missing_app_details | wrong | 7 | 7 | 3 of 3 |
| 21_job_fail_curl_no_svc_account | no answer | 60 | 20 | 3 of 3 |
| 24_misconfigured_pvc | solved | 8 | 10 | 3 of 3 |
| 25_misconfigured_ingress_class | solved | 43 | 53 | 3 of 3 |
| 42_dns_issues_result_new_tools_no_runbook | no answer | 60 | 37 | 3 of 3 |
| 64_keda_vs_hpa_confusion | no answer | 60 | 54 | 3 of 3 |
| 65_health_check_followup | no answer | 60 | 28 | 2 of 3 |
| 66_http_error_needle | no answer | 60 | 51 | 3 of 3 |
| 67_performance_degradation | no answer | 60 | 43 | 3 of 3 |
| 68_cascading_failures | wrong | 51 | 34 | 2 of 3 |
| 69_rate_limit_exhaustion | solved | 53 | 34 | 3 of 3 |
| 70_memory_leak_detection | no answer | 60 | 48 | 2 of 3 |
| 71_connection_pool_starvation | no answer | 60 | 37 | 2 of 3 |
| 73a_time_window_anomaly | wrong | 21 | 11 | 3 of 3 |
| 73b_time_window_anomaly | no answer | 60 | 25 | 3 of 3 |
| 74_config_change_impact | no answer | 60 | 37 | 3 of 3 |
