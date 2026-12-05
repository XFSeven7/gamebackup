"""Read an event flag within a validated character's flag buffer."""


def read_flag(flags, flag_id, block_index):
    if flags is None or block_index is None:
        return None
    byte, bit = divmod(flag_id % 1000, 8)
    offset = block_index * 125 + byte
    return bool(flags[offset] & (0x80 >> bit)) if 0 <= offset < len(flags) else None
