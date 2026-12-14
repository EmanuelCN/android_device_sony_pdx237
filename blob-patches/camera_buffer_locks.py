# SPDX-License-Identifier: Apache-2.0
#
# Excalibur's ImageBuf(handle, ...) borrows the framework handle, but owns
# the mapper lock taken by cammw_util_shmem_make_image_buf_from_handle.
# Share that lock across ImageBuf copies until the last SharedBuffer dies.
# Keep the PAL allocation, reference counts and handle ownership unchanged.
# This fixup targets the PDX237 binaries and the SnapAlloc Mapper 4 path.
#
# cammw_buf_t is copied as 32 bytes. Its dirty flag is a byte at 0x1c.
# Use two trailing bytes at 0x1e for a marker (0x534c). ImageBuf copies
# and SharedBuffer::import copy all 32 bytes including this marker.
# Both Sony-allocated and borrowed images use the same mapping helper.
# Their clean_buf calls must maintain the mapping until the owner unlocks.
# Other descriptors retain Sony's lock/unlock implementation.

import struct


def _branch(src, dst, link=False):
    return (0x94000000 if link else 0x14000000) | (((dst - src) // 4) & 0x3ffffff)


def _redirect(data, addr, expected, target):
    if struct.unpack_from('<I', data, addr)[0] != expected:
        raise ValueError(f'Unexpected camera instruction at {addr:#x}')
    struct.pack_into('<I', data, addr, _branch(addr, target))


def _excal(data, stub):
    # SharedBuffer::~SharedBuffer. Keep Sony's non-owning (0) and owning
    # (1) paths. State 2 owns only the lock. Clear the tag and set dirty
    # on the private copy so clean_buf(FLUSH) performs the final unlock.
    clean = 0x34660
    _redirect(data, 0x2f708, 0x34000129, stub)
    words = [
        0x7100093F,                         # cmp w9, #2
        0x54000080,                         # b.eq unlock
        0x34000049,                         # cbz w9, skip
        _branch(stub + 0x0c, 0x2f70c),     # owned, original free_buf path
        _branch(stub + 0x10, 0x2f72c),     # skip
        0x91032260,                         # unlock: add x0, x19, #0xc8
        0x52800021,                         # mov w1, #1
        0xB9001C01,                         # str w1, [x0, #0x1c]
        _branch(stub + 0x20, clean, True),
        _branch(stub + 0x24, 0x2f72c),
    ]
    # A successful wrap already holds the lock. Release it if allocating
    # or importing the SharedBuffer fails, before PAL frees the wrapper.
    alloc = stub + len(words) * 4
    _redirect(data, 0x2fdd8, 0xAA0003F5, alloc)
    _redirect(data, 0x2fe20, 0x37F802B6, alloc + 0x0c)
    words += [
        0xAA0003F5,                         # mov x21, x0
        0xB4000075,                         # cbz x21, failed
        _branch(alloc + 0x08, 0x2fddc),
        0x36F800D6,                         # tbz w22, #31, success
        0xAA1903E0,                         # failed: mov x0, x25
        0x52800021,                         # mov w1, #1
        0xB9001C01,                         # str w1, [x0, #0x1c]
        _branch(alloc + 0x1c, clean, True),
        _branch(alloc + 0x20, 0x2fe74),
        0x52800048,                         # success: mov w8, #2
        0x3903A2A8,                         # strb w8, [x21, #0xe8]
        _branch(alloc + 0x2c, 0x2fe24),
    ]
    return words


def _cammw(data, stub, make, clean, read_status, destroy_status):
    # The Mapper 4 vtable has lock/unlock at 0x90/0x98 and the matching
    # cache operations at 0xa0/0xa8. FLUSH and FLUSH_AND_CLEAR share the
    # callback signature for flushLockedBuffer and unlock. Keep the dirty test.
    _redirect(data, clean + 0xd0, 0xF9404D09, stub)
    tag = [
        0x79403E6A,                         # ldrh w10, [x19, #0x1e]
        0x528A698B,                         # mov w11, #0x534c
        0x6B0B015F,                         # cmp w10, w11
    ]
    words = tag + [
        0x54000061,                         # b.ne original
        0xF9405109,                         # ldr x9, [x8, #0xa0] flushLockedBuffer
        0x14000002,                         # b resume
        0xF9404D09,                         # original: ldr x9, [x8, #0x98] unlock
        _branch(stub + 0x1c, clean + 0xd4),
    ]
    # CLEAR and the second half of FLUSH_AND_CLEAR. The original code
    # calls lock and discards the new base. Reuse the existing mapping.
    # Return<Error> uses the stack slot of the completed flush call.
    reread = stub + len(words) * 4
    _redirect(data, clean + 0x170, 0x910083E0, reread)
    words += tag + [
        0x54000060,                         # b.eq reread
        0x910083E0,                         # add x0, sp, #0x20
        _branch(reread + 0x14, clean + 0x174),
        0xF94016A0,                         # reread: ldr x0, [x21, #0x28]
        0xF9400A61,                         # ldr x1, [x19, #0x10]
        # SnapAllocCore::Lock only invalidates PRIV_FLAGS_CACHED buffers.
        0xB9401C2A,                         # ldr w10, [x1, #0x1c]
        0x3648016A,                         # tbz w10, #9, success
        0xF9400009,                         # ldr x9, [x0]
        0xF9405529,                         # ldr x9, [x9, #0xa8] rereadLockedBuffer
        0x910163E8,                         # add x8, sp, #0x58
        0xD63F0120,                         # blr x9
        0x910163E0,                         # add x0, sp, #0x58
        _branch(reread + 0x3c, read_status, True),
        0xB9407FF4,                         # ldr w20, [sp, #0x58 + 0x24]
        0x910163E0,                         # add x0, sp, #0x58
        _branch(reread + 0x48, destroy_status, True),
        0x35000054,                         # cbnz w20, failed
        _branch(reread + 0x50, clean + 0x20c),  # clear dirty on success
        _branch(reread + 0x54, clean + 0x120),  # failed: invalid buffer
    ]
    # The BLOB/RAW10 and YUV paths converge after a successful lock.
    # A third path can skip the lock. Clear the tag there on reuse.
    mark = stub + len(words) * 4
    resume = make + 0x254
    for site in (make + 0x240, make + 0x520):
        _redirect(data, site, _branch(site, resume), mark)
    _redirect(data, make + 0x250, 0xAA1F03FB, mark + 0x0c)
    words += [
        0x528A6988,                         # mov w8, #0x534c
        0x79003E88,                         # strh w8, [x20, #0x1e]
        _branch(mark + 0x08, resume),
        0xAA1F03FB,                         # mov x27, xzr
        0x79003E9F,                         # strh wzr, [x20, #0x1e]
        _branch(mark + 0x14, resume),
    ]
    return words


def patch(data):
    # These PDX237 builds map the executable PT_LOAD at its file offset.
    # Apply after libcammw_snaphandle.py, which extends the same segment.
    if data[:6] != b'\x7fELF\x02\x01' or data[0x12:0x14] != b'\xb7\x00':
        raise ValueError('Expected an AArch64 camera library')
    out = bytearray(data)
    build_id = data[0x308:0x318].hex()
    if build_id == '499cb186267b622b6d6684dea6e6b61c':  # libexcal_core
        stub = 0x34738
        words = _excal(out, stub)
    elif build_id == 'f14652d892724f145777d180993fd151':  # libcammw
        stub = 0x1bf570
        words = _cammw(out, stub, 0xd08e4, 0xcf50c, 0x1bbbf0, 0x1bba88)
    elif build_id == '4a037044cbdf42860eab1805a8e46889':  # libcammw_util
        stub = 0xaf40
        words = _cammw(out, stub, 0x93d0, 0x7ff8, 0xadd8, 0xac88)
    else:
        raise ValueError(f'Unsupported PDX237 camera build ID {build_id}')

    end = stub + 4 * len(words)
    phoff, = struct.unpack_from('<Q', data, 0x20)
    size, count = struct.unpack_from('<HH', data, 0x36)
    for off in range(phoff, phoff + count * size, size):
        kind, flags, pos, addr, _, filesz, memsz = struct.unpack_from('<II5Q', data, off)
        if kind != 1 or flags != 5:
            continue
        if (pos != addr or filesz != memsz or pos + filesz != stub or
                end > ((stub + 0xfff) & ~0xfff) or any(data[stub:end])):
            raise ValueError('Unexpected camera code segment or occupied padding')
        struct.pack_into(f'<{len(words)}I', out, stub, *words)
        struct.pack_into('<QQ', out, off + 0x20, end - pos, end - pos)
        return bytes(out)
    raise ValueError('Missing camera code segment')


def blob_fixup(ctx, file, file_path, *args, **kwargs):
    with open(file_path, 'rb') as f:
        data = patch(f.read())
    with open(file_path, 'wb') as f:
        f.write(data)
