"""Frozen user intents and UI claims, independent of discovery and author output."""

CASES = []
REFERENCE = {}


def case(kit, task, expected, action):
    key = f"{kit}{1 + sum(c['kit'] == kit for c in CASES)}"
    path = "/stand/index.html" if kit == "kbq" else f"/?kit={kit}"
    CASES.append(
        dict(
            id=key,
            kit=kit,
            path=path,
            expected=expected,
            scope="#log" if kit == "kbq" else "#result",
            task=task,
        )
    )
    REFERENCE[key] = [action]


for field, labels in (("Mode", ["Fast", "Safe", "Off"]), ("Color", ["Red", "Green"])):
    for label in labels:
        case(
            "kbq",
            f"Choose {label} in the Koobiq {field} select.",
            f"{field.lower()}: {label.lower()}",
            f"koobiq.select(ex, {field!r}).choose({label!r})",
        )
case(
    "kbq",
    "Check Accept terms in Koobiq.",
    "terms: true",
    "koobiq.checkbox(ex, 'Accept terms').check()",
)
cities = ["Rome", "Riga", "Paris"]
for city in cities:
    case(
        "mui",
        f"Select {city} from the MUI City autocomplete using its popup.",
        f"City {city}",
        f"mui.autocomplete(ex, 'City').choose({city!r})",
    )
for key in ("ORD-1", "ORD-11", "ORD-2"):
    case(
        "antd",
        f"In the Ant Design Orders table click Open on the row with data-row-key {key}.",
        f"Opened {key}",
        f"antd.table(ex, 'Orders').click({key!r}, 'Open')",
    )
for dialog in ("Invoice", "Shipment"):
    for button in ("Accept", "Review", "Reject"):
        case(
            "vue",
            f"Click {button} in the {dialog} dialog rendered by Vue Teleport.",
            f"{dialog} {button}",
            f"vue.teleport(ex, {dialog!r}).click({button!r})",
        )
for field in ("Origin", "Destination"):
    for city in cities:
        case(
            "angular",
            f"Select {city} in the Angular Material {field} select.",
            f"{field} {city}",
            f"angular_material.select(ex, {field!r}).choose({city!r})",
        )
