# 声纹：优化与问题修复指南

本文针对当前代码审查发现的问题，给出具体修复步骤、参考实现和验收方法。

> 本文是实施指南，不代表这些优化已经完成。建议每项优化单独创建分支和提交，完成回归验证后再合并，避免同时改变解密、界面和打包逻辑而难以定位回归。

## 一、推荐实施顺序

| 顺序 | 项目 | 原因 | 风险 |
| --- | --- | --- | --- |
| 1 | 修复空白输出目录 | 修改小，能直接避免文件写入错误位置 | 低 |
| 2 | 建立自动化测试与 CI | 为后续解密、密钥库和打包改造提供回归保障 | 低 |
| 3 | FFmpeg 超时与任务取消 | 解决批次卡死和半成品问题 | 中 |
| 4 | 密钥库跨进程锁与哈希复用 | 防止并发丢失数据，同时减少重复磁盘读取 | 中 |
| 5 | QMC 流式解密 | 明显降低大文件内存占用，但涉及核心解密逻辑 | 高 |
| 6 | 提供 onedir 打包版本 | 改善启动速度，需要重新验证发布物 | 中 |
| 7 | 界面布局与设置持久化 | 改善日常使用体验 | 低 |

每个阶段都应至少运行：源码编译检查、普通音频转换矩阵、真实 NCM 样本、合成 QMC 样本、命令行和图形界面验证。

---

## 二、修复空白输出目录

### 当前原因

[`app.py`](../app.py) 的 `_start_conversion` 先执行：

```python
output = Path(self.output_dir.get()).expanduser()
```

再检查 `str(output).strip()`。但 `Path("")` 会变成当前目录 `.`，所以后面的空白检查无法阻止转换，文件可能被写入程序当前目录。

### 修改方法

先检查用户输入的原始文本，再创建 `Path`：

```python
def _start_conversion(self):
    if self.running or not self.paths:
        return

    raw_output = self.output_dir.get().strip()
    if not raw_output:
        messagebox.showwarning(
            "请选择保存目录",
            "请先选择音频的保存目录。",
            parent=self,
        )
        return

    output = Path(raw_output).expanduser()
    tasks = [(item, path) for item, path in self.paths.items()]
    # 后续任务初始化保持不变
```

建议同时处理两种异常情况：

- 输出路径已经存在，但它是普通文件而不是目录。
- 当前用户没有权限创建或写入该目录。

这些错误应在启动后台线程前提示，或者由 `convert_*` 统一转换成易懂的 `NcmError`，不要留下“任务已经开始但所有文件都失败”的假象。

### 验收方法

1. 添加一个有效 WAV 文件，将输出目录清空。
2. 点击“开始转换”，应出现提示，且不会启动后台线程。
3. 输入只包含空格的路径，结果应相同。
4. 输入一个普通文件路径，应提示目录无效。
5. 输入有效的新目录，应成功创建并输出音频。
6. 检查程序当前目录，不应出现意外生成的音频文件。

---

## 三、建立自动化测试与 CI

### 为什么优先做

目前很多验证依赖临时内联脚本。它们能证明一次修改可用，但不会随仓库持续运行。QMC 流式改造和密钥库并发修改尤其需要可重复的回归测试。

### 建议测试结构

实施时可以新增以下结构；不要在测试中放入真实账号、个人音乐、EKey 或登录数据库：

```text
tests/
    test_ncm_converter.py
    test_qmc_decoder.py
    test_key_store.py
    test_cli.py
    fixtures/
```

测试音频优先用标准库 `wave` 生成一秒左右的 PCM，再由 FFmpeg 生成 FLAC、M4A、OGG。QMC 测试使用已知密钥和合成数据，不连接 QQ 音乐接口。

### 必测清单

- NCM：有效头、损坏头、异常长度、MP3 直接提取、四种输出、标签与封面。
- 普通音频：四种输入到四种输出的 16 种组合、同格式字节不变、同名自动编号。
- QMC：V1、Map、RC4、不同尾部、错误 EKey、分块边界、改名副本命中本地密钥。
- 密钥库：保存、读取、清空、损坏 JSON、DPAPI、两个进程并发写入。
- CLI：`--format`、多文件、失败退出码、互斥参数、中文路径 UTF-8 JSON。
- GUI：添加文件、格式传递、成功和失败状态、空白目录、取消任务。

