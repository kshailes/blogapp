import base64
import json
from datetime import datetime


def encode_cursor(created_at: datetime, id: int) -> str:
    data = {"created_at": created_at.isoformat(), "id": id}
    data_str = json.dumps(data)
    encoded_data = base64.urlsafe_b64encode(data_str.encode())
    return encoded_data.decode()


def decode_cursor(encoded_data: bytes):
    try:
        data_byte = base64.urlsafe_b64decode(encoded_data)
        data_str = data_byte.decode()
    except (KeyError, TypeError, ValueError):
        raise ValueError
    result = json.loads(data_str)
    try:
        c = result["created_at"]
        datetime.fromisoformat(c)
        i = result["id"]
        check = type(i) is int and 1 <= i <= 2147483647
        if not check:
            raise ValueError
        return (c, i)
    except (KeyError, TypeError, ValueError):
        raise ValueError
