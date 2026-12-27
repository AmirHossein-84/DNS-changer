"""
DNS Changer Pro - DNS Leak, Hijacking & Integrity Auditor
Performs active security auditing: NXDOMAIN interception, query tampering,
true egress resolver leak detection, and IPv6 posture audit.
"""

import random
import string
from typing import Any, Dict, List, Optional

from core.models import is_valid_ipv4
from core.storage import match_dns_provider_details


def generate_random_subdomain(length: int = 16) -> str:
    """Generates a random domain string guaranteed not to exist."""
    chars = string.ascii_lowercase + string.digits
    rand_str = "".join(random.choice(chars) for _ in range(length))
    return f"leak-test-{rand_str}.nonexistent-test-domain.invalid"


def _extract_ip_from_txt_or_a(answers: Any) -> Optional[str]:
    """Helper to extract IP address string from TXT or A query responses."""
    if not answers:
        return None
    for r in answers:
        val = str(r).strip('"')
        if is_valid_ipv4(val):
            return val
    return None


def run_dns_leak_audit(
    adapter_name: str,
    configured_dns: List[str],
    ipv6_dns: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Performs comprehensive security and privacy audit on active DNS:
    1. Configured Resolver Responsiveness & Latency
    2. Egress Resolver IP Identification (Direct vs System resolver)
    3. IPv6 Leak Posture Check
    4. NXDOMAIN Hijacking Check
    5. Known Domain Integrity & Tampering Check
    """
    import dns.exception
    import dns.resolver

    report: Dict[str, Any] = {
        "adapter": adapter_name,
        "configured_dns": configured_dns,
        "ipv6_dns": ipv6_dns or [],
        "resolver_responsive": False,
        "system_resolver_egress": None,
        "configured_resolver_egress": None,
        "leak_detected": False,
        "ipv6_leak_risk": False,
        "nxdomain_hijacked": False,
        "nxdomain_status": "clean",  # clean, hijacked, unreachable
        "nxdomain_details": None,
        "tampering_detected": False,
        "tampering_status": "clean",  # clean, tampered, unreachable
        "tampering_details": [],
        "security_score": "SECURE",   # SECURE, WARNING, LEAK_RISK, UNREACHABLE, COMPROMISED
        "warnings": [],
    }

    target_nameservers = [ip for ip in (configured_dns or []) if ip] or [ip for ip in (ipv6_dns or []) if ip]

    # 1. Test standard resolution responsiveness
    try:
        res = dns.resolver.Resolver(configure=False)
        if target_nameservers:
            res.nameservers = target_nameservers
        else:
            res = dns.resolver.Resolver(configure=True)
        res.timeout = 2.0
        res.lifetime = 2.0

        ans = res.resolve("cloudflare.com", "A")
        if ans:
            report["resolver_responsive"] = True
    except Exception as e:
        report["warnings"].append(f"Resolver failed standard query: {e}")

    # 2. Egress Resolver IP Identification (True DNS Leak Detection)
    # Egress query services: whoami.akamai.net (A) and o-o.myaddr.l.google.com (TXT)
    def query_egress(resolver_instance: dns.resolver.Resolver) -> Optional[str]:
        # Try Akamai first
        try:
            ans_ak = resolver_instance.resolve("whoami.akamai.net", "A")
            for r in ans_ak:
                val = str(r).strip()
                if is_valid_ipv4(val):
                    return val
        except Exception:
            pass

        # Try Google TXT fallback
        try:
            ans_g = resolver_instance.resolve("o-o.myaddr.l.google.com", "TXT")
            ip = _extract_ip_from_txt_or_a(ans_g)
            if ip:
                return ip
        except Exception:
            pass
        return None

    try:
        sys_res = dns.resolver.Resolver(configure=True)
        sys_res.timeout = 2.0
        sys_res.lifetime = 2.0
        report["system_resolver_egress"] = query_egress(sys_res)
    except Exception:
        pass

    if target_nameservers:
        try:
            cfg_res = dns.resolver.Resolver(configure=False)
            cfg_res.nameservers = target_nameservers
            cfg_res.timeout = 2.0
            cfg_res.lifetime = 2.0
            report["configured_resolver_egress"] = query_egress(cfg_res)
        except Exception:
            pass

    # Compare egress resolvers if both resolved
    sys_egress = report["system_resolver_egress"]
    cfg_egress = report["configured_resolver_egress"]
    if sys_egress and cfg_egress and target_nameservers:
        # Check /24 subnet match
        sys_prefix = ".".join(sys_egress.split(".")[:3])
        cfg_prefix = ".".join(cfg_egress.split(".")[:3])
        if sys_prefix != cfg_prefix:
            report["leak_detected"] = True
            report["warnings"].append(
                f"OS resolver egress ({sys_egress}) differs from configured DNS egress ({cfg_egress}) "
                "— possible IPv6 leak, VPN override, or browser/system stub override."
            )

    # 3. IPv6 Leak Check (only warn if IPv6 DNS does not match the configured IPv4 provider)
    if configured_dns and ipv6_dns:
        v4_match = match_dns_provider_details(configured_dns)
        v6_match = match_dns_provider_details([], ipv6_ips=ipv6_dns)
        same_provider = bool(v4_match and v6_match and v4_match["name"] == v6_match["name"])
        if not same_provider:
            report["ipv6_leak_risk"] = True
            report["warnings"].append(
                f"IPv6 DNS servers active ({', '.join(ipv6_dns)}) differ from configured IPv4 DNS "
                "— queries may bypass IPv4 DNS via IPv6."
            )

    # 4. NXDOMAIN Hijack Test
    bogus_domain = generate_random_subdomain()
    try:
        res_nx = dns.resolver.Resolver(configure=False)
        if target_nameservers:
            res_nx.nameservers = target_nameservers
        else:
            res_nx = dns.resolver.Resolver(configure=True)
        res_nx.timeout = 2.0
        res_nx.lifetime = 2.0

        ans_bogus = res_nx.resolve(bogus_domain, "A")
        # If it resolved to an IP, NXDOMAIN hijacking is occurring!
        if ans_bogus:
            hijacked_ips = [str(r) for r in ans_bogus]
            report["nxdomain_hijacked"] = True
            report["nxdomain_status"] = "hijacked"
            report["nxdomain_details"] = hijacked_ips
            report["warnings"].append(
                f"ISP or middlebox intercepts NXDOMAIN queries and injects: {', '.join(hijacked_ips)}"
            )
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        # Correct, secure behavior
        report["nxdomain_hijacked"] = False
        report["nxdomain_status"] = "clean"
    except (dns.resolver.Timeout, dns.resolver.LifetimeTimeout):
        # Timeout is unreachable, NOT clean!
        report["nxdomain_hijacked"] = False
        report["nxdomain_status"] = "unreachable"
        report["warnings"].append("NXDOMAIN test timed out.")
    except Exception as e:
        report["nxdomain_hijacked"] = False
        report["nxdomain_status"] = "unreachable"
        report["warnings"].append(f"NXDOMAIN test network error: {e}")

    # 5. Known Domain Integrity & Tampering Check
    known_checks = [
        {"domain": "one.one.one.one", "expected": ["1.1.1.1", "1.0.0.1"]},
        {"domain": "dns.google", "expected": ["8.8.8.8", "8.8.4.4"]},
    ]

    any_reachable = False

    for check in known_checks:
        try:
            res_tamper = dns.resolver.Resolver(configure=False)
            if target_nameservers:
                res_tamper.nameservers = target_nameservers
            else:
                res_tamper = dns.resolver.Resolver(configure=True)
            res_tamper.timeout = 2.0
            res_tamper.lifetime = 2.0

            ans_t = res_tamper.resolve(check["domain"], "A")
            any_reachable = True
            resolved = [str(r) for r in ans_t]
            matched = any(ip in check["expected"] for ip in resolved)
            if not matched:
                report["tampering_detected"] = True
                report["tampering_details"].append({
                    "domain": check["domain"],
                    "expected": check["expected"],
                    "got": resolved,
                })
                report["warnings"].append(
                    f"Tampering detected on {check['domain']}: got {resolved} instead of {check['expected']}"
                )
        except (dns.resolver.Timeout, dns.resolver.LifetimeTimeout):
            pass
        except Exception:
            pass

    if report["tampering_detected"]:
        report["tampering_status"] = "tampered"
    elif any_reachable:
        report["tampering_status"] = "clean"
    else:
        report["tampering_status"] = "unreachable"

    # Security score logic (Strict hierarchy)
    if not report["resolver_responsive"]:
        report["security_score"] = "UNREACHABLE"
    elif report["tampering_detected"]:
        report["security_score"] = "COMPROMISED"
    elif report["leak_detected"] or report["ipv6_leak_risk"]:
        report["security_score"] = "LEAK_RISK"
    elif report["nxdomain_hijacked"]:
        report["security_score"] = "WARNING"
    else:
        report["security_score"] = "SECURE"

    return report