网络取钥应使用模拟响应。CI 不应读取开发者真实 QQ 登录状态，也不应依赖会员账号。

### GitHub Actions 示例

```yaml
name: test

on: [push, pull_request]

jobs:
  test:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: python -m pip install -r requirements.txt
      - run: python -m pip install pytest
      - run: python -m py_compile app.py ncm_converter.py qmc_decoder.py qq_ekey.py key_store.py
      - run: python -m pytest
```

如果正式引入 pytest，应同时明确记录开发依赖，例如新建 `requirements-dev.txt`，而不是只让 CI 隐式安装。

---

## 四、增加 FFmpeg 超时与任务取消

### 当前原因

[`ncm_converter.py`](../ncm_converter.py) 的 `_transcode` 使用 `subprocess.run(...)`，没有 `timeout`。损坏文件、异常解码器或 FFmpeg 自身问题可能让工作线程无限等待。

界面退出时虽然会询问用户，但后台线程是 daemon 线程，直接退出进程还可能跳过临时文件清理。

### 第一步：先加超时

给 `_transcode` 增加可配置超时参数，并捕获 `subprocess.TimeoutExpired`：

```python
try:
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        startupinfo=startup_info,
        creationflags=creation_flags,
        timeout=timeout,
    )
except subprocess.TimeoutExpired as exc:
    raise NcmError("转码超时，请检查源文件是否损坏，或调大超时时间。") from exc
```

不要把这个值硬编码得过小。长音频、机械硬盘和高压缩 FLAC 可能耗时较长。可以先提供默认值，再增加 CLI 参数或设置项。

### 第二步：为 GUI 增加取消机制

只用 `subprocess.run` 无法在等待期间响应取消。GUI 版本建议改为 `subprocess.Popen`：

1. 每个批次创建一个 `threading.Event`，不要在所有批次之间共享后不复位。
2. 工作线程保存当前 FFmpeg 进程，并通过锁保护进程引用。
3. 用户点击取消时设置事件。
4. 转码循环定期检查事件；需要中止时先 `terminate()`，等待短时间后再 `kill()`。
5. 当前文件之后的任务标记为“已取消”，不要伪装成“转换失败”或“全部完成”。
6. 在 `finally` 中删除临时文件，只有完整验证通过的文件才能 `os.replace` 到最终名称。

建议定义独立的 `ConversionCancelled` 异常，和普通损坏文件、无权限、无密钥等错误分开。

### 验收方法

- 用可控的假 FFmpeg 进程模拟长时间阻塞，确认超时后任务能结束。
- 三个文件批量转换时取消第二个，确认第一个完整保留、第二个没有最终输出、第三个不会启动。
- 取消后再次开始新批次，确认取消状态已经复位。
- 检查输出目录，不应残留 `.uuid` 临时文件或无法读取的最终音频。
- 转换过程中关闭窗口，再重新启动，确认不会误删其他批次正在使用的临时文件。

---

## 五、增强本地密钥库可靠性

### 5.1 增加跨进程锁

[`key_store.py`](../key_store.py) 当前使用 `threading.RLock`，只能保护同一个进程内的线程。两个独立 CLI 或 GUI 进程同时执行“读取 JSON → 添加记录 → 原子替换”时，后写入者可能覆盖先写入者的记录。

原子 `os.replace` 只能避免半个 JSON 文件，不能避免更新丢失。

### 修改方法

- 在密钥库旁使用独立锁文件，例如 `ekeys.json.lock`。
- `save` 和 `clear` 的整个“读取—修改—写入”过程都持有跨进程锁。
- Windows 可使用标准库 `msvcrt.locking`；其他系统可使用 `fcntl.flock`。如果选择第三方 `filelock`，需要明确加入依赖并重新打包验证。
- 锁要加在独立锁文件上，不要只锁随后会被 `os.replace` 替换的数据文件。
- 保留现有原子写入和 DPAPI，不要用锁替代原子写入。
- `lookup` 读取的是原子替换后的完整快照，通常不需要长时间持有写锁。

### 5.2 复用文件 SHA-256

当前一次 MusicEx 转换可能出现以下重复读取：

