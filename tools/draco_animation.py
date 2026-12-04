"""Translate Draco attachment tracks without changing the donor motion or controllers."""

import struct
import zlib


def translate_positions(animation, offsets):
    track_offsets = {
        zlib.crc32(f'Weapon_root/Weapon_root_anim/weapon/{name}'.encode()): position
        for name, position in offsets.items()
    }
    channels = {}
    width = 0
    for binding in animation['m_ClipBindingConstant']['genericBindings']:
        transform = binding['typeID'] == 4
        attribute = binding['attribute']
        if transform and attribute == 1 and binding['path'] in track_offsets:
            channels.update((width + axis, delta) for axis, delta in enumerate(track_offsets[binding['path']])
                            if abs(delta) > 1e-8)
        width += {1: 3, 2: 4, 3: 3, 4: 3}[attribute] if transform else 1
    if not channels:
        return False

    muscle = animation['m_MuscleClip']
    clip = muscle['m_Clip']['data']
    streamed = clip['m_StreamedClip']
    dense = clip['m_DenseClip']
    constant = clip['m_ConstantClip']['data']
    stream_count = streamed['curveCount']
    dense_count = dense['m_CurveCount']
    constant_start = stream_count + dense_count
    if width != constant_start + len(constant) or streamed['discreteCurveCount']:
        raise ValueError(f'Unexpected curve layout in {animation["m_Name"]}')
    if animation['m_PositionCurves'] or muscle['m_ValueArrayReferencePose']:
        raise ValueError(f'Unexpected additional position data in {animation["m_Name"]}')

    words = streamed['data']
    cursor = 0
    while cursor < len(words):
        # Each frame is a time/count header and five words per cubic key.
        count = words[cursor + 1]
        cursor += 2
        end = cursor + count * 5
        if end > len(words):
            raise ValueError(f'Truncated streamed curve in {animation["m_Name"]}')
        for index in range(cursor, end, 5):
            if delta := channels.get(words[index]):
                value, = struct.unpack('<f', struct.pack('<I', words[index + 4]))
                words[index + 4], = struct.unpack('<I', struct.pack('<f', value + delta))
        cursor = end

    starts_and_stops = muscle['m_ValueArrayDelta']
    for channel, delta in channels.items():
        if stream_count <= channel < constant_start:
            samples = dense['m_SampleArray']
            for index in range(channel - stream_count, len(samples), dense_count):
                samples[index] += delta
        elif channel >= constant_start:
            constant[channel - constant_start] += delta
        if starts_and_stops:
            starts_and_stops[channel]['m_Start'] += delta
            starts_and_stops[channel]['m_Stop'] += delta
    return True
