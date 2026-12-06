"""Reuse field orderings and explicit relevance decisions from the loaded v169 ranker."""

from collections import OrderedDict
from hashlib import sha256
import json
import os
from threading import Event, Lock

import field_suggestions


class FieldRankingCache:
    def __init__(self, model, capacity=128):
        self.model = model
        self.capacity = capacity
        self.entries = OrderedDict()
        self.pending = {}
        self.generation = None
        self.lock = Lock()

    def status(self):
        state = self.model.status()
        return {**state, "ready": bool(state["enabled"] and self.model._ranker is not None and not self.model._preparing)}

    def prepare(self):
        return self.model.prepare()

    def _loaded_model(self):
        state = self.model.status()
        # The pinned runtime exposes its enabled state publicly. The installed
        # scorer is the identity of the actual weights used by this process.
        scorer = self.model._ranker
        if not state["enabled"] or self.model._preparing or scorer is None:
            return None
        return (scorer, state["model"], os.getenv(self.model.BASE_ENV),
                os.getenv(self.model.MANIFEST_ENV), os.getenv(self.model.PIN_ENV))

    def _inputs(self, catalogue, body, history, acceptance, verify_relevance, scoped_field):
        if (not isinstance(catalogue, (tuple, list)) or not isinstance(history, (tuple, list))
                or not isinstance(body, dict) or set(body) != {"product", "condition", "question"}
                or not all(isinstance(v, str) for v in body.values())):
            return None
        rows = [row for row in catalogue if row["status"] == "active" and row["product"] == body["product"]
                and row["condition"] == body["condition"]]
        fields = sorted({name for row in rows for name in row["fields"]})
        if not 2 <= len(fields) <= 12 or any(not row.get("id") for row in rows):
            return None
        roles = dict(self.model.ROLES)
        for row in rows:
            roles.update(row.get("roles", {}))
        if not all(field in roles for field in fields):
            return None
        query, candidates = self.model.model_inputs(fields, body["condition"], body["question"].strip(),
                                                   history=history, roles=roles)
        # Only keep a digest. Some catalogue role descriptions contain evidence
        # text, and the user's raw question or history need not remain in memory.
        fingerprint = ([(row["id"], row.get("source")) for row in rows], body["product"], body["condition"],
                       body["question"], history, fields, query, candidates, acceptance, verify_relevance, scoped_field)
        digest = sha256(json.dumps(fingerprint, ensure_ascii=False, separators=(",", ":")).encode()).digest()
        return digest, fields

    def _synchronize(self):
        generation = self._loaded_model()
        if generation != self.generation:
            self.entries.clear()
            self.generation = generation
        return generation

    def _remember(self, result, inputs, generation):
        if inputs is None or generation is None:
            return
        ranked = result.get("mode") == "model" and set(result) == {"mode", "fields"}
        unresolved = (result.get("mode") == "directory" and result.get("field_scope_unresolved") is True
                      and set(result) == {"mode", "fields", "field_scope_unresolved"})
        related = result.get("related_field")
        tentative = (result.get("mode") == "directory" and isinstance(related, str)
                     and set(result) == {"mode", "fields", "related_field"})
        if not (ranked or unresolved or tentative):
            return
        key, expected = inputs
        fields = result["fields"]
        if (not isinstance(fields, list) or not all(isinstance(name, str) for name in fields)
                or sorted(fields) != expected or tentative and related not in fields):
            return
        with self.lock:
            if self._synchronize() == generation:
                self.entries[key] = (unresolved, related, tuple(fields))
                if len(self.entries) > self.capacity:
                    self.entries.popitem(last=False)

    def suggest(self, catalogue, body, *, history=(), acceptance=None, verify_relevance=False, scoped_field=None):
        def evaluate():
            options = {"verify_relevance": True} if verify_relevance else {}
            if scoped_field is not None:
                options["scoped_field"] = scoped_field
            return self.model.suggest(catalogue, body, history=history, acceptance=acceptance, **options)

        with self.lock:
            generation = self._synchronize()
        if generation is None:
            # For lazy initialization the first actual inference can load the
            # scorer. Only then is there an initialized model to associate with it.
            result = evaluate()
            if result.get("mode") == "model" or result.get("field_scope_unresolved") is True or result.get("related_field"):
                inputs = self._inputs(catalogue, body, history, acceptance, verify_relevance, scoped_field)
                self._remember(result, inputs, self._loaded_model())
            return result
        inputs = self._inputs(catalogue, body, history, acceptance, verify_relevance, scoped_field)
        if inputs is None:
            return evaluate()
        key, _ = inputs
        flight = (generation, key)
        owns_flight = False
        while True:
            with self.lock:
                if self._synchronize() != generation:
                    break
                if key in self.entries:
                    self.entries.move_to_end(key)
                    unresolved, related, fields = self.entries[key]
                    if unresolved:
                        return {"mode": "directory", "fields": list(fields), "field_scope_unresolved": True}
                    if related:
                        return {"mode": "directory", "fields": list(fields), "related_field": related}
                    return {"mode": "model", "fields": list(fields)}
                waiting = self.pending.get(flight)
                if waiting is None:
                    self.pending[flight] = Event()
                    owns_flight = True
                    break
            waiting.wait()
        if not owns_flight:
            return evaluate()
        try:
            result = evaluate()
            self._remember(result, inputs, generation)
            return result
        finally:
            with self.lock:
                self.pending.pop(flight).set()


shared_model = FieldRankingCache(field_suggestions)
