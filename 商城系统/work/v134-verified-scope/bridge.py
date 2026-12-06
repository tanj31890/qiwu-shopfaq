"""Continue one verified catalogue field into a reference-only question."""
from contextvars import ContextVar
from hashlib import sha256
import json
from pathlib import Path
import re
from threading import Lock


BARE_VALUE = re.compile(r"(?:数值)?(?:是多少|多少)[？?]?")
ACTIVE = ContextVar("scope_trace", default=None)


def install(events):
    from catalogue_candidate_plan import SECRET
    from catalogue_adjudication import physical, PRIVATE_SOURCE
    from catalogue_native_grounding import indexed_hits, raw_scope
    from catalogue_condition_options import ConditionOptions, NONACTIVE, PENDING, WITHDRAW
    from catalogue_native_request import NativeArchiveRequest
    from public_scope_shadow import ORDER_REFERENCE, PRIVATE
    lock = Lock()
    read = ConditionOptions.read
    answer = NativeArchiveRequest.answer
    note = NativeArchiveRequest.note

    def observe(event, **meta):
        state = ACTIVE.get()
        if state:
            with lock, events.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(dict(**state, event=event, **meta)) + "\n")

    def traced_answer(reader, sku, turns, layout, index):
        fingerprint = sha256(json.dumps(turns, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        token = ACTIVE.set(dict(turns_hash=fingerprint, sku=sku, index=index))
        try:
            return answer(reader, sku, turns, layout, index)
        finally:
            ACTIVE.reset(token)

    def traced_note(reader, stage):
        observe(stage)
        return note(reader, stage)

    def continue_field(options, sku, turns, layout, index):
        inquiry, frame = read(options, sku, turns, layout, index)
        if inquiry or frame:
            observe("clarification" if inquiry else "original_frame")
            return inquiry, frame
        native = options.native
        cell = layout[index]
        records = native.by_product[sku]
        ask = turns[-1][slice(*cell.target)]
        # Probe the existing closed verifier as-is, including for abstentions.
        # The observation contains only the first stopping reason and type counts.
        validation, reason = raw_scope(native.judge.catalogue, sku, turns, layout, index,
                                       None, native.lexemes, records)
        roles = options.requested(sku, ask, options.query(sku, ask))
        observe("no_frame", raw_check=reason, local_subject_measure_count=len(roles))
        if (not validation or len(layout) != 1 or len(turns) < 2 or not BARE_VALUE.fullmatch(turns[-1])
                or roles or any(physical(t) or PRIVATE_SOURCE.search(t) or any(
                    p.search(t) for p in (SECRET, PRIVATE, ORDER_REFERENCE, NONACTIVE, PENDING, WITHDRAW))
                    for t in turns)
                or any("?" in t or "？" in t for t in turns[:-1])):
            return None, None
        # Only exact published field labels qualify, one SKU/one field across all earlier
        # turns. Raw text in another turn cannot silently replace a different field.
        references = {ref for ref, record in records.items() for t in turns[:-1]
                      for title in [record["label"], *record.get("field_aliases", ())]
                      if any(indexed_hits(t, title))}
        if len(references) != 1:
            return None, None
        ref, = references
        record = options.by_sku[sku][ref]
        target = (record["subject"], record["measure"])
        history_roles = set().union(*(options.requested(sku, t, options.query(sku, t)) for t in turns[:-1]))
        if history_roles != {target}:
            return None, None
        hits, _, _ = validation
        docs = {e["value"] for e, *_ in hits if e["role"] == "document"}
        if len(docs) > 1:
            return None, None
        atoms = sorted({(e["key"], e["value"], t, a, b) for e,t,a,b in hits if e["role"] == "axis"}, key=str)
        # This is a proposal. NativeArchiveRequest.answer subsequently performs raw_scope
        # again, attests open conditions, checks unique ArchiveGate results and rereads evidence.
        observe("verified_history_field_proposal")
        return None, dict(subject=target[0], measure=target[1], document=next(iter(docs), "any"),
                          reading="nominal", axes={}, open_conditions=atoms,
                          review_state=dict(buyer_uncertain=False, legacy_unsupported=False, unclassified=False))

    ConditionOptions.read = continue_field
    NativeArchiveRequest.answer = traced_answer
    NativeArchiveRequest.note = traced_note
