# Optional DNS + TLS: created only when a Route 53 hosted zone is supplied (hosted_zone_id).
# Without it, pass certificate_arn and point DNS at the ALB yourself.
locals {
  dns_enabled = var.hosted_zone_id != ""
  app_fqdn    = "${var.subdomain}.${var.domain_name}"
  # Reference the validation (not just the cert) so the listener waits for issuance.
  alb_certificate_arn = local.dns_enabled ? aws_acm_certificate_validation.app[0].certificate_arn : var.certificate_arn
}

resource "aws_acm_certificate" "app" {
  count             = local.dns_enabled ? 1 : 0
  domain_name       = local.app_fqdn
  validation_method = "DNS"
  lifecycle { create_before_destroy = true }
}

resource "aws_route53_record" "cert_validation" {
  for_each = local.dns_enabled ? {
    for o in aws_acm_certificate.app[0].domain_validation_options : o.domain_name => {
      name   = o.resource_record_name
      type   = o.resource_record_type
      record = o.resource_record_value
    }
  } : {}
  zone_id         = var.hosted_zone_id
  name            = each.value.name
  type            = each.value.type
  records         = [each.value.record]
  ttl             = 60
  allow_overwrite = true
}

resource "aws_acm_certificate_validation" "app" {
  count                   = local.dns_enabled ? 1 : 0
  certificate_arn         = aws_acm_certificate.app[0].arn
  validation_record_fqdns = [for r in aws_route53_record.cert_validation : r.fqdn]
}

resource "aws_route53_record" "app" {
  count   = local.dns_enabled ? 1 : 0
  zone_id = var.hosted_zone_id
  name    = local.app_fqdn
  type    = "A"
  alias {
    name                   = aws_lb.main.dns_name
    zone_id                = aws_lb.main.zone_id
    evaluate_target_health = true
  }
}
