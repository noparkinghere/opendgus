/* OpenDGUS_Device · portable DGUS II UART transport, C99. */
#ifndef OPENDGUS_UART_H
#define OPENDGUS_UART_H
#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* TX must consume or copy data before returning. Return 0 on success. */
typedef int (*dgus_tx_fn)(void *port, uint8_t *data, uint16_t size);

typedef struct {
    dgus_tx_fn tx;
    void *port;
    uint16_t used;
    uint8_t crc;
    uint8_t rx[258];
} dgus_t;

typedef enum {
    DGUS_INVALID = -1, DGUS_MORE = 0, DGUS_ACK = 1, DGUS_DATA = 2
} dgus_result_t;

typedef struct {
    uint16_t vp;
    uint8_t count;
    const uint8_t *bytes; /* Big-endian words. Valid until the next dgus_feed call. */
} dgus_data_t;

void dgus_init(dgus_t *d, dgus_tx_fn tx, void *port, uint8_t crc);
int dgus_write(dgus_t *d, uint16_t vp, uint32_t value, uint8_t words);
int dgus_read(dgus_t *d, uint16_t vp, uint8_t words);
int dgus_page(dgus_t *d, uint16_t page);
int dgus_brightness(dgus_t *d, uint8_t percent);
void dgus_reset_rx(dgus_t *d);
dgus_result_t dgus_feed(dgus_t *d, uint8_t byte, dgus_data_t *out);
uint16_t dgus_word(const dgus_data_t *data, uint8_t index);

#ifdef __cplusplus
}
#endif
#endif
