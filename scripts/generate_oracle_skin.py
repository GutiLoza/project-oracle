#!/usr/bin/env python3
"""Deterministic zero-dependency 64x64 Minecraft Java skin generator for Oracle.

Generates:
  - configs/skins/oracle-goth-clown-v1.png (Slim / Alex 3px-arm 64x64 RGBA skin)
  - Optional crisp pixel-art character sheet preview PNG (--preview <path>)
"""

from __future__ import annotations

import argparse
from pathlib import Path
import struct
import zlib

RGBA = tuple[int, int, int, int]
TRANSPARENT: RGBA = (0, 0, 0, 0)


def hex_rgba(code: str, alpha: int = 255) -> RGBA:
    raw = code.lstrip("#")
    if len(raw) != 6:
        raise ValueError(f"Expected 6-digit hex color, got {code!r}")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16), alpha)


def encode_png(width: int, height: int, pixels: list[list[RGBA]]) -> bytes:
    """Encode a 2D RGBA pixel array as a standard 8-bit RGBA PNG using stdlib only."""
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        row = pixels[y]
        for x in range(width):
            r, g, b, a = row[x]
            raw_rows.extend((r, g, b, a))

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


# Slim (Alex, 3px arms) 64x64 UV box definitions: (u0, v0, w, h, d, is_outer)
SLIM_BOXES: dict[str, tuple[int, int, int, int, int, bool]] = {
    "head": (0, 0, 8, 8, 8, False),
    "hat": (32, 0, 8, 8, 8, True),
    "body": (16, 16, 8, 12, 4, False),
    "jacket": (16, 32, 8, 12, 4, True),
    "right_arm": (40, 16, 3, 12, 4, False),
    "right_sleeve": (40, 32, 3, 12, 4, True),
    "left_arm": (32, 48, 3, 12, 4, False),
    "left_sleeve": (48, 48, 3, 12, 4, True),
    "right_leg": (0, 16, 4, 12, 4, False),
    "right_pants": (0, 32, 4, 12, 4, True),
    "left_leg": (16, 48, 4, 12, 4, False),
    "left_pants": (0, 48, 4, 12, 4, True),
}


def face_rect(box_name: str, face: str) -> tuple[int, int, int, int]:
    """Return (u, v, width, height) in the 64x64 UV map for a given box face."""
    u0, v0, w, h, d, _ = SLIM_BOXES[box_name]
    if face == "top":
        return (u0 + d, v0, w, d)
    if face == "bottom":
        return (u0 + d + w, v0, w, d)
    if face == "right":
        return (u0, v0 + d, d, h)
    if face == "front":
        return (u0 + d, v0 + d, w, h)
    if face == "left":
        return (u0 + d + w, v0 + d, d, h)
    if face == "back":
        return (u0 + 2 * d + w, v0 + d, w, h)
    raise ValueError(f"Unknown face {face!r}")


class SkinCanvas:
    def __init__(self) -> None:
        self.pixels: list[list[RGBA]] = [
            [TRANSPARENT for _ in range(64)] for _ in range(64)
        ]

    def paint_grid(
        self,
        box_name: str,
        face: str,
        rows: list[str],
        palette: dict[str, RGBA],
    ) -> None:
        u, v, fw, fh = face_rect(box_name, face)
        if len(rows) != fh:
            raise ValueError(
                f"{box_name}.{face}: expected {fh} rows, got {len(rows)}"
            )
        for dy, row_str in enumerate(rows):
            tokens = row_str.split()
            if len(tokens) != fw:
                raise ValueError(
                    f"{box_name}.{face} row {dy}: expected {fw} tokens, got {len(tokens)} ({row_str!r})"
                )
            for dx, tok in enumerate(tokens):
                if tok not in palette:
                    raise KeyError(f"Unknown token {tok!r} in {box_name}.{face}")
                self.pixels[v + dy][u + dx] = palette[tok]

    def validate(self) -> None:
        """Ensure all inner-box faces are strictly opaque and outer cutouts valid."""
        for box_name, (_, _, _, _, _, is_outer) in SLIM_BOXES.items():
            if is_outer:
                continue
            for face in ("top", "bottom", "right", "front", "left", "back"):
                u, v, fw, fh = face_rect(box_name, face)
                for dy in range(fh):
                    for dx in range(fw):
                        if self.pixels[v + dy][u + dx][3] != 255:
                            raise AssertionError(
                                f"Inner pixel {box_name}.{face} ({dx},{dy}) is not opaque"
                            )


