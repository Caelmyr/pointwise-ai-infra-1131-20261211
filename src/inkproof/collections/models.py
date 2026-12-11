"""Contract for a case and the named zones in its review station."""

from dataclasses import dataclass

from ..wire import count, ensure, fields, tag, text


LIMIT_POINTS = 320


@dataclass(frozen=True)
class Zone:
    key: str
    shelf: str
    target: int

    @classmethod
    def parse(cls, value):
        fields(value, ('key', 'shelf', 'target'))
        return cls(
            tag(value['key'], 'zone key'),
            tag(value['shelf'], 'shelf'),
            count(value['target'], 'target', 1, 120),
        )

    def public(self):
        return {'key': self.key, 'shelf': self.shelf, 'target': self.target}


@dataclass(frozen=True)
class Registration:
    case: str
    title: str
    station: str
    zones: tuple[Zone, ...]

    @classmethod
    def parse(cls, value):
        fields(value, ('case', 'title', 'station', 'zones'))
        case = tag(value['case'], 'case')
        title = text(value['title'], 'title', 100)
        station = tag(value['station'], 'station')
        raw = value['zones']
        ensure(isinstance(raw, list) and 1 <= len(raw) <= 12, 'case must declare 1..12 zones')
        zones = tuple(sorted((Zone.parse(zone) for zone in raw), key=lambda zone: zone.key))
        ensure(len({zone.key for zone in zones}) == len(zones), 'duplicate zone key')
        ensure(sum(zone.target for zone in zones) <= LIMIT_POINTS, 'case exceeds the sample budget')
        return cls(case, title, station, zones)

    def public(self):
        return {'case': self.case, 'title': self.title, 'station': self.station,
                'zones': [zone.public() for zone in self.zones]}


def zone_table(config):
    return {zone['key']: zone for zone in config['zones']}


def select_zone(state, key):
    zones = zone_table(state['configuration'])
    ensure(key in zones, 'zone has not been declared', 404)
    return zones[key]
