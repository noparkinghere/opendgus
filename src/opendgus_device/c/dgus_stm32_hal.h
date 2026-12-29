/* Include the project's STM32 HAL UART header before this optional adapter. */
#ifndef OPENDGUS_STM32_HAL_H
#define OPENDGUS_STM32_HAL_H
#include "dgus_config.h"

static inline int dgus_hal_tx(void *uart, uint8_t *frame, uint16_t size)
{
    return HAL_UART_Transmit((UART_HandleTypeDef *)uart, frame, size, 100u) == HAL_OK ? 0 : -1;
}

/* Supply a UART already initialized by the application for DGUS_BAUD, 8N1. */
static inline void dgus_hal_init(dgus_t *d, UART_HandleTypeDef *uart)
{
    dgus_init(d, dgus_hal_tx, uart, DGUS_CRC);
}
#endif
