"""Use the purchased line and its recorded parcel events to explain delivery context."""


def line_fulfillment(order, line_id, *, details=False):
    parcels = order.get('parcels')
    sources = {parcel['id']: {key: parcel[key] for key in ('direction', 'ordinal')} for parcel in parcels or ()}
    records = []
    for parcel in parcels or ():
        units = sum(item['quantity'] for item in parcel['items'] if item['line_id'] == line_id)
        if units:
            record = dict(direction=parcel['direction'], ordinal=parcel['ordinal'], quantity=units,
                          status=parcel['status'], recorded_on=parcel['events'][-1]['date'],
                          source=sources.get(parcel.get('source_parcel_id')))
            if details:
                record.update(tracking=parcel['tracking'], events=parcel['events'])
            records.append(record)
    return {'mode': 'parcels' if parcels is not None else 'order',
            'order_status': order['status'], 'signed_on': order['signed_on'], 'records': records}


def order_context(catalog, customer, order_id):
    order = catalog.get_order(customer, order_id)
    lines = []
    for line in order['lines']:
        lines.append(dict(line, product_name=catalog.get_product(line['product_id'])['name'],
                          fulfillment=line_fulfillment(order, line['line_id'])))
    return {'lines':lines}
