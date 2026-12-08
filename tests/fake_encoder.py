"""Offline deterministic encoder with intentionally tied synthetic vectors."""


class FixtureEncoder:
    revision = "fixture-v1"
    key = "fixture-cosine"

    def encode(self, strings):
        vectors = []
        for value in strings:
            value = value.lower()
            head = (
                (0.8, 0.6)
                if value.startswith("river")
                else (1, 0)
                if "coastal" in value
                else (-1, 0)
            )
            vectors.append([*head, *([0] * 382)])
        return vectors
