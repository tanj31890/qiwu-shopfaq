"""Install a nominations-only hook in an isolated ShopFAQ process."""
from functools import wraps

from retrieval import CandidateIndex, installed_records


def install(site, observe=lambda data: None):
    from catalogue_adjudication import PublicAdjudicator, PRIVATE_SOURCE, physical
    from catalogue_candidate_plan import SECRET
    from public_scope_shadow import ORDER_REFERENCE, PRIVATE

    index = CandidateIndex(installed_records(site))
    previous = PublicAdjudicator.prove

    @wraps(previous)
    def prove(judge, sku, focus, context, scope_unknown, **kwargs):
        if sku and not scope_unknown and not physical(focus) and not PRIVATE_SOURCE.search(focus):
            # Input is the backend-owned target and its explicit context. An HTTP user
            # cannot inject a confirmed product, override the verifier, or receive a BM25 score.
            turns = [*(kwargs.get("frame_history") or ()), *context, kwargs.get("original") or focus]
            if all(isinstance(t, str) and t.strip() for t in turns) and not any(
                pattern.search(t) for t in turns for pattern in (SECRET, PRIVATE, ORDER_REFERENCE)
            ):
                ranked = index.retrieve(turns, confirmed_sku=sku)
                refs = {ref for ref, score in ranked if score > 0 and ref[7:] in judge.catalogue.docs}
                kwargs["suggestions"] = set(kwargs.get("suggestions") or ()) | refs
                observe(dict(sku=sku, nominated=len(refs)))
        return previous(judge, sku, focus, context, scope_unknown, **kwargs)

    PublicAdjudicator.prove = prove


def install_verified_renderer():
    """Render only after the existing archive reader returned a single verified answer."""
    from catalogue_native_request import NativeArchiveRequest
    previous = NativeArchiveRequest.answer

    @wraps(previous)
    def answer(reader, sku, turns, layout, index):
        result = previous(reader, sku, turns, layout, index)
        if not result or result.get("action") != "answer" or len(result.get("citations", ())) != 1:
            return result
        citation, = result["citations"]
        ref = citation["id"]
        attest = result.get("facts", {}).get("native_archive", {})
        if attest.get("source_ref") != ref:
            return result
        for row, _ in reader.archive.rows.get(sku, ()):
            if row["ref"] != ref:
                continue
            witness = reader.archive.cells[ref]["text"]
            if (citation["source_record"]["source_sha256"] != row["document_sha256"]
                    or attest.get("source_sha256") != row["document_sha256"]
                    or citation["source_section"] != row["locator"]
                    or result["text"] != witness + "。" + row["condition"]
                    or row["normalized_value"] not in citation["body"]):
                return result
            value = ("约 " if row["axes"].get("approximate") else "") + row["normalized_value"]
            # Use the typed canonical cell (including its original unit and axis order).
            # The independently read original and its edition/operating limits remain visible.
            return dict(result, text=f"{value} {row['unit']}。{row['condition']}。原件写作 {witness}")
        return result

    NativeArchiveRequest.answer = answer
