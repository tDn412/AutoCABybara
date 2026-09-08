NODE_LABELS = (
    "Host",
    "VM",
    "ServiceInstance",
    "Service",
    "Database",
    "Cache",
    "MessageQueue",
    "Team",
    "Rack",
    "Site",
    "CR",
    "ImpactAnalysis",
    "ImpactFinding",
    "DatabaseSchema",
    "LoadBalancerTarget",
    "LoadBalancerListener",
    "RouteTable",
    "FirewallPolicy",
    "DNSRecord",
    "IAMPolicy",
    "Secret",
    "Config",
    "FeatureFlag",
    "BatchRun",
)

CONSTRAINT_NAMES = {
    "Host": "host_id",
    "VM": "vm_id",
    "ServiceInstance": "service_instance_id",
    "Service": "service_id",
    "Database": "database_id",
    "Cache": "cache_id",
    "MessageQueue": "message_queue_id",
    "Team": "team_id",
    "Rack": "rack_id",
    "Site": "site_id",
    "CR": "cr_id",
    "ImpactAnalysis": "impact_analysis_id",
    "ImpactFinding": "impact_finding_id",
    "DatabaseSchema": "database_schema_id",
    "LoadBalancerTarget": "load_balancer_target_id",
    "LoadBalancerListener": "load_balancer_listener_id",
    "RouteTable": "route_table_id",
    "FirewallPolicy": "firewall_policy_id",
    "DNSRecord": "dns_record_id",
    "IAMPolicy": "iam_policy_id",
    "Secret": "secret_id",
    "Config": "config_id",
    "FeatureFlag": "feature_flag_id",
    "BatchRun": "batch_run_id",
}


def constraint_queries() -> list[str]:
    constraints = [
        f"CREATE CONSTRAINT {CONSTRAINT_NAMES[label]} IF NOT EXISTS "
        f"FOR (n:{label}) REQUIRE n.id IS UNIQUE"
        for label in NODE_LABELS
    ]
    constraints.extend(
        [
            "CREATE CONSTRAINT impact_analysis_idempotency IF NOT EXISTS "
            "FOR (n:ImpactAnalysis) REQUIRE n.idempotency_key IS UNIQUE",
            "CREATE INDEX impact_analysis_created_at IF NOT EXISTS "
            "FOR (n:ImpactAnalysis) ON (n.created_at)",
        ]
    )
    return constraints
