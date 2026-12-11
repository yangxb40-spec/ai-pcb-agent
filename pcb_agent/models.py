"""Versioned circuit intermediate representation (IR)."""
from dataclasses import dataclass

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
        if data.get("schema_version") != 1:
            raise ValueError("Unsupported schema_version; expected 1")
        return cls(
            name=data["name"],
            components=tuple(Component(
                ref=c["ref"], value=c["value"], pins=tuple(c["pins"]),
                footprint=c.get("footprint", "")
            ) for c in data["components"]),
            nets=tuple(Net(
                name=n["name"],
                endpoints=tuple(Endpoint(**e) for e in n["endpoints"])
            ) for n in data["nets"]),
        )
