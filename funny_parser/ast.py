def node(kind, span, **fields):
    return dict(type=kind, span=span, **fields)


def without_spans(value):
    if isinstance(value, dict):
        return {key: without_spans(item) for key, item in value.items()
                if key != "span"}
    if isinstance(value, list):
        return [without_spans(item) for item in value]
    return value
