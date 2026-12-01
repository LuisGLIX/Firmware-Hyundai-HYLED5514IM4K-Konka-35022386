import os
import re
import struct
import zlib

IMG_BACKUP = os.path.join("unpacked_fixed", "imagebackup.img")
CFG_FIXED = os.path.join("unpacked_fixed", "tvconfig.img")
OUT_DIR = "regiones_extraidas"
REPORT = "reporte_regiones_y_parche.txt"

os.makedirs(OUT_DIR, exist_ok=True)

def crc32_bytes(data, init=0):
    return zlib.crc32(data, init) & 0xFFFFFFFF

def extraer_bin_desde_offset(f, start_off, max_end, out):
    f.seek(start_off)
    header = f.read(0x4000)
    h16 = header[:16]
    crc1_calc = crc32_bytes(header)

    # Extraer texto del script de cabecera
    fin_txt = header.find(b"\xff")
    script_txt = header[:fin_txt if fin_txt != -1 else 0x4000].decode("latin-1", errors="replace")

    # Buscar el footer: Magic "12345678" + CRC1 (LE) + CRC2 (4B) + primeros 16 bytes del header
    patron_inicio = b"12345678" + struct.pack("<I", crc1_calc)
    pos = start_off + 0x4000
    chunk_sz = 4 * 1024 * 1024
    footer_off = -1

    while pos < max_end:
        f.seek(pos)
        leer = min(chunk_sz, max_end - pos)
        buf = f.read(leer + 32)
        idx = 0
        while True:
            idx = buf.find(patron_inicio, idx)
            if idx == -1 or idx >= leer:
                break
            if buf[idx + 16 : idx + 32] == h16:
                footer_off = pos + idx
                break
            idx += 1
        if footer_off != -1:
            break
        pos += leer

    if footer_off == -1:
        out.write(f"[!] No se encontro footer valido desde 0x{start_off:08X}\n")
        return None, None, script_txt

    total_sz = (footer_off + 32) - start_off

    # Verificar CRC2 (modo XGIMI: desde inicio hasta footer_off + 12)
    f.seek(start_off)
    restante = (footer_off + 12) - start_off
    crc2_calc = 0
    while restante > 0:
        b = f.read(min(4 * 1024 * 1024, restante))
        crc2_calc = zlib.crc32(b, crc2_calc)
        restante -= len(b)
    crc2_calc &= 0xFFFFFFFF

    f.seek(footer_off + 12)
    crc2_file = struct.unpack("<I", f.read(4))[0]

    # Detectar norma mirando el tvconfig embebido
    m_cfg = re.search(r"filepartload\s+\S+\s+\S+\s+(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s*\r?\n\s*mmc erase\.p tvconfig", script_txt)
    nombre_norma = f"region_0x{start_off:08X}"
    cfg_off_rel = None
    cfg_len = None
    if m_cfg:
        cfg_off_rel = int(m_cfg.group(1), 16)
        cfg_len = int(m_cfg.group(2), 16)
        f.seek(start_off + cfg_off_rel)
        cfg_data = f.read(cfg_len)
        if b"ATSC_SYSTEM_ENABLE=1" in cfg_data:
            nombre_norma = "MacanUpgrade_atsc.bin"
        elif b"ISDB_SYSTEM_ENABLE=1" in cfg_data:
            nombre_norma = "MacanUpgrade_isdb.bin"
        elif b"DVBT_SYSTEM_ENABLE=1" in cfg_data:
            nombre_norma = "MacanUpgrade_dvb.bin"
        elif b"BUILD_ATSC" in cfg_data or b"TVOS_ATSC" in cfg_data:
            nombre_norma = "MacanUpgrade_atsc.bin"
        elif b"TVOS_ISDB" in cfg_data:
            nombre_norma = "MacanUpgrade_isdb.bin"
        elif b"TVOS_DVB" in cfg_data:
            nombre_norma = "MacanUpgrade_dvb.bin"

    ruta_salida = os.path.join(OUT_DIR, nombre_norma)
    f.seek(start_off)
    with open(ruta_salida, "wb") as dst:
        rem = total_sz
        while rem > 0:
            chunk = f.read(min(4 * 1024 * 1024, rem))
            dst.write(chunk)
            rem -= len(chunk)

    ok_crc = (crc2_calc == crc2_file)
    out.write(f"\n=== EXTRAIDO: {nombre_norma} ===\n")
    out.write(f"Offset en imagebackup: 0x{start_off:08X} | Tamano: {total_sz:,} bytes\n")
    out.write(f"CRC1: 0x{crc1_calc:08X} | CRC2 calc: 0x{crc2_calc:08X} vs archivo: 0x{crc2_file:08X} -> {'OK' if ok_crc else 'MISMATCH'}\n")
    out.write(f"tvconfig interno: offset 0x{cfg_off_rel:08X} ({cfg_len} bytes)\n" if cfg_off_rel else "tvconfig interno: no detectado\n")
    out.write("--- Header script ---\n")
    out.write(script_txt.strip() + "\n")
    return ruta_salida, (cfg_off_rel, cfg_len), script_txt