def apply_face_style(
    skin: SkinCanvas,
    pal: dict[str, RGBA],
    face_style: str,
) -> None:
    """Paint head.front and hat.front for the chosen face preset."""
    if face_style == "winged":
        # Option A: Winged Goth Clown — dramatic winged goth lashes visible on open
        # porcelain temples, obsidian eyes, isolated round cherry nose & warm blush.
        head_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H0 H2 H3 H1 H1 H3 H2 H0",
            "H1 H2 S2 S1 S0 S2 H2 H1",
            "S2 EL EL S0 S0 EL EL S2",
            "S1 EW EP S0 S0 EP EW S1",
            "S2 B2 S1 N0 N1 S1 B2 S2",
            "S2 S1 S1 S0 S1 S1 S1 S2",
            "S3 S2 S1 S2 S2 S1 S2 S3",
        ]
        hat_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H1 H2 H3 .. .. H3 H2 H1",
            "H1 .. .. .. .. .. .. H1",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. N0 N1 .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
        ]
    elif face_style == "kawaii":
        # Option B: Kawaii Blush — lowered chibi 2x2 amethyst eyes, cherry nose
        # nestled between eyes, soft double-blush outer cheeks, dainty short chin.
        head_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H0 H1 H3 H2 H2 H3 H1 H0",
            "H1 H2 S2 S1 S0 S2 H2 H1",
            "H1 S1 S0 S0 S0 S0 S1 H1",
            "S2 EL EP S0 S0 EP EL S2",
            "BL EW EI N0 N1 EI EW BL",
            "S2 BL S1 S0 S1 S1 BL S2",
            "S3 S2 S1 S1 S1 S1 S2 S3",
        ]
        hat_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H1 H2 H3 H1 H1 H3 H2 H1",
            "H1 .. .. .. .. .. .. H1",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. N0 N1 .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
        ]
    elif face_style == "pierrot":
        # Option C: Classic Pierrot Doll — vertical diamond clown eye points above
        # and below 1x2 dark doll eyes, cherry button nose, pastel pink cheeks.
        head_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H0 H2 H3 H1 H1 H3 H2 H0",
            "H1 S2 MK S1 S0 MK S2 H1",
            "S2 S1 EP S0 S0 EP S1 S2",
            "S2 S1 ES S0 S0 ES S1 S2",
            "S2 BL MK N0 N1 MK BL S2",
            "S2 S1 S1 S0 S1 S1 S1 S2",
            "S3 S2 S1 S2 S2 S1 S2 S3",
        ]
        hat_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H1 H2 H3 .. .. H3 H2 H1",
            "H1 .. .. .. .. .. .. H1",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. N0 N1 .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
        ]
    elif face_style == "monochrome":
        # Option D: Monochrome Goth Jester — dark obsidian-crimson Pierrot eyes with
        # goth under-eye diamond points & soft rosy blush (no bright red ball nose).
        head_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H0 H2 H3 H1 H1 H3 H2 H0",
            "H1 H2 S2 S1 S0 S2 H2 H1",
            "S2 EL EL S0 S0 EL EL S2",
            "S1 EW R1 S0 S0 R1 EW S1",
            "S2 BL DM S1 NS DM BL S2",
            "S2 S1 S1 S0 S1 S1 S1 S2",
            "S3 S2 S1 S2 S2 S1 S2 S3",
        ]
        hat_front = [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H1 H2 H3 .. .. H3 H2 H1",
            "H1 .. .. .. .. .. .. H1",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
        ]
    else:
        raise ValueError(f"Unknown face_style {face_style!r}")

    skin.paint_grid("head", "front", head_front, pal)
    skin.paint_grid("hat", "front", hat_front, pal)


