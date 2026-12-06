"""Replace selected UE Zen dependency lists without changing export identities.

This does not delete exports or adjust the export bundle execution schedule.
"""
import struct


def groups(data, header_offset, entries_offset, index):
    first,*counts = struct.unpack_from('<i4I',data,header_offset+index*20)
    if first < 0 and sum(counts):
        raise ValueError('Negative dependency offset')
    values = struct.unpack_from(f'<{sum(counts)}i',data,entries_offset+4*first) if sum(counts) else ()
    answer = []
    start = 0
    for size in counts:
        answer.append(list(values[start:start+size]))
        start += size
    return answer


def replace(pk, changes):
    from stagegen.build.zen_write import SUMMARY
    from stagegen.extract.zen import Package
    insert = pk.imported_pkg_names_off
    head = bytearray(pk.d[:insert])
    appended = bytearray()
    for index,sets in sorted(changes.items()):
        if not 0 <= index < len(pk.exports) or len(sets) != 4:
            raise ValueError('Expected four dependency groups for an existing export')
        flat = [v for group in sets for v in group]
        if any(type(v) is not int or v == 0 or v > len(pk.exports) or v < -len(pk.imports) for v in flat):
            raise ValueError('Invalid Zen object reference')
        offset = (insert+len(appended)-pk.dep_entries_off)//4
        struct.pack_into('<i4I',head,pk.dep_hdr_off+index*20,offset,*map(len,sets))
        if flat:
            appended.extend(struct.pack(f'<{len(flat)}i',*flat))
    summary = list(struct.unpack_from(SUMMARY,head))
    summary[1] += len(appended)
    for i in range(6,15):
        if summary[i] >= insert:
            summary[i] += len(appended)
    struct.pack_into(SUMMARY,head,0,*summary)
    result = Package(bytes(head)+bytes(appended)+pk.d[insert:])
    for index,expected in changes.items():
        if groups(result.d,result.dep_hdr_off,result.dep_entries_off,index) != expected:
            raise ValueError('Dependency readback mismatch')
    return result
