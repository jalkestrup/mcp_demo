def _object_to_dict(obj):
    """Convert an object to a dict, handling common attributes."""
    if hasattr(obj, "__dict__"):
        result = {}
        for key, value in obj.__dict__.items():
            if not key.startswith("_"):
                result[key] = _serialize_value(value)
        return result
    elif hasattr(obj, "__iter__") and not isinstance(obj, (str, bytes)):
        return [_serialize_value(item) for item in obj]
    else:
        return obj


def _serialize_value(value):
    """Recursively serialize a value (handles dicts, lists, objects, primitives)."""
    if isinstance(value, dict):
        return {k: _serialize_value(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [_serialize_value(item) for item in value]
    elif hasattr(value, "__dict__"):
        return _object_to_dict(value)
    else:
        return value


def _serialize_response_output(response_output):
    """
    Convert response.output items to a serializable list of dicts.
    Handles both dict and object formats.
    """
    if not response_output:
        return []

    serialized = []
    for item in response_output:
        if isinstance(item, dict):
            # Already a dict, but ensure nested structures are serializable
            serialized_item = {k: _serialize_value(v) for k, v in item.items()}
            serialized.append(serialized_item)
        else:
            # Object, convert to dict
            serialized.append(_object_to_dict(item))

    return serialized