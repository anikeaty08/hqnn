# Shared cache (backend app/core/cache.py): PubChem and web-search lookups, and model predictions keyed
# by model version. One small Valkey node (Redis-compatible) in the private subnets, reachable only from
# the API and CPU workers, TLS in transit and encrypted at rest. A cache outage costs latency, never
# correctness: the app treats every cache error as a miss. Realtime fan-out stays on Postgres NOTIFY.
resource "aws_elasticache_subnet_group" "cache" {
  name       = "hqnn-${var.env}-cache"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_security_group" "cache" {
  name   = "hqnn-cache"
  vpc_id = aws_vpc.main.id
  ingress {
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
}

resource "aws_elasticache_replication_group" "cache" {
  replication_group_id       = "hqnn-${var.env}"
  description                = "hqnn shared cache: external lookups and predictions"
  engine                     = "valkey"
  engine_version             = "8.0"
  parameter_group_name       = "default.valkey8" # volatile-lru: every key the app writes has a TTL
  node_type                  = var.cache_node_type
  num_cache_clusters         = 1 # a cache: losing it means misses, so no replica to start
  port                       = 6379
  subnet_group_name          = aws_elasticache_subnet_group.cache.name
  security_group_ids         = [aws_security_group.cache.id]
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  automatic_failover_enabled = false
  snapshot_retention_limit   = 0 # nothing here needs a backup
  apply_immediately          = true
}

locals {
  # rediss:// = TLS; the node has no AUTH token, access is limited by the security group above
  cache_url = "rediss://${aws_elasticache_replication_group.cache.primary_endpoint_address}:6379/0"
}
