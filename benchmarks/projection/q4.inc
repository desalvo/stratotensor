// SPDX-License-Identifier: EUPL-1.2
// Common body for MSL and GLSL. Each invocation writes one row and token.
// In GGML Q4_K one 256-element block occupies exactly 36 little-endian words.
uint rows = buf[0], blocks = buf[1];
if (index >= rows * buf[2]) return;
uint row = index % rows;
uint position = index / rows;
float total = 0.0;
for (uint blockNo = 0u; blockNo < blocks; ++blockNo) {
    uint base = buf[3] + 36u * (row * blocks + blockNo);
    uint values = buf[4] + (position * blocks + blockNo) * 256u;
    float d = LOW_HALF(buf[base]);
    float m = HIGH_HALF(buf[base]);
    for (uint groupNo = 0u; groupNo < 8u; ++groupNo) {
        uint shift = (groupNo % 4u) * 8u;
        uint a = (buf[base+1u] >> shift) & 255u;
        uint b = (buf[base+2u] >> shift) & 255u;
        uint c = (buf[base+3u] >> shift) & 255u;
        uint scale = groupNo < 4u ? (a & 63u) : ((c & 15u) | ((a >> 6u) << 4u));
        uint bias = groupNo < 4u ? (b & 63u) : ((c >> 4u) | ((b >> 6u) << 4u));
        for (uint lane = 0u; lane < 32u; ++lane) {
            uint word = buf[base + 4u + (groupNo / 2u)*8u + lane / 4u];
            uint code = (word >> ((lane%4u)*8u + (groupNo%2u)*4u)) & 15u;
            float w = d * float(scale * code) - m * float(bias);
            total += w * TO_FLOAT(buf[values + groupNo * 32u + lane]);
        }
    }
}
buf[buf[5]+index] = TO_UINT(total);