def build_goth_clown_v1(face_style: str = "kawaii") -> SkinCanvas:
    pal: dict[str, RGBA] = {
        "..": TRANSPARENT,
        # Porcelain clown makeup & shading
        "S0": hex_rgba("#FAF7FC"),  # bright porcelain highlight
        "S1": hex_rgba("#F0EAF6"),  # main porcelain base
        "S2": hex_rgba("#DFD5EC"),  # soft lavender-porcelain contour
        "S3": hex_rgba("#C8BBD9"),  # deeper neck / chin shadow
        # Cute clown face accents
        "BL": hex_rgba("#F5A6BE"),  # soft pastel rosy cheek blush
        "B2": hex_rgba("#F08AA8"),  # warm rosy cheek blush
        "N0": hex_rgba("#F53D62"),  # cute cherry clown nose highlight
        "N1": hex_rgba("#D6284C"),  # cute cherry clown nose shadow
        "NS": hex_rgba("#F387A0"),  # soft rosy nose tint
        "MK": hex_rgba("#7E63A1"),  # soft goth-plum pierrot teardrop eye mark
        "DM": hex_rgba("#322246"),  # dark goth pierrot diamond mark
        "LP": hex_rgba("#5C233E"),  # subtle goth berry doll lip
        "EW": hex_rgba("#FFFFFF"),  # crisp white eye highlight
        "EI": hex_rgba("#7B5FB8"),  # cool amethyst-violet lower iris
        "ES": hex_rgba("#4A396B"),  # dark slate-violet lower pupil
        "EP": hex_rgba("#221736"),  # deep obsidian-violet upper pupil
        "EL": hex_rgba("#140E1C"),  # thick goth winged upper eyelash
        # Gothic charcoal-black hair with soft plum sheen
        "H0": hex_rgba("#110E18"),  # deepest hair shadow
        "H1": hex_rgba("#1B1625"),  # main jet-goth hair
        "H2": hex_rgba("#292238"),  # mid charcoal-plum strand
        "H3": hex_rgba("#3E3354"),  # plum hair shine highlight
        # Crimson ribbons & pom-pom buttons
        "R0": hex_rgba("#E63B5F"),  # bright crimson highlight
        "R1": hex_rgba("#AE2141"),  # crimson base
        "R2": hex_rgba("#73132A"),  # dark crimson fold
        # Antique white pierrot ruffle collar & lace cuffs
        "W0": hex_rgba("#F6F2FA"),  # bright lace highlight
        "W1": hex_rgba("#DFD7EA"),  # antique white midtone
        "W2": hex_rgba("#B6ABC8"),  # ruffle pleat shadow
        # Gothic velvet dress, corset, stripes & chunky boots
        "G0": hex_rgba("#0D0B13"),  # boot sole / leather belt / deep outline
        "G1": hex_rgba("#16131F"),  # dark velvet fold
        "G2": hex_rgba("#221D2F"),  # main gothic velvet black
        "G3": hex_rgba("#322B45"),  # velvet highlight / sheer goth tights
        "G4": hex_rgba("#433A5B"),  # lighter sheer goth tights highlight
        "SV": hex_rgba("#D6CFE3"),  # antique silver buckle / boot hardware
    }

    skin = SkinCanvas()

    # =========================================================================
    # 1. HEAD (Inner 8x8x8) - Cute Porcelain Clown Face + Jet-Plum Goth Hair
    # =========================================================================
    apply_face_style(skin, pal, face_style)
    skin.paint_grid(
        "head",
        "right",  # Character's right side: px=0 is back, px=7 is front
        [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H1 H2 H3 H2 H3 H2 H1 H0",
            "H1 H2 R1 R0 H1 H1 H2 H1",
            "H0 R2 R1 R1 H0 H1 S2 H1",
            "H1 H2 R2 H0 H1 S2 S1 H0",
            "H1 H2 H1 H1 H0 S2 S1 H0",
            "H0 H1 H2 H1 H0 S3 S2 S3",
            "H0 H0 H1 H0 S3 S3 S2 S3",
        ],
        pal,
    )
    skin.paint_grid(
        "head",
        "left",  # Character's left side: px=0 is front, px=7 is back
        [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H0 H1 H2 H3 H2 H3 H2 H1",
            "H1 H2 H1 H1 R0 R1 H2 H1",
            "H1 S2 H1 H0 R1 R1 R2 H0",
            "H0 S1 S2 H1 H0 R2 H2 H1",
            "H0 S1 S2 H0 H1 H1 H2 H1",
            "S3 S2 S3 H0 H1 H2 H1 H0",
            "S3 S2 S3 S3 H0 H1 H0 H0",
        ],
        pal,
    )
    skin.paint_grid(
        "head",
        "back",
        [
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H1 H2 H3 H2 H2 H3 H2 H1",
            "H1 H2 H1 H1 H1 H1 H2 H1",
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H1 H2 H1 H0 H0 H1 H2 H1",
            "H1 H1 H2 H1 H1 H2 H1 H1",
            "H0 H1 H1 H0 H0 H1 H1 H0",
        ],
        pal,
    )
    skin.paint_grid(
        "head",
        "top",
        [
            "H0 H1 H1 H0 H0 H1 H1 H0",
            "H1 H2 H2 H1 H1 H2 H2 H1",
            "H1 H2 H3 H1 H1 H3 H2 H1",
            "H1 H1 H2 H0 H0 H2 H1 H1",
            "H1 H2 H2 H0 H0 H2 H2 H1",
            "H1 H2 H3 H1 H1 H3 H2 H1",
            "H0 H1 H2 H1 H1 H2 H1 H0",
            "H0 H1 H1 H1 H1 H1 H1 H0",
        ],
        pal,
    )
    skin.paint_grid(
        "head",
        "bottom",
        [
            "H0 H0 H1 H1 H1 H1 H0 H0",
            "H0 H1 S3 S3 S3 S3 H1 H0",
            "H0 S3 S3 S2 S2 S3 S3 H0",
            "S3 S3 S2 S2 S2 S2 S3 S3",
            "S3 S3 S2 S2 S2 S2 S3 S3",
            "S3 S2 S2 S1 S1 S2 S2 S3",
            "S3 S2 S1 S1 S1 S1 S2 S3",
            "S3 S3 S2 S2 S2 S2 S3 S3",
        ],
        pal,
    )

    # =========================================================================
    # 2. HAT (Outer 8x8x8) - 3D Blunt Goth Bangs, Twin Buns & 3D Nose (front set by apply_face_style)
    # =========================================================================
    skin.paint_grid(
        "hat",
        "right",  # px=0 back, px=7 front: 3D goth bun + crimson bow + hime side-lock
        [
            "H0 H1 H2 R1 G1 W1 G1 H0",
            "H1 H3 H2 R0 R1 .. .. H1",
            "H1 H2 H1 R2 R1 .. .. H1",
            "H0 H1 H0 .. R2 .. .. H2",
            "H1 H0 .. .. .. .. .. H1",
            "H0 .. .. .. .. .. .. H0",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
        ],
        pal,
    )
    skin.paint_grid(
        "hat",
        "left",  # px=0 front, px=7 back: mirror of right
        [
            "H0 G1 W1 G1 R1 H2 H1 H0",
            "H1 .. .. R1 R0 H2 H3 H1",
            "H1 .. .. R1 R2 H1 H2 H1",
            "H2 .. .. R2 .. H0 H1 H0",
            "H1 .. .. .. .. .. H0 H1",
            "H0 .. .. .. .. .. .. H0",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
        ],
        pal,
    )
    skin.paint_grid(
        "hat",
        "back",  # Twin buns + hanging twin tails & crimson ribbon bows
        [
            "H1 H2 .. .. .. .. H2 H1",
            "H2 H3 R1 .. .. R1 H3 H2",
            "H1 R0 R1 .. .. R1 R0 H1",
            "H1 H2 R2 .. .. R2 H2 H1",
            "H1 H2 .. .. .. .. H2 H1",
            "H0 H1 .. .. .. .. H1 H0",
            "H1 H0 .. .. .. .. H0 H1",
            "H0 .. .. .. .. .. .. H0",
        ],
        pal,
    )
    skin.paint_grid(
        "hat",
        "top",
        [
            "H1 H2 .. .. .. .. H2 H1",
            "H2 H1 .. .. .. .. H1 H2",
            "R1 .. .. .. .. .. .. R1",
            ".. .. W2 G1 G1 W2 .. ..",
            ".. W1 G1 W0 W0 G1 W1 ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
        ],
        pal,
    )
    skin.paint_grid(
        "hat",
        "bottom",
        [".. " * 7 + ".." for _ in range(8)],
        pal,
    )

    # =========================================================================
    # 3. BODY (Inner 8x12x4) - Goth Pierrot Corset Dress & Pom-Pom Buttons
    # =========================================================================
    skin.paint_grid(
        "body",
        "front",
        [
            "G1 W1 S2 S1 S1 S2 W1 G1",
            "W0 W2 W0 W1 W1 W0 W2 W0",
            "G2 W1 G1 W0 W0 G1 W1 G2",
            "G1 G2 G1 W1 W0 G1 G2 G1",
            "G2 G3 G1 R0 R1 G1 G3 G2",
            "G2 G2 G1 W0 W1 G1 G2 G2",
            "G1 G2 G1 W1 W0 G1 G2 G1",
            "G2 G3 G1 R0 R1 G1 G3 G2",
            "G1 G2 G1 W2 W1 G1 G2 G1",
            "G0 G0 G1 SV SV G1 G0 G0",
            "G2 G1 G3 G2 G2 G3 G1 G2",
            "G1 W1 G1 W0 W0 G1 W1 G1",
        ],
        pal,
    )
    skin.paint_grid(
        "body",
        "back",
        [
            "G1 W1 G1 G2 G2 G1 W1 G1",
            "W0 W2 W0 W1 W1 W0 W2 W0",
            "G2 W1 G2 G1 G1 G2 W1 G2",
            "G1 G2 G3 G1 G1 G3 G2 G1",
            "G2 G2 G1 W2 W2 G1 G2 G2",
            "G2 G3 G1 G2 G2 G1 G3 G2",
            "G1 G2 G1 W2 W2 G1 G2 G1",
            "G2 G2 G3 G1 G1 G3 G2 G2",
            "G1 G2 G1 G2 G2 G1 G2 G1",
            "G0 G0 R2 R1 R1 R2 G0 G0",
            "G2 G1 R1 G2 G2 R1 G1 G2",
            "G1 W1 G1 W0 W0 G1 W1 G1",
        ],
        pal,
    )
    side_torso = [
        "G1 W1 W2 G1",
        "W0 W2 W0 W2",
        "G2 G1 G2 G1",
        "G1 G2 G3 G2",
        "G2 G3 G2 G1",
        "G2 G1 G2 G2",
        "G1 G2 G3 G1",
        "G2 G3 G2 G2",
        "G1 G2 G1 G2",
        "G0 G0 G0 G0",
        "G2 G3 G1 G2",
        "G1 W0 G1 W1",
    ]
    skin.paint_grid("body", "right", side_torso, pal)
    skin.paint_grid("body", "left", side_torso, pal)
    skin.paint_grid(
        "body",
        "top",
        [
            "G1 W1 W1 W1 W1 W1 W1 G1",
            "W1 S3 S2 S2 S2 S2 S3 W1",
            "W1 S2 S1 S1 S1 S1 S2 W1",
            "G1 W1 S2 S1 S1 S2 W1 G1",
        ],
        pal,
    )
    skin.paint_grid(
        "body",
        "bottom",
        [
            "G1 G2 G1 G2 G2 G1 G2 G1",
            "G2 G1 G2 G1 G1 G2 G1 G2",
            "G2 G1 G2 G1 G1 G2 G1 G2",
            "G1 G2 G1 G2 G2 G1 G2 G1",
        ],
        pal,
    )

    # =========================================================================
    # 4. JACKET (Outer 8x12x4) - 3D Pierrot Ruffle Collar & Flared Goth Skirt
    # =========================================================================
    skin.paint_grid(
        "jacket",
        "front",
        [
            "W0 W2 W0 .. .. W0 W2 W0",
            "G1 W0 G1 W0 W0 G1 W0 G1",
            ".. G1 .. .. .. .. G1 ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            "G0 .. .. .. .. .. .. G0",
            "G2 G1 G3 R1 R0 G3 G1 G2",
            "W0 G1 W1 G1 G1 W1 G1 W0",
        ],
        pal,
    )
    skin.paint_grid(
        "jacket",
        "back",
        [
            "W0 W2 W0 W2 W2 W0 W2 W0",
            "G1 W0 G1 W0 W0 G1 W0 G1",
            ".. G1 .. G1 G1 .. G1 ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            ".. .. .. .. .. .. .. ..",
            "G0 .. R1 R0 R0 R1 .. G0",
            "G2 R1 G2 R2 R2 G2 R1 G2",
            "W0 G1 W1 G1 G1 W1 G1 W0",
        ],
        pal,
    )
    jacket_side = [
        "W0 W2 W0 W2",
        "G1 W0 G1 W0",
        ".. G1 .. G1",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        "G0 .. .. G0",
        "G2 G3 G1 G2",
        "W1 G1 W0 G1",
    ]
    skin.paint_grid("jacket", "right", jacket_side, pal)
    skin.paint_grid("jacket", "left", jacket_side, pal)
    skin.paint_grid(
        "jacket",
        "top",
        [
            "W0 W2 W0 W2 W2 W0 W2 W0",
            "W2 .. .. .. .. .. .. W2",
            "W0 .. .. .. .. .. .. W0",
            "W2 W0 .. .. .. .. W0 W2",
        ],
        pal,
    )
    skin.paint_grid(
        "jacket",
        "bottom",
        [".. " * 7 + ".." for _ in range(4)],
        pal,
    )

    # =========================================================================
    # 5. ARMS (Slim 3x12x4) - Asymmetric Goth Clown Puff/Striped Sleeves & Cuffs
    #    Right arm: monochrome goth-jester stripes + fingerless lace glove
    #    Left arm: dark velvet puff sleeve with harlequin diamond + lace glove
    # =========================================================================
    skin.paint_grid(
        "right_arm",
        "front",
        [
            "G2 G3 G1",
            "G1 G2 G1",
            "W1 W0 W2",
            "G1 G2 G1",
            "W1 W0 W2",
            "G1 G2 G1",
            "W1 W0 W2",
            "G1 G2 G1",
            "W0 W1 W2",
            "G1 R1 G1",
            "G2 G1 G2",
            "S1 S0 S2",
        ],
        pal,
    )
    skin.paint_grid(
        "right_arm",
        "back",
        [
            "G1 G2 G2",
            "G1 G2 G1",
            "W2 W1 W1",
            "G1 G2 G1",
            "W2 W1 W1",
            "G1 G2 G1",
            "W2 W1 W1",
            "G1 G2 G1",
            "W2 W1 W0",
            "G1 R2 G1",
            "G2 G1 G2",
            "S2 S1 S1",
        ],
        pal,
    )
    right_arm_side = [
        "G1 G2 G3 G1",
        "G1 G2 G2 G1",
        "W2 W1 W0 W2",
        "G1 G2 G2 G1",
        "W2 W1 W0 W2",
        "G1 G2 G2 G1",
        "W2 W1 W0 W2",
        "G1 G2 G2 G1",
        "W2 W0 W1 W2",
        "G1 R1 R1 G1",
        "G1 G2 G2 G1",
        "S2 S1 S0 S2",
    ]
    skin.paint_grid("right_arm", "right", right_arm_side, pal)
    skin.paint_grid("right_arm", "left", right_arm_side, pal)
    skin.paint_grid(
        "right_arm",
        "top",
        ["G1 G2 G1", "G2 G3 G2", "G2 G3 G2", "G1 G2 G1"],
        pal,
    )
    skin.paint_grid(
        "right_arm",
        "bottom",
        ["S2 S1 S2", "S1 S0 S1", "S1 S0 S1", "S2 S1 S2"],
        pal,
    )

    # Left arm: velvet sleeve with crimson harlequin diamond
    skin.paint_grid(
        "left_arm",
        "front",
        [
            "G1 G3 G2",
            "G2 G3 G1",
            "G1 G2 G2",
            "G2 R0 G2",
            "R1 W0 R1",
            "G2 R1 G2",
            "G1 G2 G3",
            "G2 G1 G2",
            "W2 W1 W0",
            "G1 R1 G1",
            "G2 G1 G2",
            "S2 S0 S1",
        ],
        pal,
    )
    skin.paint_grid(
        "left_arm",
        "back",
        [
            "G2 G2 G1",
            "G1 G2 G2",
            "G2 G3 G1",
            "G1 G2 G2",
            "G2 G3 G1",
            "G1 G2 G2",
            "G2 G1 G2",
            "G1 G2 G1",
            "W0 W1 W2",
            "G1 R2 G1",
            "G2 G1 G2",
            "S1 S1 S2",
        ],
        pal,
    )
    left_arm_side = [
        "G1 G3 G2 G1",
        "G2 G3 G2 G1",
        "G1 G2 G3 G2",
        "G2 G1 R1 G2",
        "G1 R1 W1 R1",
        "G2 G1 R2 G2",
        "G1 G2 G3 G1",
        "G2 G1 G2 G1",
        "W2 W1 W0 W2",
        "G1 R1 R1 G1",
        "G1 G2 G2 G1",
        "S2 S0 S1 S2",
    ]
    skin.paint_grid("left_arm", "left", left_arm_side, pal)
    skin.paint_grid("left_arm", "right", left_arm_side, pal)
    skin.paint_grid(
        "left_arm",
        "top",
        ["G1 G2 G1", "G2 G3 G2", "G2 G3 G2", "G1 G2 G1"],
        pal,
    )
    skin.paint_grid(
        "left_arm",
        "bottom",
        ["S2 S1 S2", "S1 S0 S1", "S1 S0 S1", "S2 S1 S2"],
        pal,
    )

    # Outer Sleeves (3D shoulder puff + 3D ruffled pierrot wrist cuffs)
    sleeve_3px = [
        "G2 G3 G2",
        "W1 G1 W1",
        ".. .. ..",
        ".. .. ..",
        ".. .. ..",
        ".. .. ..",
        ".. .. ..",
        ".. .. ..",
        "W0 W2 W0",
        "G1 W0 G1",
        ".. .. ..",
        ".. .. ..",
    ]
    sleeve_4px = [
        "G1 G3 G2 G1",
        "W1 G1 W1 G1",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        "W0 W2 W0 W2",
        "G1 W0 G1 W0",
        ".. .. .. ..",
        ".. .. .. ..",
    ]
    for slv in ("right_sleeve", "left_sleeve"):
        skin.paint_grid(slv, "front", sleeve_3px, pal)
        skin.paint_grid(slv, "back", sleeve_3px, pal)
        skin.paint_grid(slv, "right", sleeve_4px, pal)
        skin.paint_grid(slv, "left", sleeve_4px, pal)
        skin.paint_grid(
            slv,
            "top",
            ["G1 G2 G1", "G2 .. G2", "G2 .. G2", "G1 G2 G1"],
            pal,
        )
        skin.paint_grid(slv, "bottom", [".. .. .." for _ in range(4)], pal)

    # =========================================================================
    # 6. LEGS (4x12x4) - Skirt Hem, Asymmetric Goth Clown Tights & Platform Boots
    #    Right leg: sheer dark plum tights + chunky goth buckle boot
    #    Left leg: black & antique-white striped clown stocking + chunky boot
    # =========================================================================
    skin.paint_grid(
        "right_leg",
        "front",
        [
            "G1 G2 G3 G1",
            "W1 G1 W0 G1",
            "G3 G4 G4 G3",
            "G3 G4 R0 G3",
            "G3 R1 W0 R1",
            "G3 G4 R1 G3",
            "G2 G3 G3 G2",
            "G1 SV SV G1",
            "G1 G2 G3 G1",
            "G1 SV G2 G1",
            "G1 G2 G1 G1",
            "G0 G0 G0 G0",
        ],
        pal,
    )
    skin.paint_grid(
        "right_leg",
        "back",
        [
            "G1 G2 G2 G1",
            "W1 G1 W1 G1",
            "G2 G3 G3 G2",
            "G2 G3 G4 G2",
            "G2 G3 G3 G2",
            "G2 G3 G3 G2",
            "G1 G2 G2 G1",
            "G1 G0 G0 G1",
            "G1 G2 G2 G1",
            "G1 G1 G2 G1",
            "G1 G1 G1 G1",
            "G0 G0 G0 G0",
        ],
        pal,
    )
    right_leg_side = [
        "G1 G2 G3 G1",
        "G1 W1 G1 W0",
        "G2 G3 G4 G3",
        "G2 G3 G4 G3",
        "G2 G3 G4 G3",
        "G2 G3 G3 G2",
        "G1 G2 G3 G2",
        "G1 G0 SV G1",
        "G1 G2 G2 G1",
        "G1 G1 SV G1",
        "G1 G2 G1 G1",
        "G0 G0 G0 G0",
    ]
    skin.paint_grid("right_leg", "right", right_leg_side, pal)
    skin.paint_grid("right_leg", "left", right_leg_side, pal)
    skin.paint_grid(
        "right_leg",
        "top",
        ["G1 G2 G2 G1", "G2 G2 G2 G2", "G2 G2 G2 G2", "G1 G2 G2 G1"],
        pal,
    )
    skin.paint_grid(
        "right_leg",
        "bottom",
        ["G0 G0 G0 G0", "G0 G1 G1 G0", "G0 G1 G1 G0", "G0 G0 G0 G0"],
        pal,
    )

    # Left leg: cute striped goth-clown stocking + platform boot
    skin.paint_grid(
        "left_leg",
        "front",
        [
            "G1 G3 G2 G1",
            "G1 W0 G1 W1",
            "W1 W0 W0 W2",
            "G1 G2 G3 G1",
            "W1 W0 W0 W2",
            "G1 G2 G3 G1",
            "W2 W1 W1 W2",
            "G1 SV SV G1",
            "G1 G3 G2 G1",
            "G1 G2 SV G1",
            "G1 G1 G2 G1",
            "G0 G0 G0 G0",
        ],
        pal,
    )
    skin.paint_grid(
        "left_leg",
        "back",
        [
            "G1 G2 G2 G1",
            "G1 W1 G1 W1",
            "W2 W1 W1 W2",
            "G1 G2 G2 G1",
            "W2 W1 W1 W2",
            "G1 G2 G2 G1",
            "W2 W1 W1 W2",
            "G1 G0 G0 G1",
            "G1 G2 G2 G1",
            "G1 G2 G1 G1",
            "G1 G1 G1 G1",
            "G0 G0 G0 G0",
        ],
        pal,
    )
    left_leg_side = [
        "G1 G3 G2 G1",
        "W0 G1 W1 G1",
        "W2 W0 W1 W2",
        "G1 G3 G2 G1",
        "W2 W0 W1 W2",
        "G1 G3 G2 G1",
        "W2 W1 W1 W2",
        "G1 SV G0 G1",
        "G1 G2 G2 G1",
        "G1 SV G1 G1",
        "G1 G1 G2 G1",
        "G0 G0 G0 G0",
    ]
    skin.paint_grid("left_leg", "left", left_leg_side, pal)
    skin.paint_grid("left_leg", "right", left_leg_side, pal)
    skin.paint_grid(
        "left_leg",
        "top",
        ["G1 G2 G2 G1", "G2 G2 G2 G2", "G2 G2 G2 G2", "G1 G2 G2 G1"],
        pal,
    )
    skin.paint_grid(
        "left_leg",
        "bottom",
        ["G0 G0 G0 G0", "G0 G1 G1 G0", "G0 G1 G1 G0", "G0 G0 G0 G0"],
        pal,
    )

    # Outer Pants (3D ruffled skirt lace fringe at top + 3D chunky platform boot cuffs)
    pants_overlay = [
        "G2 W1 G2 W0",
        ".. W0 .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        ".. .. .. ..",
        "G1 SV SV G1",
        "G0 .. .. G0",
        ".. .. .. ..",
        "G0 G1 G1 G0",
        "G0 G0 G0 G0",
    ]
    for pnt in ("right_pants", "left_pants"):
        for f in ("front", "back", "right", "left"):
            skin.paint_grid(pnt, f, pants_overlay, pal)
        skin.paint_grid(pnt, "top", [".. .. .. .." for _ in range(4)], pal)
        skin.paint_grid(pnt, "bottom", [".. .. .. .." for _ in range(4)], pal)

    skin.validate()
    return skin


