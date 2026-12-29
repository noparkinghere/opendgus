# OpenDGUS_Device · STM32 串口仿真

在 Host 和 Device 各自的语言菜单中选择 **Русский** 即可切换到俄语。首次启动时，Device 优先使用已保存的语言，其次使用 Host 传入的语言或系统语言。

Windows 安装向导可勾选 **同时安装 OpenDGUS_Device**，从开始菜单独立启动，或在主程序运行界面点击 **启动 Device 串口助手**。右上角的语言选择会独立保存，切换语言无需重新连接。

## 串口直发

1. 先连接实际 COM 口或配对虚拟屏。串口直发与寄存器读写共用当前连接。
2. 选择 HEX、无后缀。可直接输入连续十六进制或用空格分隔的字节。输入完整帧，点击发送或按回车。例子 `5A A5 04 83 00 14 01` 可在 CRC 关闭时读取当前页。不会自动添加帧头、长度或 CRC。
3. 对文本设备可选择 ASCII、UTF-8、GB2312。按需要追加 CR、LF 或 CRLF。下拉框保留最近 20 条输入，重新发送前核对编码和后缀。
4. 直发自动暂停轮询并启用原始接收。监视器按接收块显示 HEX，文本模式附解码内容，最新在上。原始模式不区别触摸上报和应答，不更新 PC13、ACK 或 RX 计数。点击寄存器读写或切页恢复 DGUS 解析。
5. 虚拟屏只响应支持的 DGUS 命令。测试其他协议时选真实串口。直发会原样下发数据，请先确认测试设备和写入范围。

## 独立分发

OpenDGUS_Host 和 OpenDGUS_Device 也可分别下载。下载两个免安装包并完整解压到同一父目录，保留各自的运行库。

```text
OpenDGUS_Host/OpenDGUS_Host.exe
OpenDGUS_Device/OpenDGUS_Device.exe
```

安装版或自定义存放位置可在 OpenDGUS_Host 的 **运行 → 无下位机 · 触摸交互 → 选择 Device 程序** 中指定
`OpenDGUS_Device.exe`。选择后立即启动并记忆路径。以后直接切换仿真设备即可。

## 试用

1. 用 Home control 模板新建项目，点击 **运行**，在右侧 **仿真设备** 选择 **OpenDGUS_Device · STM32**。主软件启动独立程序，自动传入项目变量、页面、波特率和 CRC 设置。
2. 选择 `dev1`，写入 `1`。主窗口的 Kitchen 灯亮起。点击 **读取**，查看返回值和 PC13 指示灯。
3. 在主窗口点击 Kitchen 灯，串口监视器会显示 UP 上报帧。PC13 在收到非零数据时亮起，收到 0 时熄灭。写入成功的 ACK 不改变指示灯。
4. 选择 Climate 并点击 **切换页面**，再选择 `temperature` 写入 `235`。模板按一位小数显示。**每 500 ms 读取** 用于观察没有自动上报的变量。
5. 关闭自动启动的控制器，仿真设备回到 **无下位机 · 触摸交互**。切换设备、退出或重新运行仿真时，主软件释放连接并关闭自动启动的控制器。

![STM32 串口仿真窗口](../images/stm32.png)

## 连接方式

| 模式 | 使用方法 |
| --- | --- |
| 无下位机 · 触摸交互 | 默认模式。可操作控件、修改变量、查看日志，不打开串口。 |
| STM32 串口仿真 | 启动独立控制器并自动配对。临时虚拟 UART 在配对成功后建立，通过本机回环传递固件发出的 DGUS 字节，按波特率和 8N1 帧长计时。控制器关闭或断开时释放，不安装驱动，也不会向系统注册 COM 口。 |
| 真机仿真 · 外接串口 | 在主软件中选择真实下位机连接的串口，点击 **连接**。真实下位机发指令，仿真屏应答并上报触摸事件。无需启动 STM32 程序。 |

## 独立使用

单独运行 `OpenDGUS_Device.exe` 即可使用控制器。请保留同目录的 `_internal`。

- **独立程序接真实屏幕**。选择 **真实屏幕 · 串口**，选择屏幕所在 COM 口，设置波特率和 CRC16，点击 **连接**。输入十六进制 VP、位宽和数值，点击写入或读取。页码可手动输入。真实屏幕不提供项目变量名，请对照工程的 `build/manifest.json`。
- **手动配对仿真屏**。先打开独立程序。在主软件运行界面的触摸模式下，点击 **手动配对 Device**。在独立程序中选择 **OpenDGUS_Host · 虚拟串口**，粘贴配对码并在 60 秒内点击 **连接**。配对码仅限本机使用一次。断开后，手动启动的独立程序继续运行。
- **使用已有串口对**。主软件选择真机模式，独立程序选择串口模式，分别连接一对已互连串口的两端。两端需要使用相同的波特率和 CRC 配置。

