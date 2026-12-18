// OpenDGUS STM32F103C8 demo firmware. The simulator calls service() on a
// command or USART1 receive event. All persistent state lives in SRAM.
#include <stdint.h>

#define REG(addr) (*(volatile uint32_t *)(addr))
#define SR  REG(0x40013800)
#define DR  REG(0x40013804)
#define BRR REG(0x40013808)
#define CR1 REG(0x4001380c)
#define ODR REG(0x4001100c)  // GPIOC

typedef struct {
    uint32_t divider, crc, cmd, vp, value, count;   // host mailbox
    uint32_t received, ack, last_vp, last_value;
    uint32_t used;
    uint8_t rx[258];
} State;
#define board ((State *)0x20000000)

static uint16_t crc16(uint8_t *data, unsigned len) {
    uint16_t crc = 0xffff;
    while (len--) {
        crc ^= *data++;
        for (int i = 0; i < 8; i++)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xa001 : 0);
    }
    return crc;
}

static void send_byte(uint8_t value) {
    while (!(SR & 0x80)) {}
    DR = value;
}

static void send_command(void) {
    uint8_t data[9];
    data[0] = board->cmd;
    data[1] = board->vp >> 8;
    data[2] = board->vp;
    unsigned n = 3;
    if (board->cmd == 0x83) {
        data[n++] = board->count;
    } else {
        if (board->count == 2) {
            data[n++] = board->value >> 24;
            data[n++] = board->value >> 16;
        }
        data[n++] = board->value >> 8;
        data[n++] = board->value;
    }
    if (board->crc) {
        uint16_t crc = crc16(data, n);
        data[n++] = crc;
        data[n++] = crc >> 8;
    }
    send_byte(0x5a);
    send_byte(0xa5);
    send_byte(n);
    for (unsigned i = 0; i < n; i++) send_byte(data[i]);
}

static void receive_byte(uint8_t b) {
    uint8_t *p = board->rx;
    if (board->used == 0 && b != 0x5a) return;
    if (board->used == 1 && b != 0xa5) {
        board->used = b == 0x5a;
        return;
    }
    p[board->used++] = b;
    if (board->used < 3 || board->used < 3u + p[2]) return;
    board->used = 0;
    unsigned n = p[2];
    if (board->crc) {
        if (n < 3) return;
        n -= 2;
        if (crc16(p + 3, n) != (p[n + 3] | (p[n + 4] << 8))) return;
    }
    if (n == 3 && p[3] == 0x82 && p[4] == 'O' && p[5] == 'K') board->ack++;
    if (n < 6 || p[3] != 0x83 || n != 4u + 2u * p[6]) return;
    board->received++;
    board->last_vp = (p[4] << 8) | p[5];
    board->last_value = (p[7] << 8) | p[8];
    if (p[6] == 2)
        board->last_value = (board->last_value << 16) | (p[9] << 8) | p[10];
    ODR = board->last_value ? 0 : (1u << 13);  // active low LED on PC13
}

__attribute__((section(".entry"))) void service(void) {
    if (!CR1) {
        BRR = board->divider;
        CR1 = (1u << 13) | (1u << 3) | (1u << 2);
        ODR = 1u << 13;
    }
    if (board->cmd) {
        send_command();
        board->cmd = 0;
    }
    while (SR & 0x20) receive_byte(DR);
}