def render_preview_sheet(skin: SkinCanvas, scale: int = 10) -> tuple[int, int, list[list[RGBA]]]:
    """Render Front, Side, and Back 2D composite views at `scale` for visual QA."""
    sheet_w = 56
    sheet_h = 38
    bg = hex_rgba("#1E1B29")
    card = hex_rgba("#292438")
    canvas: list[list[RGBA]] = [[bg for _ in range(sheet_w)] for _ in range(sheet_h)]

    for y in range(2, sheet_h - 2):
        for x in range(2, sheet_w - 2):
            canvas[y][x] = card

    def blit_face(box: str, face: str, dst_x: int, dst_y: int) -> None:
        u, v, fw, fh = face_rect(box, face)
        for dy in range(fh):
            for dx in range(fw):
                px = skin.pixels[v + dy][u + dx]
                if px[3] > 0:
                    canvas[dst_y + dy][dst_x + dx] = px

    # 1. FRONT VIEW (centered around x=7..21, y=3..35)
    fx = 10  # body x=10..17 (w=8)
    fy = 3
    blit_face("head", "front", fx, fy)
    blit_face("hat", "front", fx, fy)
    blit_face("body", "front", fx, fy + 8)
    blit_face("jacket", "front", fx, fy + 8)
    blit_face("right_arm", "front", fx - 3, fy + 8)
    blit_face("right_sleeve", "front", fx - 3, fy + 8)
    blit_face("left_arm", "front", fx + 8, fy + 8)
    blit_face("left_sleeve", "front", fx + 8, fy + 8)
    blit_face("right_leg", "front", fx, fy + 20)
    blit_face("right_pants", "front", fx, fy + 20)
    blit_face("left_leg", "front", fx + 4, fy + 20)
    blit_face("left_pants", "front", fx + 4, fy + 20)

    # 2. RIGHT PROFILE VIEW (x=25..33)
    sx = 26
    blit_face("head", "right", sx, fy)
    blit_face("hat", "right", sx, fy)
    blit_face("body", "right", sx + 2, fy + 8)
    blit_face("jacket", "right", sx + 2, fy + 8)
    blit_face("right_arm", "right", sx + 2, fy + 8)
    blit_face("right_sleeve", "right", sx + 2, fy + 8)
    blit_face("right_leg", "right", sx + 2, fy + 20)
    blit_face("right_pants", "right", sx + 2, fy + 20)

    # 3. BACK VIEW (x=38..52)
    bx = 40
    blit_face("head", "back", bx, fy)
    blit_face("hat", "back", bx, fy)
    blit_face("body", "back", bx, fy + 8)
    blit_face("jacket", "back", bx, fy + 8)
    # Looking from the back, Left Arm is on viewer's left, Right Arm on viewer's right
    blit_face("left_arm", "back", bx - 3, fy + 8)
    blit_face("left_sleeve", "back", bx - 3, fy + 8)
    blit_face("right_arm", "back", bx + 8, fy + 8)
    blit_face("right_sleeve", "back", bx + 8, fy + 8)
    blit_face("left_leg", "back", bx, fy + 20)
    blit_face("left_pants", "back", bx, fy + 20)
    blit_face("right_leg", "back", bx + 4, fy + 20)
    blit_face("right_pants", "back", bx + 4, fy + 20)

    scaled_w = sheet_w * scale
    scaled_h = sheet_h * scale
    scaled: list[list[RGBA]] = [
        [canvas[y // scale][x // scale] for x in range(scaled_w)]
        for y in range(scaled_h)
    ]
    return scaled_w, scaled_h, scaled


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("configs/skins/oracle-goth-clown.png"),
        help="Output path for the 64x64 Minecraft Java skin PNG",
    )
    parser.add_argument(
        "--face",
        choices=("winged", "kawaii", "pierrot", "monochrome"),
        default="kawaii",
        help="Cute goth clown face preset to apply",
    )
    parser.add_argument(
        "--preview",
        type=Path,
        default=None,
        help="Optional output path for upscaled Front/Side/Back preview PNG",
    )
    args = parser.parse_args()

    skin = build_goth_clown_v1(face_style=args.face)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(encode_png(64, 64, skin.pixels))

    if args.preview is not None:
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        pw, ph, ppx = render_preview_sheet(skin, scale=12)
        args.preview.write_bytes(encode_png(pw, ph, ppx))


if __name__ == "__main__":
    main()