with open(REPORT, "w", encoding="utf-8") as out:
    tam_bk = os.path.getsize(IMG_BACKUP)
    offsets_bins = [0x08000000, 0x18000000, 0x28000000]
    extraidos = {}

    with open(IMG_BACKUP, "rb") as f:
        for i, off in enumerate(offsets_bins):
            limite = offsets_bins[i + 1] if i + 1 < len(offsets_bins) else tam_bk
            ruta, cfg_info, _ = extraer_bin_desde_offset(f, off, limite, out)
            if ruta:
                extraidos[os.path.basename(ruta)] = (ruta, cfg_info)

    # Comparar unpacked_fixed/tvconfig.img contra el tvconfig de MacanUpgrade_dvb.bin
    out.write("\n=================================================================\n")
    out.write("=== DIFERENCIAS EXACTAS: tvconfig FIXED vs tvconfig DVB ORIGINAL ===\n")
    out.write("=================================================================\n")
    if "MacanUpgrade_dvb.bin" in extraidos and os.path.exists(CFG_FIXED):
        ruta_dvb, (c_off, c_len) = extraidos["MacanUpgrade_dvb.bin"]
        with open(CFG_FIXED, "rb") as f1, open(ruta_dvb, "rb") as f2:
            d_fix = f1.read()
            f2.seek(c_off)
            d_ori = f2.read(c_len)
        if len(d_fix) == len(d_ori):
            diffs = []
            en_d = False
            ini = 0
            for i in range(len(d_fix)):
                if d_fix[i] != d_ori[i]:
                    if not en_d:
                        en_d = True
                        ini = i
                else:
                    if en_d:
                        diffs.append((ini, i))
                        en_d = False
            if en_d:
                diffs.append((ini, len(d_fix)))
            out.write(f"Total de bloques distintos en tvconfig.img: {len(diffs)}\n")
            for a, b in diffs[:50]:
                ctx_a = max(0, a - 32)
                ctx_b = min(len(d_fix), b + 32)
                s_fix = re.sub(rb"[^\x20-\x7e]", b".", d_fix[ctx_a:ctx_b]).decode("ascii", errors="ignore")
                s_ori = re.sub(rb"[^\x20-\x7e]", b".", d_ori[ctx_a:ctx_b]).decode("ascii", errors="ignore")
                out.write(f"  [0x{a:08X} - 0x{b:08X}] ({b - a} B)\n")
                out.write(f"    FIXED: {s_fix}\n")
                out.write(f"    ORIG : {s_ori}\n")
        else:
            out.write(f"Tamanos distintos: FIXED={len(d_fix)} vs DVB={len(d_ori)}\n")

print(f"Listo. Revisa {OUT_DIR}/ y {REPORT}")