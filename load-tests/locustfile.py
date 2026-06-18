"""Locust scenarios for LatticeURL benchmark comparisons.

Run one user class at a time, for example:

    .venv/Scripts/python.exe -m locust -f load-tests/locustfile.py --headless \
        -u 50 -r 10 -t 60s --host http://localhost:8081 CreateUser \
        --csv load-tests/results/one-create --html load-tests/results/one-create.html

Available user classes: CreateUser, WarmRedirectUser, MissRedirectUser, RedirectUser, MixedUser, RateLimitUser.
"""

import os
import random
import uuid
from locust import HttpUser, task, between

BENCH_CODES_FILE = os.path.join(os.path.dirname(__file__), "bench-codes.txt")
try:
    with open(BENCH_CODES_FILE) as f:
        BENCH_CODES = [line.strip() for line in f if line.strip()]
except FileNotFoundError:
    BENCH_CODES = []

HOT_CODE = "bench-0"
COLD_CODES = BENCH_CODES[1:6] if len(BENCH_CODES) > 5 else BENCH_CODES[1:]


class BaseUser(HttpUser):
    abstract = True
    host = os.environ.get("LOCUST_HOST", "http://localhost:8081")
    wait_time = between(0.1, 1.0)

    def on_start(self):
        self.client.cookies.set("lattice_session", "7RbseX0A6ehLOvSnhH3rgZ2OJ3z_4ok8K6H3mjTRloc", domain="localhost", path="/")


class CreateUser(BaseUser):
    @task
    def create_short_url(self):
        self.client.post(
            "/api/v1/urls",
            json={
                "original_url": "https://example.com/locust-" + uuid.uuid4().hex,
                "custom_alias": "locust-" + uuid.uuid4().hex[:12],
            },
            headers={
                "Cookie": "lattice_session=7RbseX0A6ehLOvSnhH3rgZ2OJ3z_4ok8K6H3mjTRloc",
                "X-Forwarded-For": "locust-user-" + uuid.uuid4().hex[:12],
            },
        )


class WarmRedirectUser(BaseUser):
    @task
    def warm_redirect(self):
        self.client.get("/" + HOT_CODE, allow_redirects=False)


class MissRedirectUser(BaseUser):
    @task
    def miss_redirect(self):
        code = random.choice(BENCH_CODES)
        raw = (
            b"*2\r\n$3\r\nDEL\r\n$"
            + str(len(code)).encode()
            + b"\r\n"
            + code.encode()
            + b"\r\n"
        )
        try:
            with socket_create_connection(("127.0.0.1", 6380), timeout=2) as sock:
                sock.sendall(raw)
                sock.recv(1024)
        except OSError:
            pass
        self.client.get("/" + code, allow_redirects=False)


class RedirectUser(BaseUser):
    @task
    def redirect(self):
        code = random.choice([HOT_CODE] + COLD_CODES)
        self.client.get("/" + code, allow_redirects=False)


class MixedUser(BaseUser):
    @task
    def mixed(self):
        if random.random() < 0.05:
            self.client.post(
                "/api/v1/urls",
                json={
                    "original_url": "https://example.com/mixed-" + uuid.uuid4().hex,
                    "custom_alias": "mixed-" + uuid.uuid4().hex[:12],
                },
                headers={
                    "Cookie": "lattice_session=7RbseX0A6ehLOvSnhH3rgZ2OJ3z_4ok8K6H3mjTRloc",
                    "X-Forwarded-For": "locust-user-" + uuid.uuid4().hex[:12],
                },
            )
        else:
            code = random.choice([HOT_CODE] + COLD_CODES)
            self.client.get("/" + code, allow_redirects=False)


class RateLimitUser(BaseUser):
    @task
    def exhaust_bucket(self):
        self.client.post(
            "/api/v1/urls",
                json={
                    "original_url": "https://example.com/rate-" + uuid.uuid4().hex,
                    "custom_alias": "rate-" + uuid.uuid4().hex[:12],
                },
                headers={"Cookie": "lattice_session=7RbseX0A6ehLOvSnhH3rgZ2OJ3z_4ok8K6H3mjTRloc"},
            )


import socket
from contextlib import closing

def socket_create_connection(address, timeout=None):
    sock = socket.create_connection(address, timeout=timeout)
    return sock
