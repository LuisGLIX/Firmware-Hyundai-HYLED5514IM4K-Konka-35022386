import os
import re
import struct
import zlib

IMG_BACKUP = os.path.join("unpacked_fixed", "imagebackup.img")
DIR_FIXED = "unpacked_fixed"
OUT_DIR = "regiones_extraidas"
REPORT = "reporte_ext4_y_diff.txt"

os.makedirs(OUT_DIR, exist_ok=True)

class Ext4Reader:
    def __init__(self, path):
        self.f = open(path, "rb")
        self.f.seek(1024)
        sb = self.f.read(1024)
        magic = struct.unpack_from("<H", sb, 56)[0]
        if magic != 0xEF53:
            raise ValueError(f"No es ext4 valido (magic=0x{magic:04X})")
        self.block_size = 1024 << struct.unpack_from("<I", sb, 24)[0]
        self.inodes_per_group = struct.unpack_from("<I", sb, 40)[0]
        self.rev_level = struct.unpack_from("<I", sb, 76)[0]
        self.inode_size = struct.unpack_from("<H", sb, 88)[0] if self.rev_level >= 1 else 128
        incompat = struct.unpack_from("<I", sb, 96)[0]
        desc_sz = struct.unpack_from("<H", sb, 254)[0]
        self.desc_size = desc_sz if (incompat & 0x80 and desc_sz >= 64) else 32
        self.gdt_offset = self.block_size if self.block_size > 1024 else 2048

    def close(self):
        self.f.close()

    def _inode_table_block(self, group):
        self.f.seek(self.gdt_offset + group * self.desc_size)
        gd = self.f.read(self.desc_size)
        lo = struct.unpack_from("<I", gd, 8)[0]
        hi = struct.unpack_from("<I", gd, 40)[0] if self.desc_size >= 64 else 0
        return lo | (hi << 32)

    def read_inode(self, ino):
        group = (ino - 1) // self.inodes_per_group
        index = (ino - 1) % self.inodes_per_group
        tbl_blk = self._inode_table_block(group)
        self.f.seek(tbl_blk * self.block_size + index * self.inode_size)
        raw = self.f.read(self.inode_size)
        mode = struct.unpack_from("<H", raw, 0)[0]
        size_lo = struct.unpack_from("<I", raw, 4)[0]
        flags = struct.unpack_from("<I", raw, 32)[0]
        i_block = raw[40:100]
        size_hi = struct.unpack_from("<I", raw, 108)[0]
        size = size_lo | (size_hi << 32) if (mode & 0xF000) == 0x8000 else size_lo
        return mode, size, flags, i_block

    def _collect_extents(self, node_bytes, out_extents):
        magic, entries, _, depth = struct.unpack_from("<HHHH", node_bytes, 0)
        if magic != 0xF30A:
            raise ValueError(f"Extent magic invalido: 0x{magic:04X}")
        for i in range(entries):
            off = 12 + i * 12
            if depth == 0:
                ee_block, ee_len, ee_start_hi, ee_start_lo = struct.unpack_from("<IHHI", node_bytes, off)
                uninit = ee_len > 32768
                real_len = ee_len - 32768 if uninit else ee_len
                phys = ee_start_lo | (ee_start_hi << 32)
                out_extents.append((ee_block, real_len, phys, uninit))
            else:
                _, ei_leaf_lo, ei_leaf_hi, _ = struct.unpack_from("<IIHH", node_bytes, off)
                leaf_blk = ei_leaf_lo | (ei_leaf_hi << 32)
                self.f.seek(leaf_blk * self.block_size)
                self._collect_extents(self.f.read(self.block_size), out_extents)

    def extract_inode_to_file(self, ino, dst_path):
        _, size, flags, i_block = self.read_inode(ino)
        if not (flags & 0x80000):
            raise NotImplementedError("Inodo sin extents no soportado")
        extents = []
        self._collect_extents(i_block, extents)
        extents.sort(key=lambda x: x[0])

        bs = self.block_size
        zero_blk = b"\x00" * bs
        written = 0
        cur_lblk = 0

        with open(dst_path, "wb") as dst:
            for lblk, length, phys, uninit in extents:
                while cur_lblk < lblk and written < size:
                    to_w = min(bs, size - written)
                    dst.write(zero_blk[:to_w])
                    written += to_w
                    cur_lblk += 1
                if uninit:
                    rem = length
                    while rem > 0 and written < size:
                        to_w = min(bs, size - written)
                        dst.write(zero_blk[:to_w])
                        written += to_w
                        cur_lblk += 1
                        rem -= 1
                else:
                    self.f.seek(phys * bs)
                    bytes_rem = min(length * bs, size - written)
                    while bytes_rem > 0:
                        chunk = self.f.read(min(4 * 1024 * 1024, bytes_rem))
                        dst.write(chunk)
                        written += len(chunk)
                        bytes_rem -= len(chunk)
                    cur_lblk += length
            while written < size:
                to_w = min(bs, size - written)
                dst.write(zero_blk[:to_w])
                written += to_w
        return size

    def list_root(self):
        _, size, flags, i_block = self.read_inode(2)
        extents = []
        self._collect_extents(i_block, extents)
        data = bytearray()
        for _, length, phys, _ in sorted(extents):
            self.f.seek(phys * self.block_size)
            data.extend(self.f.read(length * self.block_size))
        entries = []
        pos = 0
        while pos + 8 <= len(data):
            ino, rec_len, name_len, ftype = struct.unpack_from("<IHBB", data, pos)
            if rec_len == 0:
                break
            if ino != 0 and name_len > 0:
                name = data[pos + 8 : pos + 8 + name_len].decode("utf-8", errors="replace")
                entries.append((ino, name, ftype))
            pos += rec_len
        return entries

