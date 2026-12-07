"""Look up the authoritative shopping parcels that used one carrier and waybill."""

from unicodedata import normalize


def carrier_key(value):
    return " ".join(normalize("NFKC", value or "").casefold().split())


def waybill_uses(db, carrier, tracking):
    company = carrier_key(carrier)
    if not company or not tracking:
        return set()
    tables = {record[0] for record in db.execute("""SELECT name FROM sqlite_master WHERE type='table' AND
              name IN ('demo_shipment_events','demo_exchange_events','initial_delivery_events')""")}
    uses = set()
    if "demo_shipment_events" in tables:
        rows = db.execute("""SELECT order_id,carrier FROM demo_shipment_events
                            WHERE action IN ('ship','tracking') AND tracking = ? COLLATE NOCASE""", (tracking,))
        uses.update(("outbound", parcel) for parcel, stored_company in rows if carrier_key(stored_company) == company)
    if "initial_delivery_events" in tables:
        rows = db.execute("""SELECT order_id,parcel_id,carrier FROM initial_delivery_events
                            WHERE action='tracking' AND tracking = ? COLLATE NOCASE""", (tracking,))
        uses.update(("initial", f"{order_id}/{parcel_id}") for order_id, parcel_id, stored_company in rows
                    if carrier_key(stored_company) == company)
    if "demo_exchange_events" in tables:
        rows = db.execute("""SELECT claim_id,json_extract(payload,'$.carrier') FROM demo_exchange_events
                            WHERE action IN ('dispatch_replacement','correct_replacement_tracking')
                              AND json_extract(payload,'$.tracking') = ? COLLATE NOCASE""", (tracking,))
        uses.update(("replacement", parcel) for parcel, stored_company in rows if carrier_key(stored_company) == company)
        rows = db.execute("""SELECT handoff.claim_id,json_extract(handoff.payload,'$.carrier')
                            FROM demo_exchange_events handoff
                            WHERE handoff.action='record_handoff'
                              AND json_extract(handoff.payload,'$.tracking') = ? COLLATE NOCASE
                              AND EXISTS (SELECT 1 FROM demo_exchange_events receipt
                                  WHERE receipt.claim_id=handoff.claim_id AND receipt.action='receive'
                                    AND receipt.revision > handoff.revision)
                              AND NOT EXISTS (SELECT 1 FROM demo_exchange_events correction
                                  WHERE correction.claim_id=handoff.claim_id AND correction.action='record_handoff'
                                    AND correction.revision > handoff.revision)""", (tracking,))
        uses.update(("return", parcel) for parcel, stored_company in rows if carrier_key(stored_company) == company)
    return uses