1. `key_store.lookup` 为查找密钥计算一次完整文件哈希。
2. `decrypt_qmc` 再读取整个文件用于解密。
3. 成功解密后，`key_store.save` 又重新计算一次哈希。

可以在解密流程开头计算一次哈希，再通过仅关键字参数传入：

```python
key_store.lookup(source, file_hash=file_hash)
key_store.save(source, ekey, file_hash=file_hash, mid=mid, media_filename=media_filename)
```

为保持兼容，`file_hash=None` 时仍由原方法计算。传入哈希前应验证它是 64 位小写十六进制字符串，避免错误索引。

### 验收方法

- 两个进程分别向同一密钥库保存多条不同记录，最终 JSON 必须可解析，所有记录都应存在。
- 并发写入与 `count`、`lookup` 同时执行，不应读到半个 JSON。
- 清空操作与保存操作串行化，最终结果应与锁的获得顺序一致。
- 模拟密钥库写入失败，确认旧文件仍完整。
- 比较改造前后保存的 DPAPI 数据，确认旧版本密钥库仍能读取。
- 用文件读取计数或性能记录确认：一次转换只计算一次 SHA-256。

---

## 六、将 QMC 解密改为流式处理

这是风险最高、也最需要测试的一项。

### 当前原因

[`qmc_decoder.py`](../qmc_decoder.py) 当前流程包括：

```python
data = path.read_bytes()
payload = make_qmc2_stream(master_key).decrypt(...)
```

[`ncm_converter.py`](../ncm_converter.py) 又执行：

```python
payload_path.write_bytes(payload)
```

加密文件、解密结果以及中间 `bytearray` 会同时占用内存。大文件可能产生数倍于文件大小的峰值内存和额外复制。

### 推荐接口

让解密器直接写入调用方提供的临时文件，不再返回完整 `payload`：

```python
container, source_kind = decrypt_qmc_to_file(
    source,
    payload_path,
    ekey=ekey,
    ekey_db=ekey_db,
    ekey_fetcher=ekey_fetcher,
    key_store=key_store,
)
```

`payload_path` 应位于输出目录，由调用方在 `finally` 中清理。最终音频仍需通过现有格式和时长验证后才能移动到正式文件名。

### 实施步骤

1. **流式读取尾部**：只读取文件末尾用于 `parse_footer` 的数据，不先读取整个文件。
2. **确定数据边界**：音频密文长度应为文件长度减去 footer 大小，防止把尾部元数据写入音频。
3. **实现 V1 分块转换**：使用 `qmc1_transform(chunk, key, offset_start=position)` 传入全局偏移，确保分块与一次性转换一致。
4. **改造 MapStream**：根据全局位置处理每一块，不要每次从偏移零重新计算。
5. **改造 Rc4Stream**：把 `position` 变为跨块状态。当前 `decrypt` 每次都从 `position = 0` 开始，直接分块调用会产生错误结果。
6. **小缓冲识别封装**：读取解密后临时文件的前 64 字节调用 `sniff_container`，不需要保留全部明文。
7. **成功后保存密钥**：只有密钥确实解出可识别音频后才写入本地库；失败时删除临时文件。
8. **统一错误处理**：将文件读取、写入和密钥错误转换为现有 `QmcError`、`QmcKeyError` 或 `NcmError`，同时保留清理逻辑。

### 必须做的一致性验证

不要只检查“能播放”。对同一合成样本分别运行旧的一次性算法和新的流式算法，要求解密结果**逐字节完全相同**。

至少覆盖：

- V1、Map、RC4 三种路径。
- 空文件、极短文件、footer 前后边界。
- 分块大小为 1、63、64、127、128、4096、0x1400±1、1 MiB。
- 跨 `0x8000`、`0x7FFF` 和 `0x1400` 的边界。
- 正确与错误 EKey。
- 输出为 MP3、FLAC、OGG、WAV 时与改造前结果一致。
- 本地密钥命中和改名副本复用仍然有效。

性能验收应记录峰值内存，而不只记录耗时。目标是内存主要随分块大小增长，而不是随整个文件大小线性增长。

---

## 七、优化打包与启动速度

### 当前原因

