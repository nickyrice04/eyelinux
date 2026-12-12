// SPDX-License-Identifier: MIT
// Shared word offsets (uint32). One token, eight routed experts. Down is the
// transpose shape of up and gate so all three planes have identical extents.
#define WIDTH 2048u
#define HIDDEN 512u
#define ACTIVE 8u
#define GROUP 64u
#define DOTS (WIDTH * HIDDEN * ACTIVE)
#define PACKED (DOTS / 4u)
#define PLANE (DOTS / GROUP / 2u)
#define STRIDE (PACKED + 2u * PLANE)
#define UP 0u
#define GATE STRIDE
#define DOWN (2u * STRIDE)
#define ROUTE (3u * STRIDE)
#define MIX (ROUTE + ACTIVE)
#define INPUT (MIX + ACTIVE)
#define TMP_U (INPUT + WIDTH)
#define TMP_G (TMP_U + HIDDEN * ACTIVE)
#define MID (TMP_G + HIDDEN * ACTIVE)
#define TMP_D (MID + HIDDEN * ACTIVE)
#define RESULT (TMP_D + WIDTH * ACTIVE)
#define WORDS (RESULT + WIDTH)

#define OP_UP 0u
#define OP_GATE 1u
#define OP_SILU 2u
#define OP_DOWN 3u
#define OP_WEIGHTED 4u
#define OP_FUSED 5u
#define OP_DOWN_MIX 6u
#define OPERATIONS 7u
