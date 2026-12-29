/* OpenDGUS_Device · no heap, OS, board initialization or application logic. */
#include "dgus.h"

static uint16_t crc16(const uint8_t *p, uint16_t size)
{
    uint16_t crc = 0xffffu;
    while (size--) {
        crc ^= *p++;
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (uint16_t)((crc >> 1) ^ ((crc & 1u) ? 0xa001u : 0u));
    }
    return crc;
}

static uint16_t be16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

void dgus_init(dgus_t *d, dgus_tx_fn tx, void *port, uint8_t crc)
{
    d->tx = tx;
    d->port = port;
    d->crc = (crc != 0);
    d->used = 0;
}

static int send_frame(dgus_t *d, uint8_t cmd, uint16_t vp, uint32_t value, uint8_t size)
{
    uint8_t frame[12] = {0x5a, 0xa5, 0, cmd, (uint8_t)(vp >> 8), (uint8_t)vp};
    uint16_t n = 6;
    if (!d->tx || size > 4) return -1;
    while (size) {
        --size;
        frame[n++] = (uint8_t)(value >> (size * 8u));
    }
    if (d->crc) {
        uint16_t crc = crc16(frame + 3, (uint16_t)(n - 3));
        frame[n++] = (uint8_t)crc;
        frame[n++] = (uint8_t)(crc >> 8);
    }
    frame[2] = (uint8_t)(n - 3);
    return d->tx(d->port, frame, n);
}

int dgus_write(dgus_t *d, uint16_t vp, uint32_t value, uint8_t words)
{
    if (words == 1 && value > 0xffffu) return -1;
    if ((words != 1 && words != 2) || (uint32_t)vp + words > 65536u) return -1;
    return send_frame(d, 0x82, vp, value, (uint8_t)(words * 2u));
}

int dgus_read(dgus_t *d, uint16_t vp, uint8_t words)
{
    if (!words || words > 125u - d->crc || (uint32_t)vp + words > 65536u) return -1;
    return send_frame(d, 0x83, vp, words, 1);
}

int dgus_page(dgus_t *d, uint16_t page)
{
    return dgus_write(d, 0x0084, 0x5a010000u | page, 2);
}

int dgus_brightness(dgus_t *d, uint8_t percent)
{
    if (percent > 100) return -1;
    return send_frame(d, 0x82, 0x0082, percent, 1);
}

void dgus_reset_rx(dgus_t *d)
{
    d->used = 0;
}

dgus_result_t dgus_feed(dgus_t *d, uint8_t byte, dgus_data_t *out)
{
    if (!d->used && byte != 0x5a) return DGUS_MORE;
    if (d->used == 1 && byte != 0xa5) {
        d->used = (byte == 0x5a);
        return DGUS_MORE;
    }
    d->rx[d->used++] = byte;
    if (d->used < 3 || d->used < 3u + d->rx[2]) return DGUS_MORE;
    d->used = 0;
    uint16_t n = d->rx[2];
    const uint8_t *p = d->rx + 3;
    if (d->crc) {
        if (n < 2) return DGUS_INVALID;
        n -= 2;
        if (crc16(p, n) != (uint16_t)(p[n] | ((uint16_t)p[n + 1] << 8))) return DGUS_INVALID;
    }
    if (n == 3 && p[0] == 0x82 && p[1] == 'O' && p[2] == 'K') return DGUS_ACK;
    if (n < 6 || p[0] != 0x83 || n != 4u + 2u * p[3] || !out) return DGUS_INVALID;
    uint16_t vp = be16(p + 1);
    if ((uint32_t)vp + p[3] > 65536u) return DGUS_INVALID;
    out->vp = vp;
    out->count = p[3];
    out->bytes = p + 4;
    return DGUS_DATA;
}

uint16_t dgus_word(const dgus_data_t *data, uint8_t index)
{
    return index < data->count ? be16(data->bytes + 2u * index) : 0;
}