def verificar_bin(ruta):
    sz = os.path.getsize(ruta)
    with open(ruta, "rb") as f:
        hdr = f.read(0x4000)
        crc1_calc = zlib.crc32(hdr) & 0xFFFFFFFF
        f.seek(sz - 32)
        footer = f.read(32)
        magic = footer[:8]
        crc1_file, crc2_file = struct.unpack("<II", footer[8:16])

        # CRC2 modo XGIMI (0 .. sz-20) y modo estandar (0x4000 .. sz-32)
        crc_xgimi = 0
        crc_std = 0
        f.seek(0)
        pos = 0
        end_xgimi = sz - 20
        end_std = sz - 32
        while pos < end_xgimi:
            blk = f.read(min(4 * 1024 * 1024, end_xgimi - pos))
            crc_xgimi = zlib.crc32(blk, crc_xgimi)
            if pos + len(blk) > 0x4000 and pos < end_std:
                s = max(0, 0x4000 - pos)
                e = min(len(blk), end_std - pos)
                crc_std = zlib.crc32(blk[s:e], crc_std)
            pos += len(blk)

        fin_txt = hdr.find(b"\xff")
        script = hdr[:fin_txt if fin_txt != -1 else 0x4000].decode("latin-1", errors="replace")
    return sz, magic, crc1_calc, crc1_file, crc_xgimi & 0xFFFFFFFF, crc_std & 0xFFFFFFFF, crc2_file, script

def parsear_particiones(script):
    parts = {}
    pat = re.compile(r"filepartload\s+\S+\s+\S+\s+(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s*\r?\n\s*mmc erase\.p\s+(\S+)")
    for m in pat.finditer(script):
        parts[m.group(3)] = (int(m.group(1), 16), int(m.group(2), 16))
    return parts

with open(REPORT, "w", encoding="utf-8") as out:
    reader = Ext4Reader(IMG_BACKUP)
    entries = reader.list_root()
    out.write("=== 1. ARCHIVOS EN imagebackup.img (ext4) ===\n")
    bins_extraidos = {}
    for ino, name, ftype in entries:
        out.write(f"  inodo {ino:>4} | tipo {ftype} | {name}\n")
        if name.endswith(".bin"):
            dst = os.path.join(OUT_DIR, name)
            reader.extract_inode_to_file(ino, dst)
            bins_extraidos[name] = dst
    reader.close()

    out.write("\n=== 2. VERIFICACION CRC32 DE LOS .BIN EXTRAIDOS ===\n")
    parts_por_bin = {}
    for name, ruta in sorted(bins_extraidos.items()):
        sz, magic, c1_c, c1_f, c2_xg, c2_st, c2_f, script = verificar_bin(ruta)
        modo = "XGIMI OK" if c2_xg == c2_f else ("STD OK" if c2_st == c2_f else "MISMATCH")
        out.write(f"\n[{name}] {sz:,} bytes | Magic={magic}\n")
        out.write(f"  CRC1: calc=0x{c1_c:08X} file=0x{c1_f:08X} ({'OK' if c1_c == c1_f else 'FAIL'})\n")
        out.write(f"  CRC2: xgimi=0x{c2_xg:08X} std=0x{c2_st:08X} file=0x{c2_f:08X} -> {modo}\n")
        parts = parsear_particiones(script)
        parts_por_bin[name] = parts
        for p, (off, ln) in parts.items():
            out.write(f"  Particion {p:<12}: offset=0x{off:08X} tam={ln:,} B\n")

    out.write("\n=== 3. DIFF COMPLETO: unpacked_fixed vs MacanUpgrade_dvb.bin ===\n")
    if "MacanUpgrade_dvb.bin" in bins_extraidos:
        ruta_dvb = bins_extraidos["MacanUpgrade_dvb.bin"]
        parts_dvb = parts_por_bin["MacanUpgrade_dvb.bin"]
        with open(ruta_dvb, "rb") as fdvb:
            for pname in ["tee", "tvservice", "tvconfig", "tvdatabase", "tvcustomer"]:
                f_fix = os.path.join(DIR_FIXED, f"{pname}.img")
                if pname not in parts_dvb or not os.path.exists(f_fix):
                    continue
                off, ln = parts_dvb[pname]
                with open(f_fix, "rb") as ff:
                    d_fix = ff.read()
                fdvb.seek(off)
                d_ori = fdvb.read(ln)
                if d_fix == d_ori:
                    out.write(f"\n  [{pname}.img]: IDENTICO al DVB original.\n")
                    continue
                out.write(f"\n  [{pname}.img]: DISTINTO (fixed={len(d_fix):,} B vs dvb={len(d_ori):,} B)\n")
                if len(d_fix) == len(d_ori):
                    diffs = []
                    en_d = False
                    ini = 0
                    for i in range(len(d_fix)):
                        if d_fix[i] != d_ori[i]:
                            if not en_d:
                                en_d = True
                                ini = i
                        elif en_d:
                            diffs.append((ini, i))
                            en_d = False
                    if en_d:
                        diffs.append((ini, len(d_fix)))
                    out.write(f"    Regiones distintas: {len(diffs)}\n")
                    for a, b in diffs[:40]:
                        ca = max(0, a - 28)
                        cb = min(len(d_fix), b + 28)
                        sf = re.sub(rb"[^\x20-\x7e]", b".", d_fix[ca:cb]).decode("ascii", errors="ignore")
                        so = re.sub(rb"[^\x20-\x7e]", b".", d_ori[ca:cb]).decode("ascii", errors="ignore")
                        out.write(f"    [0x{a:08X}-0x{b:08X}] ({b-a} B)\n      FIXED: {sf}\n      ORIG : {so}\n")

print(f"Listo. Revisa {OUT_DIR}/ y {REPORT}")