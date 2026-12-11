"""Versioned circuit intermediate representation (IR), schema v1."""
from dataclasses import dataclass

def _object(value: object, required: set[str], optional: set[str], where: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{where} must be an object")
    if required - value.keys() or value.keys() - required - optional:
        raise ValueError(f"{where} has missing or unexpected fields")
    return value

def _array(value: object, where: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{where} must be an array")
    return value

def _string(value: object, where: str, *, identifier: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{where} must be a string")
    if identifier and value != value.strip():
        raise ValueError(f"{where} has surrounding whitespace")
    return value

@dataclass(frozen=True)
class Component:
    ref: str
    value: str
    pins: tuple[str, ...]
    footprint: str = ""

@dataclass(frozen=True)
class Endpoint:
    ref: str
    pin: str

@dataclass(frozen=True)
class Net:
    name: str
    endpoints: tuple[Endpoint, ...]

@dataclass(frozen=True)
class Circuit:
    name: str
    components: tuple[Component, ...]
    nets: tuple[Net, ...]

    @classmethod
    def from_dict(cls, data: dict) -> "Circuit":
        data = _object(data, {"schema_version", "name", "components", "nets"}, set(), "Circuit")
        version = data["schema_version"]
        if type(version) is not int or version != 1:
            raise ValueError("Unsupported schema_version; expected integer 1")
        components = []
        for c in _array(data["components"], "components"):
            c = _object(c, {"ref", "value", "pins"}, {"footprint"}, "Component")
            components.append(Component(
                ref=_string(c["ref"], "Component.ref", identifier=True),
                value=_string(c["value"], "Component.value"),
                pins=tuple(_string(p, "Pin", identifier=True) for p in _array(c["pins"], "pins")),
                footprint=_string(c.get("footprint", ""), "Component.footprint"),
            ))
        nets = []
        for n in _array(data["nets"], "nets"):
            n = _object(n, {"name", "endpoints"}, set(), "Net")
            endpoints = []
            for e in _array(n["endpoints"], "endpoints"):
                e = _object(e, {"ref", "pin"}, set(), "Endpoint")
                endpoints.append(Endpoint(
                    ref=_string(e["ref"], "Endpoint.ref", identifier=True),
                    pin=_string(e["pin"], "Endpoint.pin", identifier=True),
                ))
            nets.append(Net(_string(n["name"], "Net.name", identifier=True), tuple(endpoints)))
        return cls(_string(data["name"], "Circuit.name"), tuple(components), tuple(nets))

    def to_dict(self) -> dict:
        """Return a JSON-compatible v1 representation without losing fields."""
        return {
            "schema_version": 1,
            "name": self.name,
            "components": [
                {"ref": c.ref, "value": c.value, "pins": list(c.pins), "footprint": c.footprint}
                for c in self.components
            ],
            "nets": [
                {"name": n.name, "endpoints": [{"ref": e.ref, "pin": e.pin} for e in n.endpoints]}
                for n in self.nets
            ],
        }
