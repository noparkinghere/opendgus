# STM32 串口仿真 / STM32 serial simulator

## 试用

1. 用 Home control 模板新建项目，点击 **运行 → STM32 串口仿真**。独立窗口自动连接内置虚拟串口，不需要驱动或实体开发板。
2. 选择 `dev1`，写入 `1`。主窗口的 Kitchen 灯亮起。点击 **读取**，查看返回值和 PC13 指示灯。
3. 在主窗口点击 Kitchen 灯，串口监视器会显示 UP 上报帧。PC13 在收到非零数据时亮起，收到 0 时熄灭。写入成功的 ACK 不改变指示灯。
4. 选择 Climate 并点击 **切换页面**，再选择 `temperature` 写入 `235`。模板按一位小数显示。**每 500 ms 读取** 用于观察没有自动上报的变量。
5. 点击 **断开** 可切换串口模式。关闭子窗口会释放端口。退出或重新运行屏幕仿真会关闭子窗口，重新编译项目后请重新打开。

![STM32 串口仿真窗口](../images/stm32.png)

## 连接方式

| 模式 | 使用方法 |
| --- | --- |
| 内置虚拟串口 | 双向字节队列按波特率和 8N1 帧长传输，无需占用系统 COM 口。 |
| 系统串口对 | 选择两个已互连的不同端口，例如系统虚拟串口对的两端。分别分配给屏幕和 STM32。软件不会创建系统串口对。 |
| 外接真实单片机 | 选择开发板使用的一个串口，由板上的程序发指令。屏幕仿真器应答，并把控件上报发回开发板。 |

系统串口只在手动选择并连接后打开。采用运行时编译的工程波特率、8N1 和 CRC 设置。修改项目后请重新运行。
在页面属性的 **串口波特率** 中选择编译器支持的档位。旧工程如果保存了 `921600`，请先改为双方都支持的档位，例如 `115200`。
上传窗口里的波特率用于连接当前设备，修改它不会改变工程配置。
端口打开仅表示系统允许访问端口。用读取操作和 RX 计数确认双向连接。触摸上报还取决于工程和控件的自动上报选项。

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
The optional CRC is CRC-16/MODBUS over command and payload, low byte first. The monitor keeps 300 lines.

## Scope and development

The bundled [C firmware](../../src/opendgus/data/stm32/controller.c) runs as Thumb machine code.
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
