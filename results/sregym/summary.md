| Tool | Passed (95% interval) | Always | Never | Seconds | Calls | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| FirstFault 0.3.0rc1 | 76.5% (52.9% to 94.1%) | 13 | 4 | 271 | 17 | $0.041 |
| HolmesGPT 0.50.0 | 90.2% (80.4% to 98.0%) | 13 | 0 | 211 | 28 | $0.045 |
| FirstFault 0.3.0, made after seeing these faults | 88.2% (72.5% to 100.0%) | 14 | 1 | 263 | 15 | $0.042 |

| Cases | Number | FirstFault 0.3.0rc1 | HolmesGPT 0.50.0 | FirstFault's lead |
| --- | --- | --- | --- | --- |
| All faults | 17 | 76.5% | 90.2% | -13.7 (-33.3 to +2.0) |

| Fault | FirstFault 0.3.0rc1 | HolmesGPT 0.50.0 | FirstFault 0.3.0, made after seeing these faults |
| --- | --- | --- | --- |
| cronjob_sidecar_blocks_completion_hotel_reservation | 100% | 100% | 100% |
| duplicate_pvc_mounts_social_network | 100% | 67% | 100% |
| edge_request_filter_cpu_saturation | 100% | 100% | 100% |
| env_variable_shadowing_astronomy_shop | 100% | 100% | 100% |
| finalizer_deadlock_controller_hotel_reservation | 100% | 100% | 100% |
| internal_traffic_policy_local_astronomy_shop | 100% | 100% | 100% |
| kafka_poison_pill_hol_block | 0% | 67% | 67% |
| mutating_webhook_resource_limits_social_network | 0% | 33% | 100% |
| namespace_memory_limit | 100% | 100% | 100% |
| network_policy_block | 100% | 100% | 100% |
| rolling_update_misconfigured_social_network | 100% | 100% | 100% |
| search_rate_retry_collapse_hotel_reservation | 0% | 100% | 33% |
| secret_rotation_stale_env_credentials_astronomy_shop | 100% | 100% | 100% |
| service_dns_resolution_failure_social_network | 100% | 67% | 100% |
| service_wrong_pod_selection_hotel_reservation | 100% | 100% | 100% |
| unschedulable_incorrect_port_assignment | 100% | 100% | 100% |
| valkey_auth_disruption | 0% | 100% | 0% |
