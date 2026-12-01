import os
import re
import struct
import zlib

IN_DIR = "regiones_extraidas"
OUT_DIR = "regiones_parcheadas"
os.makedirs(OUT_DIR, exist_ok=True)

PARCHES_PANEL = [
    (b"m_bPanelDualPort",  b"0"),
    (b"m_wPanelMaxHTotal", b"4500"),
    (b"m_wPanelMinHTotal", b"4300"),
    (b"m_wPanelMaxVTotal", b"2360"),
    (b"m_wPanelVTotal",    b"2260"),
    (b"m_wPanelMinVTotal", b"2160"),
    (b"m_dwPanelMaxDCLK",  b"610"),
    (b"m_dwPanelDCLK",     b"600"),
    (b"m_dwPanelMinDCLK",  b"590"),
    (b"bTIMode",           b"0"),
]

def obtener_rango_tvconfig(hdr_bytes):
    fin_txt = hdr_bytes.find(b"\xff")
    script = hdr_bytes[:fin_txt if fin_txt != -1 else len(hdr_bytes)].decode("latin-1", errors="replace")
    m = re.search(
        r"filepartload\s+\S+\s+\S+\s+(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s*\r?\n\s*mmc erase\.p\s+tvconfig",
        script,
    )
    if not m:
        raise RuntimeError("No se encontro la particion tvconfig en el header")
    return int(m.group(1), 16), int(m.group(2), 16)

def parchear_bin(nombre_archivo):
    src = os.path.join(IN_DIR, nombre_archivo)
    if not os.path.exists(src):
        print(f"[!] Omitido (no existe): {src}")
        return

    base, ext = os.path.splitext(nombre_archivo)
    dst = os.path.join(OUT_DIR, f"{base}_FIXED{ext}")

    with open(src, "rb") as f:
        data = bytearray(f.read())

    sz = len(data)
    cfg_off, cfg_len = obtener_rango_tvconfig(bytes(data[:0x4000]))
    cfg = bytearray(data[cfg_off : cfg_off + cfg_len])

    # Anclar directamente en m_bPanelDualPort = <valor>; dentro de tvconfig
    m_anchor = re.search(rb"m_bPanelDualPort\s*=\s*\d+\s*;", cfg)
    if not m_anchor:
        raise RuntimeError(f"No se encontro m_bPanelDualPort en tvconfig de {nombre_archivo}")

    pnl_start = max(0, m_anchor.start() - 0x400)
    pnl_end = min(len(cfg), m_anchor.start() + 0x4000)
    ventana = bytearray(cfg[pnl_start:pnl_end])

    if b"PNL_72002110YTK_LSC550FN11" not in ventana[:0x600]:
        print(f"  [AVISO] Nombre de panel no visible justo arriba de m_bPanelDualPort en {nombre_archivo}")

    print(f"\n=== Parcheando {nombre_archivo} (tvconfig @ 0x{cfg_off:08X}, panel @ +0x{m_anchor.start():06X}) ===")
    for clave, nuevo_val in PARCHES_PANEL:
        pat = re.compile(rb"(" + re.escape(clave) + rb"\s*=)([^;\r\n]+)(;)")
        m = pat.search(ventana)
        if not m:
            raise RuntimeError(f"No se encontro {clave.decode()} en panel.ini de {nombre_archivo}")
        viejo = m.group(2)
        cand = b" " + nuevo_val
        if len(cand) > len(viejo):
            cand = nuevo_val
        reemplazo = cand.ljust(len(viejo), b" ")
        if len(reemplazo) != len(viejo):
            raise RuntimeError(f"Longitud incompatible para {clave.decode()}: {viejo!r} -> {reemplazo!r}")
        ventana[m.start(2) : m.end(2)] = reemplazo
        print(f"  [OK] {clave.decode():<20}: {viejo.decode().strip():>6} -> {nuevo_val.decode()}")

    cfg[pnl_start:pnl_end] = ventana
    data[cfg_off : cfg_off + cfg_len] = cfg

    # Recalcular CRC1 (header) y CRC2 (XGIMI: 0 .. sz-20)
    crc1 = zlib.crc32(data[:0x4000]) & 0xFFFFFFFF
    struct.pack_into("<I", data, sz - 24, crc1)
    crc2 = zlib.crc32(data[: sz - 20]) & 0xFFFFFFFF
    struct.pack_into("<I", data, sz - 20, crc2)

    with open(dst, "wb") as f:
        f.write(data)

    # Verificacion final leyendo el archivo escrito
    with open(dst, "rb") as f:
        chk = f.read()
    c1_v = zlib.crc32(chk[:0x4000]) & 0xFFFFFFFF
    c2_v = zlib.crc32(chk[: len(chk) - 20]) & 0xFFFFFFFF
    c1_f, c2_f = struct.unpack_from("<II", chk, len(chk) - 24)
    if c1_v != c1_f or c2_v != c2_f:
        raise RuntimeError(f"Fallo de verificacion CRC en {dst}")

    print(f"  [VERIFICADO] {dst} ({len(chk):,} B) | CRC1=0x{c1_v:08X} | CRC2=0x{c2_v:08X}")

for fname in ["MacanUpgrade_isdb.bin", "MacanUpgrade_dvb.bin", "MacanUpgrade_atsc.bin"]:
    parchear_bin(fname)