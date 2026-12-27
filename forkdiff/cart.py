"""Deterministic guest-cart HTTP service, versions v1 (correct) and v2 (seeded bug).

Determinism rules: fixed catalogue, integer cents, sequential IDs, sorted items,
no timestamps / random values / version string in traced responses. The same
trace replayed on a fresh instance must produce byte-identical canonical JSON.

Seeded bug (v2 only): SAVE10 discount is computed at 20% instead of 10%
(double-applied). It touches only discount_cents / total_cents, which is the
isolation marker the comparator checks.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CATALOG = {"gadget": 2500, "widget": 1000}  # sku -> price_cents


class CartService:
    def __init__(self, version="v1"):
        if version not in ("v1", "v2"):
            raise ValueError(f"unknown version {version!r}, expected v1 or v2")
        self.version = version
        self.reset()

    def reset(self):
        self.guests = {}
        self._guest_seq = 0
        self._order_seq = 0

    def _cart_view(self, guest):
        items = [
            {"sku": sku, "qty": qty, "unit_price_cents": CATALOG[sku],
             "line_total_cents": CATALOG[sku] * qty}
            for sku, qty in sorted(guest["items"].items())
        ]
        subtotal = sum(i["line_total_cents"] for i in items)
        discount = 0
        if guest["coupon"] == "SAVE10":
            rate = 20 if self.version == "v2" else 10  # v2: SEEDED BUG, double discount
            discount = subtotal * rate // 100
        return {"items": items, "coupon": guest["coupon"],
                "subtotal_cents": subtotal, "discount_cents": discount,
                "total_cents": subtotal - discount}

    def handle(self, method, path, body=None):
        """Pure request handler -> (status, dict). Testable without sockets."""
        body = body or {}
        route = path.split("?")[0]
        if method == "POST" and route == "/reset":
            self.reset()
            return 200, {"reset": True}
        if method == "GET" and route == "/healthz":
            return 200, {"ok": True, "warmed": getattr(self, "warmed", False)}
        if method == "POST" and route == "/__warm":
            # Warm in-memory state before the Virtax Point is captured; every
            # branch forked from that Point must report warmed=true.
            self.warmed = True
            self.warm_marker = body.get("marker", "forkdiff-warm")
            return 200, {"warmed": True, "marker": self.warm_marker}
        if method == "POST" and route == "/__version":
            # Test-only control: both handler variants ship in the snapshot;
            # a branch selects its variant after forking, state preserved.
            if body.get("version") not in ("v1", "v2"):
                return 400, {"error": "unknown_version"}
            self.version = body["version"]
            return 200, {"version": self.version,
                         "warmed": getattr(self, "warmed", False)}
        if method == "POST" and route == "/guest":
            self._guest_seq += 1
            gid = f"guest-{self._guest_seq:04d}"
            self.guests[gid] = {"items": {}, "coupon": None}
            return 201, {"guest_id": gid, "cart": self._cart_view(self.guests[gid])}
        guest = self.guests.get(body.get("guest_id") or _query(path, "guest_id"))
        if route in ("/cart", "/cart/items", "/cart/coupon", "/checkout"):
            if guest is None:
                return 404, {"error": "unknown_guest"}
            gid = body.get("guest_id") or _query(path, "guest_id")
            if method == "GET" and route == "/cart":
                return 200, {"guest_id": gid, "cart": self._cart_view(guest)}
            if method == "POST" and route == "/cart/items":
                sku, qty = body.get("sku"), body.get("qty")
                if sku not in CATALOG or not isinstance(qty, int) or qty <= 0:
                    return 400, {"error": "invalid_item"}
                guest["items"][sku] = guest["items"].get(sku, 0) + qty
                return 200, {"guest_id": gid, "cart": self._cart_view(guest)}
            if method == "POST" and route == "/cart/coupon":
                if body.get("code") != "SAVE10":
                    return 400, {"error": "unknown_coupon"}
                guest["coupon"] = "SAVE10"  # idempotent: re-applying changes nothing
                return 200, {"guest_id": gid, "cart": self._cart_view(guest)}
            if method == "POST" and route == "/checkout":
                view = self._cart_view(guest)
                if not view["items"]:
                    return 400, {"error": "empty_cart"}
                self._order_seq += 1
                return 201, {"order_id": f"order-{self._order_seq:04d}",
                             "guest_id": gid, "status": "confirmed", "cart": view}
        return 404, {"error": "unknown_route"}


def _query(path, key):
    if "?" not in path:
        return None
    for pair in path.split("?", 1)[1].split("&"):
        if pair.startswith(key + "="):
            return pair[len(key) + 1:]
    return None


def make_server(version="v1", host="127.0.0.1", port=0):
    service = CartService(version)

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, method):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            try:
                body = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                body = {}
            status, payload = service.handle(method, self.path, body)
            data = json.dumps(payload, sort_keys=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._reply("GET")

        def do_POST(self):
            self._reply("POST")

        def log_message(self, *args):  # keep test/demo output clean
            pass

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    import os
    version = os.environ.get("CART_VERSION", "v1")
    port = int(os.environ.get("PORT", "8080"))
    print(f"cart {version} on 0.0.0.0:{port}", flush=True)
    make_server(version, host="0.0.0.0", port=port).serve_forever()