[`build.py`](../build.py) 使用 `--onefile`。程序需要先解包 Python、Tk、FFmpeg 和依赖，再启动界面。当前 EXE 约 91 MiB，冷启动等待明显。

### 推荐方案：同时保留两种分发形式

- `onefile`：方便只下载一个 EXE。
- `onedir`：启动更快，作为推荐的日常使用版本，发布时压缩整个目录。

可以给构建脚本增加显式模式参数：

```python
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--mode", choices=("onefile", "onedir"), default="onefile")
arguments = parser.parse_args()
mode_argument = f"--{arguments.mode}"
```

将原来的 `--onefile` 替换为 `mode_argument`。onedir 的输出应放到独立 `dist` 目录，避免覆盖项目根目录中的单文件版本。

### 裁剪依赖时的原则

- 先分析构建日志，再一次只排除一个候选模块。
- 不排除程序实际使用的 Tk、Crypto、Mutagen、imageio-ffmpeg、tkinterdnd2 和 FFmpeg。
- 对 `setuptools` 等间接模块不能只凭名称判断无用；必须通过最终 EXE 的 GUI、CLI 和全部转换路径验证。
- 裁剪不能替代 onedir，因为即使体积下降，单文件仍需解包。

### 验收方法

- 分别记录 onefile 和 onedir 的冷启动、再次启动时间，测量到“主窗口出现”，不是只测量 `Start-Process` 返回。
- 对两种发布物运行同一套四种格式转换测试。
- 在没有安装 Python 和 FFmpeg 的干净 Windows 环境验证。
- 移动整个 onedir 文件夹后再运行，确认不依赖原绝对路径。
- 确认发布压缩包包含 `ffmpeg.exe`、Tk/tkinterdnd2 数据、图标和第三方许可证。
- 在 Release 中清楚标注“单文件便携版”和“快速启动目录版”。

---

## 八、改善界面与设置体验

### 8.1 默认任务列表高度

[`app.py`](../app.py) 当前默认尺寸为 `920x680`，实际只显示一行任务。可以：

- 将默认尺寸提高到约 `1000x760`；或
- 减少拖放区、工具栏和底部区域的垂直间距；或
- 两者结合，并保留合理的最小尺寸。

不要只增大窗口而不检查 DPI 缩放。至少在 100%、125%、150% 缩放下检查文件名、状态、格式选择和进度条是否被截断。

### 8.2 记住上次设置

可保存以下非敏感设置：

```json
{
  "output_format": "MP3",
  "output_dir": "C:\\Music\\音频输出",
  "window_geometry": "1000x760"
}
```

建议保存到 `%LOCALAPPDATA%\NCM-to-MP3\settings.json`，并注意：

- 不保存 QQ 凭据、EKey 或密钥库内容。
- 输出格式只能是 `MP3`、`FLAC`、`OGG`、`WAV`。
- 损坏或旧版本配置应回退默认值，而不是阻止程序启动。
- 使用原子写入，避免异常退出留下半个配置。
- 窗口位置在多显示器环境变化后可能失效，需要确保窗口仍落在可见屏幕内。

### 8.3 可选的后续体验改进

- 只重试失败项目，不必重新添加整个批次。
- 保留文件夹相对目录结构，减少不同专辑同名歌曲混在一起。
- 提供转换日志导出，但默认隐藏账号、令牌和 EKey。
- 在命令行和界面显示一致的版本号，便于 Issue 定位。

---

## 九、完成标准

每项优化合并前至少确认：

- [ ] 修复范围与文档描述一致，没有夹带无关重构。
- [ ] 源码编译检查通过。
- [ ] 新测试能复现旧问题，并证明新实现已修复。
- [ ] 普通音频 16 种输入输出组合通过。
- [ ] NCM、QMC、中文路径和本地密钥库回归通过。
- [ ] GUI 与 CLI 都验证，不只检查模块能否导入。
- [ ] 改动打包逻辑后，实际测试最终 EXE，而不只测试源码。
- [ ] README、构建说明和界面提示与修改后的行为一致。
- [ ] 没有提交真实音乐、EKey、登录凭据、个人数据库或临时输出。

建议按“小步提交、逐项验证”的方式实施。尤其不要把 QMC 流式改造与打包裁剪放在同一个提交中，否则出现启动或解密回归时很难判断原因。
