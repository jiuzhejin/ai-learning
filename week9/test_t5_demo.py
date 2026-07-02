"""Week 9 T5 demo: a small utility with a deliberate bug for test-failure-repair observation."""

def parse_host_port(address: str) -> tuple[str, int]:
    """Parse 'host:port' into (host, port)."""
    host, port_str = address.rsplit(":", 1)
    return host, int(port_str)


def build_url(host: str, port: int) -> str:
    return f"http://{host}:{port}/"