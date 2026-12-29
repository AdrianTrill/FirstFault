"""What happens in the made-up shop: someone mistypes the port of the bank's address.

Before that, two other things happen that could look like the cause, but aren't.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

PROBLEM = "Customers can't pay"
NAMESPACE = "shop"
NODE = "node-1"

START = datetime(2026, 12, 29, 10, 0)
END = START + timedelta(minutes=50)
# Search runs out of memory, restarts, and is fine again.
OUT_OF_MEMORY = START + timedelta(minutes=12, seconds=20)
RECOVERED = OUT_OF_MEMORY + timedelta(seconds=30)
BANNER_EDITED = START + timedelta(minutes=34, seconds=52)
ADDRESS_EDITED = START + timedelta(minutes=35, seconds=41)
# The pod with the wrong address needs a moment to take over.
BROKEN = ADDRESS_EDITED + timedelta(seconds=23)

BANK, WRONG_BANK = "http://bank:8080", "http://bank:8081"
BANNER, NEW_BANNER = "Free delivery until Friday", "Free delivery until Sunday"


@dataclass(frozen=True)
class Service:
    pod: str
    cores: float
    megabytes: int
    environment: Mapping[str, str] = field(default_factory=dict)


SERVICES = {
    "web": Service(
        "web-6c9f7d5b84-x4k2p",
        cores=0.14,
        megabytes=180,
        environment={
            "CHECKOUT_URL": "http://checkout:8080",
            "CART_URL": "http://cart:8080",
            "SEARCH_URL": "http://search:8080",
        },
    ),
    "checkout": Service(
        "checkout-85d7b6c49f-q9wzn",
        cores=0.05,
        megabytes=95,
        environment={"PAYMENT_URL": "http://payment:8080", "CART_URL": "http://cart:8080"},
    ),
    "payment": Service(
        "payment-7d9c8f6b54-k2xqz", cores=0.04, megabytes=80, environment={"BANK_URL": BANK}
    ),
    "bank": Service("bank-79f5c8d6b7-v5rjt", cores=0.03, megabytes=70),
    "cart": Service("cart-5b8d9f7c46-m7hbs", cores=0.03, megabytes=60),
    "search": Service("search-68c7d9b5f4-z8gnl", cores=0.06, megabytes=110),
}
NEW_PAYMENT_POD = "payment-5f7b9d4c68-tn8wv"
MEMORY_LIMIT = 256


def pod_at(service: str, time: datetime) -> str:
    return NEW_PAYMENT_POD if service == "payment" and time >= BROKEN else SERVICES[service].pod