系统串口只在手动选择并连接后打开。主软件采用运行时编译的工程波特率、8N1 和 CRC 设置。修改项目后请重新运行。
在页面属性的 **串口波特率** 中选择编译器支持的档位。旧工程如果保存了 `921600`，请先改为双方都支持的档位，例如 `115200`。
上传窗口里的波特率用于连接当前设备，修改它不会改变工程配置。
端口打开仅表示系统允许访问端口。用读取操作和 RX 计数确认双向连接。触摸上报还取决于工程和控件的自动上报选项。

## 导出 STM32 通讯代码

选好 VP、位宽和数值，点击 **导出 STM32 通讯代码**。离线也可使用。每次在所选目录中新建
`DGUS_UART` 或带后缀的目录，保留以前的导出。生成的 4 个文件只包含通讯部分。

| 文件 | 用途 |
| --- | --- |
| `dgus.c`、`dgus.h` | C99 收发、分帧、CRC、读写 VP、切页和背光，无动态分配 |
| `dgus_config.h` | 当前波特率、CRC、选中的读写参数，配对时还包含项目数字变量的 VP 宏 |
| `dgus_stm32_hal.h` | 可选的 HAL 阻塞发送适配。使用其他驱动时调用 `dgus_init` 注册自己的发送函数 |

将 `dgus.c` 加入 STM32 工程，添加头文件目录。用现有工程初始化 UART，匹配 `DGUS_BAUD` 和 8N1。
以下示例假定工程已定义 HAL 串口句柄 `huart1`，在初始化后调用 `display_start`。

```c
#include "usart.h"
#include "dgus_stm32_hal.h"
static dgus_t display;

int display_start(void) {
    dgus_hal_init(&display, &huart1);
    return dgus_read_selected(&display);
}

dgus_result_t display_receive(uint8_t byte, dgus_data_t *data) {
    return dgus_feed(&display, byte, data);
}
```

按接收顺序逐字节调用 `display_receive`。收到 `DGUS_DATA` 时检查 `data.vp` 和 `data.count`，
在传入下一个字节之前用 `dgus_word(&data, 0)` 读取首字。32 位量高字在前。
收到 `DGUS_ACK` 表示写入应答。串口发生错误或半帧超时后调用 `dgus_reset_rx(&display)`。
需要写入时，在主循环中显式调用 `dgus_write_selected(&display)`。阻塞发送应在中断外执行。
初始化、接收中断或 DMA 调度和业务逻辑由目标工程负责。

## Frame examples

With CRC disabled, the following bytes address the Home control template's Kitchen variable at VP 0x5001.
The monitor labels directions relative to the controller.

| Direction | Bytes | Meaning |
| --- | --- | --- |
| TX | `5A A5 05 82 50 01 00 01` | Write 1 |
| RX | `5A A5 03 82 4F 4B` | Write acknowledged |
| TX | `5A A5 04 83 50 01 01` | Read one word |
| RX or UP | `5A A5 06 83 50 01 01 00 01` | Read response or unsolicited touch upload |

Addresses are hexadecimal. Values accept decimal integers and raw hexadecimal with a `0x` prefix.
The project determines numeric widths and signedness. Manual addresses accept one or two words.
The optional CRC is CRC-16/MODBUS over command and payload, low byte first. The controller keeps 300 log lines.
Read replies and touch uploads both use 0x83. The controller labels frames matching a recent read by VP and
word count as RX. A simultaneous touch on that same VP can be indistinguishable from a reply.

## Scope and development

The bundled [C firmware](https://github.com/noparkinghere/opendgus/blob/dev/src/opendgus/data/stm32/controller.c) runs as Thumb machine code.
A small interpreter implements the instruction subset used by this firmware with 20 KiB of SRAM,
USART1 data/status and configuration registers, and GPIOC output. The host calls the firmware
on commands and received bytes. The firmware generates and parses DGUS packets and drives PC13.
The host schedules serial delivery. Timing is approximate and depends on OS scheduling and rendering.

This is an event-driven STM32F103C8 model. Arbitrary firmware images, interrupts, DMA, the full clock
tree and cycle-accurate peripherals are outside its scope. For board-specific firmware use external MCU mode.
The display accepts 0x82 VP writes and 0x83 reads. Other commands and malformed frames receive no reply.

The compiled service is bundled so users need no compiler. To change the demo, install the dev extra,
run `python tools/build_stm32.py` and `python -m pytest tests/test_stm32.py -q`, and commit the C source
and regenerated binary together. The build uses a Thumb-1 target to constrain instruction selection.
Check the generated instructions when changing compilers or firmware. See the
[ST reference manual](https://www.st.com/resource/en/reference_manual/rm0008-.pdf) and
[STM32F103x8 datasheet](https://www.st.com/resource/en/datasheet/stm32f103c8.pdf).
