"""Tests for test_t5_demo.py."""

from test_t5_demo import parse_host_port, build_url


def test_parse_host_port():
    assert parse_host_port("localhost:8080") == ("localhost", 8080)
    assert parse_host_port("127.0.0.1:443") == ("127.0.0.1", 443)


def test_build_url():
    assert build_url("localhost", 8080) == "http://localhost:8080/"


def test_roundtrip():
    address = "api.example.com:3000"
    host, port = parse_host_port(address)
    assert build_url(host, port) == "http://api.example.com:3000/"