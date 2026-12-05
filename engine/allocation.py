"""Deterministic bipartite matching for exclusive GPIO assignments."""


def assign_pins(options, locked):
    assignments = dict(locked)
    reserved = set(locked.values())
    owners = {}

    def insert(signal, visited):
        pins = [
            pin for pin in options[signal] if pin not in reserved and pin not in visited
        ]
        for pin in pins:
            if pin not in owners:
                owners[pin] = signal
                return True
        for pin in pins:
            if pin in visited:
                continue
            visited.add(pin)
            if insert(owners[pin], visited):
                owners[pin] = signal
                return True
        return False

    for signal in sorted(options, key=lambda key: len(options[key])):
        insert(signal, set())
    assignments.update({signal: pin for pin, signal in owners.items()})
    return assignments
