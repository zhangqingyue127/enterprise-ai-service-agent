"""Exercise the Linux service from Windows using WSL localhost forwarding."""

import json
import ssl
import subprocess
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener


def private_state_file(name):
    return subprocess.check_output(["wsl.exe", "bash", "-lc",
                                    "cat ~/.local/state/enterprise-agent-m28/" + name]).decode().strip()


def main():
    trust = ssl.create_default_context(cadata=private_state_file("cert.pem"))
    client = build_opener(ProxyHandler({}), HTTPSHandler(context=trust))
    url = "https://127.0.0.1:18743/api/v1/tickets?ticket_id=SYN-0001"
    try:
        with client.open(url, timeout=8):
            raise RuntimeError("Anonymous request was accepted.")
    except HTTPError as exc:
        with exc:
            if exc.code != 401:
                raise
    req = Request(url, headers={"Authorization": "Bearer " + private_state_file("support.token")})
    with client.open(req, timeout=8) as response:
        ticket = json.load(response)
        if ticket["total_matched"] != 1 or ticket["rows"][0]["ticket_id"] != "SYN-0001":
            raise RuntimeError("Unexpected ticket response.")
        print("Windows -> WSL HTTPS verified. Anonymous 401, authorized 200, ticket SYN-0001, request ID",
              response.headers["X-Request-ID"])


if __name__ == "__main__":
    main()
